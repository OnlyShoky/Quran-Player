
import asyncio
import logging
import argparse
import os
from pathlib import Path

# Ensure src is in pythonpath
import sys
sys.path.append(os.getcwd())

from src.models import VideoGenerationParams
from src.core.thumbnail_generator import ThumbnailGenerator
from src.models.surah import SurahData
from src.api.quran_client import QuranAPIClient
from src.config import get_settings, constants

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# FFmpeg is provided by Raspberry Pi OS and is discovered through PATH.  Do not
# override FFMPEG_PATH here: users may set it in .env for a custom binary.

async def fetch_surah_info(surah_number: int, language: str, reciter_id: str, reciter_name: str) -> SurahData:
    """Minimal fetch of surah info needed for thumbnail."""
    settings = get_settings()
    
    async with QuranAPIClient(
        base_url=settings.quran_api.base_url,
        audio_cdn=settings.quran_api.audio_cdn,
        timeout=settings.quran_api.timeout,
    ) as client:
        logger.info(f"Fetching Surah {surah_number} info...")
        
        # We need arabic name, english name, and translated name
        arabic_data, translation_data = await asyncio.gather(
            client.get_surah_arabic(surah_number),
            client.get_surah_translation(
                surah_number,
                settings.get_translator_id(language),
            ),
        )
        
        # Get translated Surah name
        surah_names = constants.SURAH_NAMES.get(
            language, 
            constants.SURAH_NAMES["es"]
        )
        spanish_name = surah_names.get(
            surah_number,
            arabic_data["englishNameTranslation"]
        )
        
        arabic_name = arabic_data["name"].replace(constants.SURAH_PREFIX_ARABIC, "").strip()
        
        # Mock ayahs or partial data since we just need metadata for thumbnail
        first_ayah_data = arabic_data["ayahs"][0]
        
        return SurahData(
            number=surah_number,
            name_arabic=arabic_name,
            name_english=arabic_data["englishName"],
            name_spanish=spanish_name,
            english_name_translation=arabic_data["englishNameTranslation"],
            revelation_type=arabic_data["revelationType"],
            number_of_ayahs=arabic_data["numberOfAyahs"],
            juz=first_ayah_data["juz"],
            reciter_name=reciter_name,
            reciter_id=reciter_id,
            bitrate="128",
            translation_language=language,
            ayahs=[], 
        )

async def main():
    parser = argparse.ArgumentParser(description="Generate Panoramic TikTok Thumbnails for Quran Video")
    
    parser.add_argument("--surah", type=int, required=True, help="Surah number")
    parser.add_argument("--reciter", type=str, required=True, help="Reciter ID")
    parser.add_argument("--reciter-name", type=str, required=True, help="Reciter Full Name")
    parser.add_argument("--language", type=str, required=True, help="Language code (es, en, fr)")
    parser.add_argument("--background-path", type=str, required=False, help="Custom background image path")
    # Section argument is removed/ignored as we generate all sections
    
    args = parser.parse_args()
    
    settings = get_settings()
    
    # Setup Params
    params = VideoGenerationParams(
        surah_number=args.surah,
        reciter_id=args.reciter,
        reciter_full_name=args.reciter_name,
        language=args.language,
        orientation="vertical", 
        bitrate="128",
        include_basmalah=True,
        output_dir=settings.get_output_dir(),
        input_dir=settings.get_input_dir(),
        temp_dir=settings.get_temp_dir(),
        background_path=Path(args.background_path) if args.background_path else None,
    )
    
    try:
        # 1. Fetch Data
        surah = await fetch_surah_info(
            args.surah, 
            args.language, 
            args.reciter, 
            args.reciter_name
        )
        
        # 2. Generate Panoramic Thumbnails
        generator = ThumbnailGenerator(params)
        paths = await generator.generate_panoramic(surah)
        
        print("\n" + "=" * 60)
        print(f"[SUCCESS] PANORAMIC GENERATION COMPLETE!")
        print(f"Generated {len(paths)} sections:")
        for p in paths:
            print(f"  - {p}")
        print("=" * 60)
        
    except Exception as e:
        logger.error(f"Failed to generate thumbnails: {e}", exc_info=True)
        return 1
        
    return 0

if __name__ == "__main__":
    exit_code = asyncio.run(main())
    exit(exit_code)
