"""Settings management using Pydantic for configuration validation."""

from pathlib import Path
from typing import Dict, Optional
from functools import lru_cache

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class QuranAPISettings(BaseSettings):
    """Quran API configuration."""
    
    base_url: str = "https://api.alquran.cloud/v1"
    audio_cdn: str = "https://cdn.islamic.network/quran/audio"
    timeout: int = 30


class VideoOrientationSettings(BaseSettings):
    """Video dimensions and background settings."""
    
    width: int
    height: int
    background_image: str
    background_video: str
    background_clean: Optional[str] = None


class VerticalVideoSettings(VideoOrientationSettings):
    """Vertical video specific settings."""
    
    chroma_color: str = "0x00FFFF"
    chroma_similarity: float = 0.10
    chroma_blend: float = 0.20


class VideoSettings(BaseSettings):
    """Video configuration."""
    
    background_type: str = "image"  # "image" or "video"
    readability_overlay: bool = False
    horizontal: VideoOrientationSettings
    vertical: VerticalVideoSettings


class FontSettings(BaseSettings):
    """Font configuration."""
    
    arabic: str = "Scheherazade"
    arabic_number: str = "KFGQPC Uthmanic Script HAFS"
    latin: str = "Arial"
    sizes: Dict[str, float] = Field(default_factory=lambda: {
        "min": 24,
        "max": 60,
        "arabic_boost": 2.25,
        "transliteration_nerf": 0.85,
    })


class FFmpegSettings(BaseSettings):
    """FFmpeg encoding settings."""
    
    video_codec: str = "libx264"
    audio_codec: str = "aac"
    video_bitrate: str = "192k"
    audio_bitrate: str = "192k"
    crf: int = 23
    preset: str = "veryfast"
    pixel_format: str = "yuv420p"


class YouTubeSettings(BaseSettings):
    """YouTube API settings."""
    
    credentials_path: str = "./credentials/youtube_credentials.json"
    category_id: str = "10"
    privacy_status: str = "public"
    region_code: str = "ES"
    default_language: str = "es"


class PathSettings(BaseSettings):
    """Directory paths."""
    
    input_dir: str = "./inputs"
    output_dir: str = "./outputs"
    temp_dir: str = "./temp"


class TranslatorSettings(BaseSettings):
    """Language to translator ID mapping."""
    
    es: str = "es.garcia"
    fr: str = "fr.hamidullah"
    en: str = "en.sahih"
    hi: str = "hi.farooq"
    


class Settings(BaseSettings):
    """Main application settings."""
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )
    
    quran_api: QuranAPISettings
    video: VideoSettings
    fonts: FontSettings
    ffmpeg: FFmpegSettings
    youtube: YouTubeSettings
    paths: PathSettings
    translators: TranslatorSettings
    
    # Environment variable overrides
    log_level: str = Field(default="INFO", env="LOG_LEVEL")
    ffmpeg_path: Optional[str] = Field(default=None, env="FFMPEG_PATH")
    youtube_credentials_path: Optional[str] = Field(default=None, env="YOUTUBE_CREDENTIALS_PATH")
    input_dir_override: Optional[str] = Field(default=None, env="INPUT_DIR")
    output_dir_override: Optional[str] = Field(default=None, env="OUTPUT_DIR")
    temp_dir_override: Optional[str] = Field(default=None, env="TEMP_DIR")
    
    @classmethod
    def from_yaml(cls, config_path: Path = Path("config.yaml")) -> "Settings":
        """Load settings from YAML file."""
        if not config_path.exists():
            raise FileNotFoundError(f"Configuration file not found: {config_path}")
        
        with open(config_path, "r", encoding="utf-8") as f:
            config_data = yaml.safe_load(f)
        
        # Convert nested dicts to appropriate models
        video_config = config_data.get("video", {})
        return cls(
            quran_api=QuranAPISettings(**config_data.get("quran_api", {})),
            video=VideoSettings(
                background_type=video_config.get("background_type", "image"),
                readability_overlay=video_config.get("readability_overlay", False),
                horizontal=VideoOrientationSettings(**video_config["horizontal"]),
                vertical=VerticalVideoSettings(**video_config["vertical"]),
            ),
            fonts=FontSettings(**config_data.get("fonts", {})),
            ffmpeg=FFmpegSettings(**config_data.get("ffmpeg", {})),
            youtube=YouTubeSettings(**config_data.get("youtube", {})),
            paths=PathSettings(**config_data.get("paths", {})),
            translators=TranslatorSettings(**config_data.get("translators", {})),
        )
    
    def get_input_dir(self) -> Path:
        """Get input directory with environment override."""
        return Path(self.input_dir_override or self.paths.input_dir)
    
    def get_output_dir(self) -> Path:
        """Get output directory with environment override."""
        return Path(self.output_dir_override or self.paths.output_dir)
    
    def get_temp_dir(self) -> Path:
        """Get temp directory with environment override."""
        return Path(self.temp_dir_override or self.paths.temp_dir)
    
    def get_translator_id(self, language: str) -> str:
        """Get translator ID for language code."""
        translator_map = {
            "es": self.translators.es,
            "fr": self.translators.fr,
            "en": self.translators.en,
            "hi": self.translators.hi,
        }
        if language not in translator_map:
            raise ValueError(f"Unsupported language: {language}. Supported: es, fr, en, hi")
        return translator_map[language]


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings.from_yaml()
