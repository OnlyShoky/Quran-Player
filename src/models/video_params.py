"""Video generation parameters and metadata models."""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class VideoGenerationParams:
    """Parameters for video generation workflow."""
    
    surah_number: int
    """Surah number to generate (1-114)."""
    
    reciter_id: str
    """Reciter identifier (e.g., 'ar.husary')."""
    
    reciter_full_name: str
    """Full display name of reciter for metadata."""
    
    bitrate: str = "128"
    """Audio bitrate: '64' or '128'."""
    
    include_basmalah: bool = True
    """Include Basmalah intro clip."""
    
    duration_no_basmalah: float = 2.0
    """Duration of silent intro if Basmalah audio doesn't exist."""
    
    playlist_id: str = ""
    """YouTube playlist ID to add video to."""
    
    language: str = "es"
    """Translation language code: 'es', 'fr', or 'en'."""
    
    orientation: str = "horizontal"
    """Video orientation: 'horizontal' (1920x1080) or 'vertical' (1080x1920)."""
    
    output_dir: Path = Path("./outputs")
    """Output directory for final videos."""
    
    input_dir: Path = Path("./inputs")
    """Input directory for images and resources."""
    
    temp_dir: Path = Path("./temp")
    """Temporary directory for intermediate files."""
    
    upload_youtube: bool = False
    """Whether to upload to YouTube after generation."""
    
    publish_now: bool = False
    """Whether to publish immediately."""
    
    scheduled_time: Optional[str] = None
    """Scheduled time (HH:MM or YYYY-MM-DD HH:MM)."""
    
    dry_run: bool = False
    """Validate parameters without generating video."""
    
    background_start_time: float = 0.0
    """Start time in seconds for background video (useful when reusing same background across multiple videos)."""

    background_path: Optional[Path] = None
    """Optional override for background image path."""

    background_type: str = "image"
    """Background type: 'image' or 'video'."""
    
    def __post_init__(self):
        """Ensure paths are Path objects and validate scheduling."""
        if not isinstance(self.output_dir, Path):
            self.output_dir = Path(self.output_dir)
        if not isinstance(self.input_dir, Path):
            self.input_dir = Path(self.input_dir)
        if not isinstance(self.temp_dir, Path):
            self.temp_dir = Path(self.temp_dir)
            
        # Parse scheduled time if provided
        if self.scheduled_time:
            self.scheduled_time = self._parse_scheduled_time(self.scheduled_time)
            
    def _parse_scheduled_time(self, time_str: str) -> str:
        """
        Parse scheduled time string to ISO 8601 in Madrid/Paris timezone (Europe/Madrid).
        
        Formats:
        - "HH:MM" -> Today at HH:MM Madrid time (if future) or Tomorrow at HH:MM Madrid time
        - "YYYY-MM-DD HH:MM" -> Exact datetime in Madrid time
        """
        from datetime import datetime, timedelta
        import pytz
        
        try:
            # Use Madrid/Paris timezone (Europe/Madrid handles UTC+1/UTC+2 with DST)
            madrid_tz = pytz.timezone('Europe/Madrid')
            now_madrid = datetime.now(madrid_tz)
            
            # Try parsing full datetime
            try:
                dt_naive = datetime.strptime(time_str, "%Y-%m-%d %H:%M")
                # Localize to Madrid timezone
                dt = madrid_tz.localize(dt_naive)
            except ValueError:
                # Try parsing time only "HH:MM"
                try:
                    t = datetime.strptime(time_str, "%H:%M").time()
                    dt_naive = datetime.combine(now_madrid.date(), t)
                    dt = madrid_tz.localize(dt_naive)
                    
                    # If time has passed today, schedule for tomorrow
                    if dt <= now_madrid:
                        dt_naive += timedelta(days=1)
                        dt = madrid_tz.localize(dt_naive)
                except ValueError:
                    raise ValueError(f"Invalid time format: {time_str}. Use 'HH:MM' or 'YYYY-MM-DD HH:MM'")
            
            # Validate future time
            if dt <= now_madrid:
                raise ValueError(f"Scheduled time must be in the future. Got {dt}, now is {now_madrid}")
                
            return dt.isoformat()
            
        except Exception as e:
            raise ValueError(f"Error parsing scheduled time: {e}")
    
    def get_reciter_input_dir(self) -> Path:
        """Get reciter-specific input directory."""
        return self.input_dir / self.reciter_id
    
    def get_reciter_output_dir(self) -> Path:
        """Get reciter-specific output directory."""
        return self.output_dir / self.reciter_id


@dataclass
class VideoMetadata:
    """YouTube video metadata."""
    
    title: str
    """Video title."""
    
    description: str
    """Video description."""
    
    tags: str
    """Comma-separated tags."""
    
    category_id: str = "10"
    """YouTube category ID (10 = Music)."""
    
    privacy_status: str = "public"
    """Privacy status: 'public', 'private', or 'unlisted'."""
    
    made_for_kids: bool = False
    """Whether video is made for kids."""
    
    region_code: str = "ES"
    """Target region code."""
    
    default_language: str = "es"
    """Default language code."""
    
    playlist_id: str = ""
    """YouTube playlist ID."""

    metadata_generated_at: str = ""
    """ISO 8601 timestamp of generation."""
    
    scheduling: Optional[dict] = None
    """Scheduling options."""
    
    @classmethod
    def from_surah_data(
        cls,
        surah: "SurahData",
        reciter_full_name: str,
        language: str = "es",
        playlist_url: Optional[str] = None,
        playlist_id: str = "",
        scheduling: Optional[dict] = None,
    ) -> "VideoMetadata":
        """Generate metadata from surah data."""
        from datetime import datetime, timezone
        from src.config.constants import get_text
        
        # Helper to get text for this language
        def t(key, **kwargs):
            return get_text(key, lang=language, **kwargs)
            
        title = t(
            "video_title",
            english_name=surah.name_english,
            number=surah.number,
            reciter_name=reciter_full_name
        )
        
        description_parts = [
            t("video_desc_header", english_name=surah.name_english, number=surah.number, reciter_name=reciter_full_name),
            "\n" + t("video_desc_body", english_name=surah.name_english, reciter_name=reciter_full_name) + "\n",
            "\nDonaciones:",
            "PayPal: https://www.paypal.com/donate/?hosted_button_id=P49L3AK8RDVMN",
            "BuyMeACoffee: https://buymeacoffee.com/shoky\n",
            "\n" + t("video_desc_notes", english_name=surah.name_english, spanish_name=surah.name_spanish, number=surah.number),
            f"- {t('video_desc_arabic')}: {surah.name_arabic}",
            f"- {t('video_desc_translit')}: {surah.name_english}",
            f"- {t('video_desc_trans_by')}\n",
            "\n" + t("disclaimer") + "\n",
            "\n" + t("links_header"),
        ]
        
        if playlist_url:
            description_parts.append(f"{t('playlist_text')}: {playlist_url}")
        
        description_parts.extend([
            t("resources_header"),
            "- https://alquran.cloud/api",
            "- https://alquran.cloud/cdn\n",
            "\n" + t("special_thanks"),
            t("sponsors") + "\n",
            "\n" + t("social_header"),
            "Facebook: https://www.facebook.com/glocky.verse/",
            "Instagram: https://www.instagram.com/glocky_verse/",
            "TikTok: https://www.tiktok.com/@Glocky_7",
            "Canal de YouTube: https://www.youtube.com/@Glocky_7\n",
        ])

        import re
        raw_tags_str = t("tags", reciter_name=reciter_full_name)
        tag_items = [item.strip() for item in raw_tags_str.split(",") if item.strip()]
        if reciter_full_name and reciter_full_name.lower() not in {x.lower() for x in tag_items}:
            tag_items.append(reciter_full_name)

        def _to_hashtag(label: str) -> str:
            cleaned = re.sub(r"[^\w\s]", "", label, flags=re.UNICODE)
            parts = cleaned.split()
            if len(parts) > 1:
                return "#" + "".join(p[:1].upper() + p[1:] for p in parts)
            return "#" + cleaned

        hashtags_line = " ".join(_to_hashtag(item) for item in tag_items if item)

        description_parts.extend([
            "\n" + t("contact_header"),
            t("business_email") + "\n",
            "\nHashtags / SEO:",
            hashtags_line,
        ])

        description = "\n".join(description_parts)

        tags = ",".join(tag_items)
        
        return cls(
            title=title,
            description=description,
            tags=tags,
            playlist_id=playlist_id,
            default_language=language,
            region_code=language.upper() if len(language) == 2 else "ES", # Simple heuristic
            metadata_generated_at=datetime.now(timezone.utc).isoformat(),
            scheduling=scheduling
        )

    def to_dict(self) -> dict:
        """Convert to dictionary with correct types for JSON output."""
        data = {
            "title": self.title,
            "description": self.description,
            "tags": [tag.strip() for tag in self.tags.split(",")],
            "playlist_id": self.playlist_id,
            "category_id": self.category_id,
            "language": self.default_language,
            "privacy_status": self.privacy_status,
            "metadata_generated_at": self.metadata_generated_at
        }
        
        if self.scheduling:
            data["scheduling"] = self.scheduling
            
        return data
