"""Quran API client for fetching surah data and audio."""

import logging
from pathlib import Path
from typing import List, Optional

import httpx
from tenacity import (
    retry,
    stop_after_attempt,
    wait_fixed,
    retry_if_exception_type,
)

from src.config.constants import AUDIO_DOWNLOAD_HEADERS, MAX_DOWNLOAD_RETRIES
from src.models.reciter import Reciter
from src.models.surah import SurahData
from src.models.ayah import Ayah

logger = logging.getLogger(__name__)


class QuranAPIClient:
    """Client for AlQuran Cloud API."""
    
    def __init__(
        self,
        base_url: str = "https://api.alquran.cloud/v1",
        audio_cdn: str = "https://cdn.islamic.network/quran/audio",
        timeout: int = 30,
    ):
        """
        Initialize Quran API client.
        
        Args:
            base_url: Base URL for Quran API
            audio_cdn: Base URL for audio CDN
            timeout: Request timeout in seconds
        """
        self.base_url = base_url.rstrip("/")
        self.audio_cdn = audio_cdn.rstrip("/")
        self.timeout = timeout
        self._client: Optional[httpx.AsyncClient] = None
    
    async def __aenter__(self):
        """Async context manager entry."""
        self._client = httpx.AsyncClient(timeout=self.timeout)
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self._client:
            await self._client.aclose()
    
    @property
    def client(self) -> httpx.AsyncClient:
        """Get HTTP client, creating if needed."""
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self.timeout)
        return self._client
    
    async def get_reciters(self) -> List[Reciter]:
        """
        Get list of available audio reciters.
        
        API endpoint from workflow line 6:
        https://api.alquran.cloud/v1/edition/format/audio
        
        Returns:
            List of Reciter objects
            
        Raises:
            httpx.HTTPError: If request fails
        """
        url = f"{self.base_url}/edition/format/audio"
        logger.debug(f"Fetching reciters from {url}")
        
        response = await self.client.get(url)
        response.raise_for_status()
        
        data = response.json()
        if data.get("code") != 200 or "data" not in data:
            raise ValueError(f"Invalid API response: {data}")
        
        reciters = []
        for item in data["data"]:
            # Parse bitrate from identifier (e.g., "ar.husary" -> check available bitrates)
            # Note: The API returns format as "audio" for audio editions
            reciter = Reciter(
                identifier=item["identifier"],
                language=item["language"],
                name=item["name"],
                english_name=item["englishName"],
                format=item["format"],
                type=item.get("type", ""),
                bitrate=item.get("bitrate", "128"),  # Default bitrate
            )
            reciters.append(reciter)
        
        logger.info(f"Found {len(reciters)} reciters")
        return reciters
    
    async def get_surah_arabic(self, surah_number: int) -> dict:
        """
        Get surah data in Arabic.
        
        API endpoint from workflow line 161:
        https://api.alquran.cloud/v1/surah/{surah_number}
        
        Args:
            surah_number: Surah number (1-114)
            
        Returns:
            Raw API response data
        """
        url = f"{self.base_url}/surah/{surah_number}"
        logger.debug(f"Fetching Arabic surah {surah_number} from {url}")
        
        response = await self.client.get(url)
        response.raise_for_status()
        
        data = response.json()
        if data.get("code") != 200 or "data" not in data:
            raise ValueError(f"Invalid API response for surah {surah_number}")
        
        return data["data"]
    
    async def get_surah_translation(
        self,
        surah_number: int,
        translator_id: str
    ) -> dict:
        """
        Get surah translation.
        
        API endpoint from workflow line 175:
        https://api.alquran.cloud/v1/surah/{surah_number}/{translator_id}
        
        Args:
            surah_number: Surah number (1-114)
            translator_id: Translator identifier (e.g., 'es.garcia')
            
        Returns:
            Raw API response data
        """
        url = f"{self.base_url}/surah/{surah_number}/{translator_id}"
        logger.debug(f"Fetching translation for surah {surah_number} ({translator_id})")
        
        response = await self.client.get(url)
        response.raise_for_status()
        
        data = response.json()
        if data.get("code") != 200 or "data" not in data:
            raise ValueError(
                f"Invalid API response for surah {surah_number} translation ({translator_id})"
            )
        
        return data["data"]
    
    async def get_surah_transliteration(self, surah_number: int) -> dict:
        """
        Get surah transliteration in English.
        
        API endpoint from workflow line 368:
        https://api.alquran.cloud/v1/surah/{surah_number}/en.transliteration
        
        Args:
            surah_number: Surah number (1-114)
            
        Returns:
            Raw API response data
        """
        url = f"{self.base_url}/surah/{surah_number}/en.transliteration"
        logger.debug(f"Fetching transliteration for surah {surah_number}")
        
        response = await self.client.get(url)
        response.raise_for_status()
        
        data = response.json()
        if data.get("code") != 200 or "data" not in data:
            raise ValueError(
                f"Invalid API response for surah {surah_number} transliteration"
            )
        
        return data["data"]
    
    def get_audio_url(
        self,
        reciter_id: str,
        ayah_number: int,
        bitrate: str = "128"
    ) -> str:
        """
        Construct CDN URL for ayah audio.
        
        URL pattern from workflow line 216:
        https://cdn.islamic.network/quran/audio/{bitrate}/{reciter_id}/{ayah_number}.mp3
        
        Args:
            reciter_id: Reciter identifier
            ayah_number: Global ayah number (1-6236)
            bitrate: Audio bitrate ('64' or '128')
            
        Returns:
            Complete CDN URL
        """
        return f"{self.audio_cdn}/{bitrate}/{reciter_id}/{ayah_number}.mp3"
    
    @retry(
        retry=retry_if_exception_type((httpx.HTTPError, httpx.TimeoutException)),
        stop=stop_after_attempt(MAX_DOWNLOAD_RETRIES),
        wait=wait_fixed(0),  # No wait between retries (from workflow line 232)
    )
    async def download_audio(
        self,
        url: str,
        output_path: Path,
    ) -> bool:
        """
        Download audio file with retry logic.
        
        Implements retry from workflow lines 230-233:
        retryOnFail: true
        maxTries: 5
        waitBetweenTries: 0
 
        Args:
            url: Audio URL to download
            output_path: Where to save the file
            
        Returns:
            True if successful
            
        Raises:
            httpx.HTTPError: If all retries fail
        """
        logger.debug(f"Downloading audio: {url} -> {output_path}")
        
        # Ensure parent directory exists
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Download with custom headers (from workflow line 219)
        response = await self.client.get(url, headers=AUDIO_DOWNLOAD_HEADERS)
        response.raise_for_status()
        
        # Write to file
        output_path.write_bytes(response.content)
        
        logger.debug(f"Successfully downloaded {output_path.name} ({len(response.content)} bytes)")
        return True
    
    async def close(self):
        """Close the HTTP client."""
        if self._client:
            await self._client.aclose()
            self._client = None
