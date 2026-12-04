"""Metadata generator for YouTube uploads."""

import json
import logging
from pathlib import Path

from src.models.surah import SurahData
from src.models.video_params import VideoGenerationParams, VideoMetadata

logger = logging.getLogger(__name__)


class MetadataGenerator:
    """Generates YouTube metadata files."""
    
    def generate_metadata_file(
        self, 
        surah: SurahData, 
        params: VideoGenerationParams, 
        video_path: Path
    ) -> Path:
        """
        Generate metadata JSON file for a video.
        
        Args:
            surah: Surah data
            params: Video generation parameters
            video_path: Path to the generated video file
            
        Returns:
            Path to the generated JSON file
        """
        logger.info(f"Generating metadata for {video_path.name}...")
        
        # Generate metadata object
        metadata = VideoMetadata.from_surah_data(
            surah=surah,
            reciter_full_name=params.reciter_full_name,
            language=params.language,
            playlist_url=f"https://www.youtube.com/playlist?list={params.playlist_id}" if params.playlist_id else None,
            playlist_id=params.playlist_id,
            scheduling={
                "publish_now": params.publish_now,
                "scheduled_time": params.scheduled_time
            }
        )
        
        # Determine output path (same name as video but .json)
        json_path = video_path.with_suffix(".json")
        
        # Write to file
        try:
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(metadata.to_dict(), f, indent=2, ensure_ascii=False)
            
            logger.info(f"✓ Metadata saved to: {json_path}")
            return json_path
            
        except Exception as e:
            logger.error(f"Failed to save metadata file: {e}")
            raise
