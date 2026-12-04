
import logging
import textwrap
from pathlib import Path
from typing import Optional, Tuple, List

from src.core.subtitle_engine import SubtitleEngine
from src.core.video_generator import VideoGenerator
from src.models.surah import SurahData
from src.models.video_params import VideoGenerationParams
from src.utils.ffmpeg_wrapper import FFmpegWrapper
from src.config import get_settings, constants

logger = logging.getLogger(__name__)

class ThumbnailGenerator:
    """Generates panoramic thumbnails for TikTok."""

    def __init__(self, params: VideoGenerationParams):
        """
        Initialize thumbnail generator.
        
        Args:
            params: Video generation parameters
        """
        self.params = params
        self.settings = get_settings()
        self.ffmpeg = FFmpegWrapper(self.settings.ffmpeg_path)
        
        # Panoramic dimensions
        self.width = 3240  # 1080 * 3
        self.height = 1442
        self.section_width = 1080
        
    async def generate_panoramic(self, surah: SurahData) -> List[Path]:
        """
        Generate panoramic thumbnail and split into 3 sections.
        
        Args:
            surah: Surah data
            
        Returns:
            List of paths to generated sections [1, 2, 3]
        """
        logger.info(f"Generating panoramic thumbnail for Surah {surah.number}...")
        
        output_dir = Path("outputs/thumbnails")
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Paths
        master_path = output_dir / f"master_{surah.number}_{self.params.language}.jpg"
        
        # 1. Prepare Background (Panoramic)
        background_path = self._get_background_path()
        
        # 2. Process Reciter Image
        reciter_image_path = await self._prepare_reciter_image()
        
        # 3. Generate Master ASS (Overlay Text for 3240x1442)
        ass_path = output_dir / f"master_{surah.number}.ass"
        await self._generate_panoramic_ass(surah, ass_path)
        
        # 4. Generate Master Image
        await self._compose_master_image(
            background_path,
            reciter_image_path,
            ass_path,
            master_path
        )
        
        # 5. Split into 3 sections
        section_paths = []
        for section in [1, 2, 3]:
            section_path = output_dir / f"thumb_{surah.number}_{self.params.language}_{section}.jpg"
            await self._extract_section(master_path, section_path, section)
            section_paths.append(section_path)
            
        return section_paths

    def _get_background_path(self) -> Path:
        """Get path to background image."""
        # 1. Use explicit override from params if provided
        if self.params.background_path and self.params.background_path.exists():
            return self.params.background_path.resolve()

        # Try to find a panoramic background
        pano_bg = Path("inputs/backgrounds/panorama.jpg")
        if pano_bg.exists():
            return pano_bg.resolve()
        
        # Fallback to standard vertical background
        # We will scale this up in composition
        vertical_bg = Path(self.settings.video.vertical.background_image)
        if vertical_bg.exists():
            return vertical_bg.resolve()
            
        raise FileNotFoundError("No suitable background found")

    async def _prepare_reciter_image(self) -> Optional[Path]:
        """Prepare rounded reciter image with Gold Border."""
        input_dir = self.params.get_reciter_input_dir()
        output_path = input_dir / "reciter_processed_thumb_pano_gold.png"
        
        # Look for profile image
        profile_dir = Path("inputs/profile")
        raw_image_path = None
        
        for ext in [".jpg", ".jpeg", ".png", ".webp"]:
            candidate = profile_dir / f"{self.params.reciter_id}{ext}"
            if candidate.exists():
                raw_image_path = candidate
                break
                
        if not raw_image_path:
            logger.warning(f"Reciter profile image not found for {self.params.reciter_id}")
            return None
            
        if output_path.exists():
            output_path.unlink()
            
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        
        # Reverting to simple rounding logic to avoid FFmpeg filter errors
        # We will keep the size large (500) for quality
        size = 500
        radius = size // 2
        
        filter_complex = (
            f"scale='if(gt(iw,ih),{size},-2)':'if(gt(iw,ih),-2,{size})',"
            f"pad={size}:{size}:(ow-iw)/2:(oh-ih)/2:color=0x00000000,"
            "format=rgba,"
            f"geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='255*lte(pow(X-{radius},2)+pow(Y-{radius},2),pow({radius},2))'"
        )
        
        command = self.ffmpeg.build_command(
            "-y",
            "-loglevel", "error",
            "-i", str(raw_image_path),
            "-filter_complex", filter_complex,
            str(output_path),
        )
        
        await self.ffmpeg.execute(command)
        return output_path
    
    def _wrap_text(self, text: str, width: int = 20) -> str:
        """Wrap text into multiple lines with ASS line breaks."""
        lines = textwrap.wrap(text, width=width)
        return "\\N".join(lines)

    async def _generate_panoramic_ass(self, surah: SurahData, output_path: Path):
        """Generate ASS file with Enhanced Visual Design."""
        
        arabic_font = self.settings.fonts.arabic
        latin_font = self.settings.fonts.latin
        
        # Colors (BGR for ASS)
        # Gold: RGB(255, 215, 0) -> BGR(00, D7, FF) -> &H00D7FF
        COLOR_GOLD = "&H00D7FF"
        COLOR_WHITE = "&H00FFFFFF"
        COLOR_BLACK = "&H00000000"
        COLOR_SHADOW = "&H40000000" # Semi-transparent black
        
        # Center points for each section
        x_sec1 = 540   # Left Center
        x_sec2 = 1620  # Middle Center
        x_sec3 = 2700  # Right Center
        
        # Prepare text with wrapping
        reciter_name = self._wrap_text(surah.reciter_name, width=20)
        english_name = self._wrap_text(surah.name_english, width=30)
        
        content = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {self.width}
PlayResY: {self.height}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: ArabicTitle,{arabic_font},400,{COLOR_WHITE},{COLOR_WHITE},{COLOR_BLACK},{COLOR_SHADOW},1,0,0,0,100,100,0,0,1,5,2,5,0,0,0,1
Style: EnglishTitle,{latin_font},150,{COLOR_WHITE},{COLOR_WHITE},{COLOR_BLACK},{COLOR_SHADOW},1,0,0,0,100,100,0,0,1,4,2,5,0,0,0,1
Style: Reciter,{latin_font},100,{COLOR_WHITE},{COLOR_WHITE},{COLOR_BLACK},{COLOR_SHADOW},1,0,0,0,100,100,0,0,1,3,2,5,0,0,0,1
Style: Meta,{latin_font},110,{COLOR_WHITE},{COLOR_WHITE},{COLOR_BLACK},{COLOR_SHADOW},1,0,0,0,100,100,0,0,1,2,2,5,0,0,0,1
Style: BigNumber,{latin_font},200,{COLOR_WHITE},{COLOR_WHITE},{COLOR_BLACK},{COLOR_SHADOW},1,0,0,0,100,100,0,0,1,5,0,5,0,0,0,1
Style: JuzTitle,{latin_font},200,{COLOR_WHITE},{COLOR_WHITE},{COLOR_BLACK},{COLOR_SHADOW},1,0,0,0,100,100,0,0,1,3,2,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
        # Layout Strategy: Distributed across 3 sections
        
        # --- SECTION 1 (Left) ---
        # Reciter Photo is overlayed via FFmpeg at center (y=721)
        # Reciter Name at bottom
        content += f"Dialogue: 0,0:00:00.00,0:00:05.00,Reciter,,0,0,0,,{{\\pos({x_sec1},200)}}{reciter_name}\n"
        
        # --- SECTION 2 (Center) ---
        # Surah Arabic (Main Focus)
        content += f"Dialogue: 0,0:00:00.00,0:00:05.00,ArabicTitle,,0,0,0,,{{\\pos({x_sec2},200)}}{surah.name_arabic}\n"
        # Surah English (Below Arabic)
        content += f"Dialogue: 0,0:00:00.00,0:00:05.00,EnglishTitle,,0,0,0,,{{\\pos({x_sec2},550)}}{english_name}\n"
        # Translation Name (Below English) - Using Meta style
        content += f"Dialogue: 0,0:00:00.00,0:00:05.00,Meta,,0,0,0,,{{\\pos({x_sec2},700)}}({surah.name_spanish})\n"
        
        # --- SECTION 3 (Right) ---
        # Big Number
        content += f"Dialogue: 0,0:00:00.00,0:00:05.00,BigNumber,,0,0,0,,{{\\pos({x_sec3},200)}}Surah {surah.number}\n"
        # Juz Info
        content += f"Dialogue: 0,0:00:00.00,0:00:05.00,JuzTitle,,0,0,0,,{{\\pos({x_sec3},550)}}Juz {surah.juz}\n"
        
        # --- LANGUAGE LABELS (Bottom Center of each section) ---
        # y=1250 (near bottom)
        content += f"Dialogue: 0,0:00:00.00,0:00:05.00,BigNumber,,0,0,0,,{{\\pos({x_sec1},1250)}}ENG\n"
        content += f"Dialogue: 0,0:00:00.00,0:00:05.00,BigNumber,,0,0,0,,{{\\pos({x_sec2},1250)}}FR\n"
        content += f"Dialogue: 0,0:00:00.00,0:00:05.00,BigNumber,,0,0,0,,{{\\pos({x_sec3},1250)}}ESP\n"
        
        output_path.write_text(content, encoding="utf-8")

    async def _compose_master_image(
        self, 
        background: Path, 
        reciter_image: Optional[Path], 
        ass_path: Path, 
        output_path: Path
    ):
        """Create the 3240x1442 master image."""
        
        ass_path_str = str(ass_path).replace('\\', '/').replace(':', '\\:')
        
        # Background: Scale from vertical to cover panoramic
        filter_complex = (
            f"[0:v]scale=-2:{self.height}[scaled];"
            f"[scaled]scale={self.width}:{self.height}:force_original_aspect_ratio=increase,"
            f"crop={self.width}:{self.height}:(iw-ow)/2:(ih-oh)/2[bg_full]"
        )
        current_stream = "[bg_full]"
        
        # Overlay Reciter Image in SECTION 1
        if reciter_image:
            # We use the processed image (Size 500x500)
            img_size = 500
            
            # Section 1 Center X = 540
            # Origin X = 540 - 250 = 290
            # Center Y = 721
            # Origin Y = 721 - 250 = 471
            
            overlay_x = "290"
            overlay_y = "471"
            
            filter_complex += f";{current_stream}[1:v]overlay={overlay_x}:{overlay_y}[bg_reciter]"
            current_stream = "[bg_reciter]"
            
        # Apply ASS
        filter_complex += f";{current_stream}ass='{ass_path_str}'[outv]"
        
        inputs = ["-i", str(background)]
        if reciter_image:
            inputs.extend(["-i", str(reciter_image)])
            
        command = self.ffmpeg.build_command(
            "-y",
            "-loglevel", "error",
            *inputs,
            "-filter_complex", filter_complex,
            "-map", "[outv]",
            "-frames:v", "1",
            "-q:v", "2",
            str(output_path),
        )
        
        await self.ffmpeg.execute(command)
        logger.info(f"Generated master panoramic image: {output_path}")

    async def _extract_section(self, master_path: Path, output_path: Path, section: int):
        """Crop section from master image."""
        
        # Section 1: x=0
        # Section 2: x=1080
        # Section 3: x=2160
        
        x_offset = (section - 1) * self.section_width
        
        command = self.ffmpeg.build_command(
            "-y",
            "-loglevel", "error",
            "-i", str(master_path),
            "-vf", f"crop={self.section_width}:{self.height}:{x_offset}:0",
            "-frames:v", "1",
            "-q:v", "2",
            str(output_path),
        )
        
        await self.ffmpeg.execute(command)
        logger.debug(f"Extracted section {section}: {output_path}")
