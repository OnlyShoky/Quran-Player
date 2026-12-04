"""Audio processing for Quran videos."""

import asyncio
import logging
from pathlib import Path
from typing import List, Optional, Callable

from src.api.quran_client import QuranAPIClient
from src.models.surah import SurahData
from src.models.video_params import VideoGenerationParams
from src.utils.ffmpeg_wrapper import FFmpegWrapper

logger = logging.getLogger(__name__)


class AudioProcessor:
    """Handles audio download and metadata extraction."""
    
    def __init__(
        self,
        quran_client: QuranAPIClient,
        ffmpeg: FFmpegWrapper,
    ):
        """
        Initialize audio processor.
        
        Args:
            quran_client: API client for downloading audio
            ffmpeg: FFmpeg wrapper for duration extraction
        """
        self.quran_client = quran_client
        self.ffmpeg = ffmpeg
    
    async def batch_download_ayahs(
        self,
        surah: SurahData,
        params: VideoGenerationParams,
        progress_callback: Optional[Callable[[int, int], None]] = None,
    ) -> List[Path]:
        """
        Download all ayah audio files for a surah.
        
        Args:
            surah: Surah data with ayahs
            params: Generation parameters
            progress_callback: Optional callback(current, total)
            
        Returns:
            List of downloaded audio file paths
        """
        logger.info(f"Downloading {len(surah.ayahs)} ayah audio files...")
        
        download_dir = params.get_reciter_input_dir()
        download_dir.mkdir(parents=True, exist_ok=True)
        
        # Create download tasks
        tasks = []
        for ayah in surah.ayahs:
            audio_url = self.quran_client.get_audio_url(
                reciter_id=params.reciter_id,
                ayah_number=ayah.absolute_number,
                bitrate=params.bitrate,
            )
            audio_path = download_dir / f"{ayah.absolute_number}.mp3"
            
            tasks.append(self._download_single_ayah(
                audio_url,
                audio_path,
                ayah.number,
                len(surah.ayahs),
                progress_callback,
            ))
        
        # Download concurrently
        audio_paths = await asyncio.gather(*tasks)
        
        logger.info(f"Downloaded {len(audio_paths)} audio files")
        return audio_paths
    
    async def _download_single_ayah(
        self,
        url: str,
        output_path: Path,
        ayah_num: int,
        total_ayahs: int,
        progress_callback: Optional[Callable],
    ) -> Path:
        """Download a single ayah audio file."""
        if output_path.exists():
            logger.debug(f"Ayah {ayah_num} already downloaded, skipping")
        else:
            await self.quran_client.download_audio(url, output_path)
            logger.debug(f"Downloaded ayah {ayah_num}/{total_ayahs}")
        
        if progress_callback:
            progress_callback(ayah_num, total_ayahs)
        
        return output_path
    
    async def download_basmalah(
        self,
        params: VideoGenerationParams,
    ) -> Path:
        """
        Download Basmalah audio (Surah 1, Ayah 1).
        
        Args:
            params: Generation parameters
            
        Returns:
            Path to Basmalah audio file
        """
        output_path = params.get_reciter_input_dir() / "1.mp3"
        
        if output_path.exists():
            logger.debug("Basmalah audio exists")
            return output_path
            
        logger.info("Downloading Basmalah audio...")
        
        # Basmalah is Surah 1, Ayah 1 (Absolute 1)
        audio_url = self.quran_client.get_audio_url(
            reciter_id=params.reciter_id,
            ayah_number=1,
            bitrate=params.bitrate,
        )
        
        await self.quran_client.download_audio(audio_url, output_path)
        return output_path

    async def extract_durations(
        self,
        surah: SurahData,
        audio_paths: List[Path],
    ) -> None:
        """
        Extract audio durations and update ayah objects.
        
        Args:
            surah: Surah with ayahs to update
            audio_paths: Paths to audio files
        """
        logger.info("Extracting audio durations...")
        
        tasks = []
        for ayah, audio_path in zip(surah.ayahs, audio_paths):
            tasks.append(self._extract_single_duration(ayah, audio_path))
        
        await asyncio.gather(*tasks)
        
        total_duration = sum(a.duration_seconds for a in surah.ayahs)
        logger.info(f"Total video duration: {total_duration:.2f} seconds ({total_duration/60:.1f} minutes)")
    
    async def _extract_single_duration(self, ayah, audio_path: Path) -> None:
        """Extract duration for a single ayah."""
        try:
            duration = await self.ffmpeg.get_duration(audio_path)
            ayah.duration_seconds = duration
            logger.debug(f"Ayah {ayah.number}: {duration:.2f}s")
        except Exception as e:
            logger.error(f"Failed to get duration for ayah {ayah.number}: {e}")
            ayah.duration_seconds = 3.0  # Default fallback
