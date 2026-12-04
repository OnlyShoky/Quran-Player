"""Main workflow orchestrator for Quran video generation."""

import asyncio
import logging
from pathlib import Path
from typing import Optional

from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeElapsedColumn

from src.api.quran_client import QuranAPIClient
from src.core.audio_processor import AudioProcessor
from src.core.subtitle_engine import SubtitleEngine
from src.core.video_generator import VideoGenerator
from src.models.surah import SurahData
from src.models.ayah import Ayah
from src.models.video_params import VideoGenerationParams
from src.utils.ffmpeg_wrapper import FFmpegWrapper
from src.utils.file_utils import create_directories, cleanup_temp_files
from src.utils.metadata_generator import MetadataGenerator
from src.config import get_settings, constants

logger = logging.getLogger(__name__)


class QuranVideoWorkflow:
    """Orchestrates the complete video generation workflow."""
    
    def __init__(self, params: VideoGenerationParams):
        """
        Initialize workflow.
        
        Args:
            params: Video generation parameters
        """
        self.params = params
        self.settings = get_settings()
        
        # Initialize components
        self.quran_client: Optional[QuranAPIClient] = None
        self.ffmpeg = FFmpegWrapper(self.settings.ffmpeg_path)
        self.subtitle_engine = SubtitleEngine(
            orientation=params.orientation,
            language=params.language
        )
        self.metadata_generator = MetadataGenerator()
    
    async def execute(self) -> Path:
        """
        Execute the complete workflow.
        
        Returns:
            Path to generated video file
        """
        logger.info("=" * 60)
        logger.info(f"Starting Quran Video Generation")
        logger.info(f"  Surah: {self.params.surah_number}")
        logger.info(f"  Reciter: {self.params.reciter_id}")
        logger.info(f"  Language: {self.params.language}")
        logger.info(f"  Orientation: {self.params.orientation}")
        logger.info("=" * 60)
        
        try:
            # Clean up previous run files (preserve 1.mp3)
            logger.info("Cleaning up temporary files from previous run...")
            cleanup_temp_files(self.params.reciter_id, self.params.input_dir)
            
            # Create directories
            create_directories(self.params)
            
            # Initialize API client
            async with QuranAPIClient(
                base_url=self.settings.quran_api.base_url,
                audio_cdn=self.settings.quran_api.audio_cdn,
                timeout=self.settings.quran_api.timeout,
            ) as client:
                self.quran_client = client
                
                # Execute workflow steps
                surah = await self._fetch_surah_data()
                await self._download_and_process_audio(surah)
                await self._calculate_subtitle_metrics(surah)
                await self._generate_subtitles(surah)
                video_path = await self._generate_video(surah)
                
                # Generate metadata JSON
                self.metadata_generator.generate_metadata_file(
                    surah=surah,
                    params=self.params,
                    video_path=video_path
                )
                
                logger.info("=" * 60)
                logger.info(f"✓ Video generation complete!")
                logger.info(f"  Output: {video_path}")
                logger.info("=" * 60)
                
                return video_path
                
        except Exception as e:
            logger.error(f"Workflow failed: {e}", exc_info=True)
            raise
    
    async def _fetch_surah_data(self) -> SurahData:
        """Fetch all surah data from API."""
        logger.info("Fetching surah data...")
        
        # Fetch Arabic, translation, and transliteration concurrently
        arabic_data, translation_data, translit_data = await asyncio.gather(
            self.quran_client.get_surah_arabic(self.params.surah_number),
            self.quran_client.get_surah_translation(
                self.params.surah_number,
                self.settings.get_translator_id(self.params.language),
            ),
            self.quran_client.get_surah_transliteration(self.params.surah_number),
        )
        
        # Build ayah list
        ayahs = []
        for i in range(len(arabic_data["ayahs"])):
            
            arabic_ayah = arabic_data["ayahs"][i]
            translation_ayah = translation_data["ayahs"][i]
            translit_ayah = translit_data["ayahs"][i]
            
            # Remove Bismillah from first ayah if not Al-Fatiha (workflow line 390)
            arabic_text = constants.normalize_quran_text(arabic_ayah["text"])
            if i == 0 and self.params.surah_number != 1:
                bismillah = constants.normalize_quran_text(constants.BISMILLAH_ARABIC)
                arabic_text = arabic_text.replace(bismillah, "").strip()
            
            # Append Arabic verse number with KFGQPC font override (for the Quranic circle ligature)
            # Uses ASS inline tags: switch to KFGQPC for the number, then back to Scheherazade
            verse_num = arabic_ayah["numberInSurah"]
            number_str = constants.get_enclosed_arabic_number(verse_num)
            number_font = self.settings.fonts.arabic_number
            main_font = self.settings.fonts.arabic
            arabic_text = f"{arabic_text} {{\\fn{number_font}}}{number_str}{{\\fn{main_font}}}"
            
            # Append verse number to translation (e.g. "In the name of God... (1)")
            translation_text = f"{translation_ayah['text'].strip()} ({verse_num})"

            ayah = Ayah(
                absolute_number=arabic_ayah["number"],
                number=arabic_ayah["numberInSurah"],
                arabic_text=arabic_text,
                translation_text=translation_text,
                transliteration_text=translit_ayah["text"].strip(),
                juz=arabic_ayah["juz"],
                sajda=arabic_ayah.get("sajda", False),
            )
            ayahs.append(ayah)
        
        # Get translated Surah name
        surah_names = constants.SURAH_NAMES.get(
            self.params.language, 
            constants.SURAH_NAMES["es"]
        )
        spanish_name = surah_names.get(
            self.params.surah_number,
            arabic_data["englishNameTranslation"]
        )
        
        # Remove prefix from Arabic name (workflow line 388)
        arabic_name = constants.normalize_quran_text(arabic_data["name"]).replace(constants.SURAH_PREFIX_ARABIC, "").strip()
        
        surah = SurahData(
            number=self.params.surah_number,
            name_arabic=arabic_name,
            name_english=arabic_data["englishName"],
            name_spanish=spanish_name,
            english_name_translation=arabic_data["englishNameTranslation"],
            revelation_type=arabic_data["revelationType"],
            number_of_ayahs=arabic_data["numberOfAyahs"],
            juz=ayahs[0].juz if ayahs else 1,
            reciter_name=self.params.reciter_full_name,
            reciter_id=self.params.reciter_id,
            bitrate=self.params.bitrate,
            translation_language=self.params.language,
            ayahs=ayahs,
        )
        
        logger.info(f"Loaded Surah {surah.name_english} ({surah.number_of_ayahs} ayahs)")
        return surah
    
    async def _download_and_process_audio(self, surah: SurahData) -> None:
        """Download audio files and extract durations."""
        logger.info("Processing audio...")
        
        audio_processor = AudioProcessor(self.quran_client, self.ffmpeg)
        
        # Download all ayahs
        audio_paths = await audio_processor.batch_download_ayahs(surah, self.params)
        
        # Download Basmalah if needed
        if (
            self.params.include_basmalah 
            and surah.number != 1 
            and surah.number != 9
        ):
            await audio_processor.download_basmalah(self.params)
        
        # Extract durations
        await audio_processor.extract_durations(surah, audio_paths)
    
    async def _calculate_subtitle_metrics(self, surah: SurahData) -> None:
        """Calculate font sizes and positions for all ayahs."""
        logger.info("Calculating subtitle metrics...")
        
        for ayah in surah.ayahs:
            self.subtitle_engine.calculate_text_metrics(ayah)
        
        logger.debug(f"Calculated metrics for {len(surah.ayahs)} ayahs")
    
    async def _generate_subtitles(self, surah: SurahData) -> None:
        """Generate ASS subtitle files for all ayahs."""
        logger.info("Generating subtitles...")
        
        subtitle_dir = self.params.get_reciter_input_dir()
        
        for ayah in surah.ayahs:
            ass_path = subtitle_dir / f"{ayah.absolute_number}.ass"
            self.subtitle_engine.generate_ayah_ass_file(
                ayah, surah, ayah.duration_seconds, ass_path
            )
        
        logger.debug(f"Generated {len(surah.ayahs)} subtitle files")
    
    async def _generate_video(self, surah: SurahData) -> Path:
        """Generate final video using single-pass rendering."""
        logger.info("Generating video using single-pass rendering...")
        
        video_gen = VideoGenerator(self.params, self.ffmpeg)
        
        input_dir = self.params.get_reciter_input_dir()
        output_dir = self.params.get_reciter_output_dir()
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Collect all audio files in order
        audio_files = []
        intro_duration = 0.0
        reciter_image_path = None
        
        include_intro = (
            self.params.include_basmalah 
            and surah.number != 1 
            and surah.number != 9
        )
        
        if include_intro:
            basmalah_audio = input_dir / "1.mp3"
            if basmalah_audio.exists():
                audio_files.append(basmalah_audio)
                intro_duration = await self.ffmpeg.get_duration(basmalah_audio)
                logger.info(f"Including Basmalah intro ({intro_duration:.2f}s)")
                
                # Process reciter image for intro
                try:
                    # Look for profile image in inputs/profile/{reciter_id}.{ext}
                    profile_dir = self.params.input_dir / "profile"
                    raw_image_path = None
                    
                    for ext in [".jpg", ".jpeg", ".png", ".webp"]:
                        candidate = profile_dir / f"{self.params.reciter_id}{ext}"
                        if candidate.exists():
                            raw_image_path = candidate
                            break
                    
                    if raw_image_path:
                        # Save processed image to reciter's input directory
                        processed_image_path = input_dir / "reciter_processed.png"
                        reciter_image_path = await video_gen.process_reciter_image(
                            raw_image_path, 
                            processed_image_path
                        )
                    else:
                        logger.warning(f"Reciter profile image not found in {profile_dir} for {self.params.reciter_id}")
                except Exception as e:
                    logger.warning(f"Failed to process reciter image: {e}")
            else:
                logger.warning("Basmalah audio not found, skipping intro")
                include_intro = False
        
        # Add ayah audio files
        for ayah in surah.ayahs:
            audio_path = input_dir / f"{ayah.absolute_number}.mp3"
            audio_files.append(audio_path)
        
        # Concatenate all audio files
        logger.info(f"Concatenating {len(audio_files)} audio files...")
        concat_audio = input_dir / "complete_audio.mp3"
        await video_gen._create_audio_concat_file(audio_files, concat_audio)
        
        # Generate master ASS file with absolute timestamps
        logger.info("Generating master ASS file...")
        master_ass = input_dir / "master.ass"
        self.subtitle_engine.generate_master_ass_file(
            surah, 
            master_ass,
            include_intro=include_intro,
            intro_duration=intro_duration
        )
        
        # Calculate total duration
        total_duration = sum(ayah.duration_seconds for ayah in surah.ayahs)
        if include_intro:
            total_duration += intro_duration
        
        logger.info(f"Total video duration: {total_duration:.2f}s")
        
        # Generate complete video in single pass
        final_path = output_dir / f"{surah.number}_{surah.translation_language}_{self.params.orientation}.mp4"
        await video_gen.generate_complete_video(
            total_duration=total_duration,
            master_ass=master_ass,
            audio_path=concat_audio,
            output_path=final_path,
            reciter_image=reciter_image_path,
            intro_duration=intro_duration if include_intro else 0.0
        )
        
        logger.info(f"✓ Video generation complete: {final_path.name}")
        return final_path

        return final_path
