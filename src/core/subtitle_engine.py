"""Subtitle generation engine for ASS files."""

import logging
from pathlib import Path
from typing import Dict

from src.config.constants import (
    MIN_FONT_SIZE,
    MAX_FONT_SIZE,
    MIN_SPACING,
    MAX_SPACING,
    ARABIC_FONT_BOOST,
    TRANS_FONT_NERF,
    MAX_CHARACTERS,
    MAX_LINES,
    MAX_LINES,
    get_text,
    TRANSLATORS,
)
from src.models.ayah import Ayah
from src.models.surah import SurahData
from src.config.settings import get_settings

logger = logging.getLogger(__name__)


class SubtitleEngine:
    """
    Generates ASS subtitle files for Quran videos.
    
    Implements the exact font sizing algorithm from the n8n workflow (lines 382-489).
    """
    
    def __init__(self, orientation: str = "horizontal", language: str = "es"):
        """
        Initialize subtitle engine.
        
        Args:
            orientation: 'horizontal' (1920x1080) or 'vertical' (1080x1920)
            language: Language code ('es', 'fr', 'en', 'hi')
        """
        self.orientation = orientation
        self.language = language
        
        if orientation == "horizontal":
            self.screen_width = 1920
            self.screen_height = 1080
            self.header_height = self.screen_height // 3
        else:  # vertical
            self.screen_width = 1080
            self.screen_height = 1920
            self.header_height = int(self.screen_height * 0.25)
        
        self.text_area_height = self.screen_height - self.header_height
        self.settings = get_settings()
    
    def calculate_text_metrics(self, ayah: Ayah) -> None:
        """
        Calculate font sizes and positions for an ayah.
        
        Implements algorithm from workflow lines 415-489.
        Updates ayah.font_sizes and ayah.positions in-place.
        
        Args:
            ayah: Ayah object to calculate metrics for
        """
        # Get settings
        sizes = self.settings.fonts.sizes
        min_font = sizes["min"]
        max_font = sizes["max"]
        
        # Get text lengths
        arabic_length = len(ayah.arabic_text.strip())
        spanish_length = len(ayah.translation_text.strip())
        translit_length = len(ayah.transliteration_text.strip())
        
        # Calculate length factor (0-1)
        max_length = max(arabic_length, spanish_length, translit_length)
        length_factor = min(max_length / MAX_CHARACTERS, 1.0)
        
        # Calculate spacing (inverted: more space for short text)
        spacing = MAX_SPACING - (length_factor * (MAX_SPACING - MIN_SPACING))
        
        # Calculate base font sizes
        base_arabic_font = max(
            min_font,
            round(min_font + (1 - length_factor) * (max_font - min_font))
        )
        spanish_font = max(
            min_font,
            round(min_font + (1 - length_factor) * (max_font - 5 - min_font))
        )
        translit_font = max(
            min_font,
            round(min_font + (1 - length_factor) * (max_font - 10 - min_font))
        ) * sizes["transliteration_nerf"]
        
        # Apply Arabic boost
        arabic_font = round(base_arabic_font * sizes["arabic_boost"])
        
        # Calculate estimated line heights
        arabic_chars_per_line = max(30, 60 * (1 - length_factor))
        spanish_chars_per_line = max(40, 80 * (1 - length_factor))
        translit_chars_per_line = max(50, 100 * (1 - length_factor))
        
        arabic_lines = min(MAX_LINES, round(arabic_length / arabic_chars_per_line) + 1)
        spanish_lines = min(MAX_LINES, round(spanish_length / spanish_chars_per_line) + 1)
        translit_lines = min(MAX_LINES, round(translit_length / translit_chars_per_line) + 1)
        
        # Calculate heights
        arabic_height = arabic_lines * base_arabic_font * 1.3
        spanish_height = spanish_lines * spanish_font * 1.3
        translit_height = translit_lines * translit_font * 1.3
        
        total_height = arabic_height + spanish_height + translit_height + (spacing * 2)
        
        # Apply scale factor if content exceeds area
        scale_factor = 1.0
        if total_height > self.text_area_height:
            scale_factor = self.text_area_height / total_height
        
        # Ensure minimum font sizes
        ensure_min = lambda size: max(round(size * scale_factor), int(min_font))
        
        ayah.font_sizes = {
            "arabic": ensure_min(arabic_font),
            "spanish": ensure_min(spanish_font),
            "transliteration": ensure_min(translit_font),
        }
        
        # Calculate positions (centered, stacked vertically)
        current_y = self.header_height
        center_x = self.screen_width // 2
        
        ayah.positions = {
            "arabic": {
                "x": center_x,
                "y": round(current_y)
            },
            "spanish": {
                "x": center_x,
                "y": round(current_y + arabic_height * scale_factor * 0.9 + spacing * scale_factor)
            },
            "transliteration": {
                "x": center_x,
                "y": round(current_y + (arabic_height + spanish_height) * scale_factor * 0.8 + spacing * 2 * scale_factor)
            }
        }
        
        logger.debug(
            f"Ayah {ayah.number}: fonts={ayah.font_sizes}, "
            f"text_lengths=({arabic_length}, {spanish_length}, {translit_length})"
        )
    
    def generate_ayah_ass_file(
        self,
        ayah: Ayah,
        surah: SurahData,
        duration: float,
        output_path: Path,
    ) -> Path:
        """Generate ASS subtitle file for a single ayah."""
        duration_str = self._format_duration(duration)
        use_overlay = self.settings.video.readability_overlay
        
        # Header setup
        content = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {self.screen_width}
PlayResY: {self.screen_height}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: ArabicTitle,{self.settings.fonts.arabic},150,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,0,5,0,0,0,1
Style: EnglishTitle,{self.settings.fonts.latin},60,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,2,0,5,0,0,50,1
"""
        # Add styles based on mode
        if use_overlay:
            # Combined Block Style (Light Gray Transparent Box)
            # &HB2 = ~30% Opacity. Outline acts as padding for visibility.
            content += f"""Style: CombinedBlock,{self.settings.fonts.latin},{ayah.font_sizes['spanish']},&H00FFFFFF,&H000000FF,&HB2E0E0E0,&HB2E0E0E0,0,0,0,0,100,100,0,0,3,25,0,5,60,60,50,1
"""
        else:
            # Fallback Standard Styles (Outline only, no background box)
            content += f"""Style: ArabicAyah,{self.settings.fonts.arabic},{ayah.font_sizes['arabic']},&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,3,2,5,20,20,250,1
Style: SpanishAyah,{self.settings.fonts.latin},{ayah.font_sizes['spanish']},&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,3,2,5,60,60,550,1
Style: Transliteration,{self.settings.fonts.latin},{ayah.font_sizes['transliteration']},&H50EEEEEE,&H000000FF,&H00000000,&H00000000,0,1,0,0,100,100,0,0,1,3,2,5,60,60,800,1
"""

        content += "\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        
        if self.orientation == "horizontal":
            content += f"""
; Top titles
Dialogue: 0,0:00:00.00,{duration_str},EnglishTitle,,0,0,0,,{{\\an8}}{surah.name_english} ({surah.name_spanish})
Dialogue: 0,0:00:00.00,{duration_str},ArabicTitle,,0,30,0,,{{\\an9}}{surah.name_arabic}
"""
        
        if use_overlay:
            # Combined Block Logic: Plate (Layer 0) + Text (Layer 1)
            center_x = self.screen_width // 2
            center_y = ayah.positions['spanish']['y'] 
            
            arabic_size = ayah.font_sizes['arabic']
            trans_size = ayah.font_sizes['transliteration']
            spanish_size = ayah.font_sizes['spanish']
            
            # FULL WIDTH Logic: Anchor at X=-100 and draw across
            box_width = self.screen_width + 200
            ar_lines = ayah.arabic_text.count('\n') + 1
            es_lines = ayah.translation_text.count('\n') + 1
            box_h = int((arabic_size * ar_lines * 1.6) + (spanish_size * es_lines * 1.4) + (trans_size * 1.3) + 180)
            
            hh = box_h // 2
            drawing = f"m 0 0 l {box_width} 0 l {box_width} {box_h} l 0 {box_h}"
            
            # Layer 0: Background Plate (Top-left anchor at X=-100)
            plate_y = center_y - hh
            content += f"Dialogue: 0,0:00:00.00,{duration_str},OverlayPlate,,0,0,0,,{{\\an7\\be40\\pos(-100,{plate_y})\\p1}}{drawing}{{\\p0}}\n"
            
            # Construct Multiline String (Layer 1)
            # Add separation spacer ({\fs24}\N) and brighten transliteration color
            text_block = (
                f"{{\\shad1.5\\fn{self.settings.fonts.arabic}\\fs{arabic_size}}}{ayah.arabic_text}\\N"
                f"{{\\fn{self.settings.fonts.latin}\\r\\shad1.5}}{ayah.translation_text}\\N"
                f"{{\\fs24}}\\N"
                f"{{\\fs{trans_size}\\c&HE8E8E8&\\alpha&H40&\\shad1.5}}{ayah.transliteration_text}"
            )
            
            content += f"""
; Combined Block Overlay
Dialogue: 1,0:00:00.00,{duration_str},CombinedBlock,,0,0,0,,{{\\an5\\pos({center_x},{center_y})}}{text_block}
"""
        else:
            # Old Logic: Separate Events
            content += f"""
; Middle of the screen: Ayah content with spacing
Dialogue: 0,0:00:00.00,{duration_str},ArabicAyah,,0,0,0,,{{\\pos({ayah.positions['arabic']['x']},{ayah.positions['arabic']['y']})}}{ayah.arabic_text}
Dialogue: 0,0:00:00.00,{duration_str},SpanishAyah,,0,0,0,,{{\\pos({ayah.positions['spanish']['x']},{ayah.positions['spanish']['y']})}}{ayah.translation_text}
Dialogue: 0,0:00:00.00,{duration_str},Transliteration,,0,0,0,,{{\\pos({ayah.positions['transliteration']['x']},{ayah.positions['transliteration']['y']})}}{ayah.transliteration_text}
"""
        
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(content, encoding="utf-8")
        logger.debug(f"Generated ASS file: {output_path}")
        return output_path
    
    def generate_intro_ass_file(
        self,
        surah: SurahData,
        duration: float,
        output_path: Path,
    ) -> Path:
        """
        Generate ASS file for intro/Basmalah clip.
        
        Implements template from workflow lines 476-484 (horizontal) or 483-493 (vertical).
        
        Args:
            surah: Surah data for title display
            duration: Intro clip duration
            output_path: Where to save the ASS file
            
        Returns:
            Path to generated file
        """
        duration_str = self._format_duration(duration)
        
        # Get translated labels
        reciter_label = get_text("reciter", self.language)
        trans_label = get_text("translation", self.language)
        surah_label = get_text("surah", self.language)
        juz_label = get_text("juz", self.language)
        type_label = get_text("type", self.language)
        basmalah_text = get_text("basmalah", self.language)
        
        translator_name = TRANSLATORS.get(self.language, "Sheikh Isa García")
        
        if self.orientation == "horizontal":
            # Horizontal intro (workflow line 476+)
            content = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: ArabicTitle,{self.settings.fonts.arabic},300,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,3,0,0,0,1
Style: Basmalah,{self.settings.fonts.arabic},250,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,3,0,0,0,1
Style: EnglishTitle,{self.settings.fonts.latin},100,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,3,0,0,0,1
Style: Reciter,{self.settings.fonts.latin},50,&H00CCCCCC,&H000000FF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,3,0,0,0,1
Style: MetaInfo,{self.settings.fonts.latin},50,&H00CCCCCC,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,3,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text

; === Surah Intro Clip (top aligned) ===
Dialogue: 0,0:00:00.00,{duration_str},Basmalah,,0,0,0,,{{\\an8}}{basmalah_text}
Dialogue: 0,0:00:00.00,{duration_str},EnglishTitle,,0,0,0,,{{\\an8}}{surah.name_english}
Dialogue: 0,0:00:00.00,{duration_str},EnglishTitle,,0,0,0,,{{\\an8}}({surah.name_spanish})
Dialogue: 0,0:00:00.00,{duration_str},ArabicTitle,,0,0,0,,{{\\an8}}{surah.name_arabic}
Dialogue: 0,0:00:00.00,{duration_str},Reciter,,0,0,0,,{{\\an8}}{reciter_label}: {surah.reciter_name}
Dialogue: 0,0:00:00.00,{duration_str},Reciter,,0,0,0,,{{\\an8}}{trans_label}: {translator_name}
Dialogue: 0,0:00:00.00,{duration_str},MetaInfo,,0,0,0,,{{\\an8}}{surah_label}: {surah.number} | {juz_label}: {surah.juz} | {type_label}: {surah.revelation_type}
"""
        else:
            # Vertical intro (workflow line 483+)
            content = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: ArabicTitle,{self.settings.fonts.arabic},300,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,3,0,0,0,1
Style: Basmalah,{self.settings.fonts.arabic},250,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,3,0,0,0,1
Style: EnglishTitle,{self.settings.fonts.latin},100,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,3,0,0,0,1
Style: Reciter,{self.settings.fonts.latin},50,&H00CCCCCC,&H000000FF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,3,0,0,0,1
Style: MetaInfo,{self.settings.fonts.latin},50,&H00CCCCCC,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,3,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text

; === Surah Intro Clip (top aligned) ===
Dialogue: 0,0:00:00.00,{duration_str},Basmalah,,0,0,200,,{{\\an8}}{basmalah_text}
Dialogue: 0,0:00:00.00,{duration_str},EnglishTitle,,0,0,200,,{{\\an8}}{surah.name_english}
Dialogue: 0,0:00:00.00,{duration_str},EnglishTitle,,0,0,200,,{{\\an8}}({surah.name_spanish})
Dialogue: 0,0:00:00.00,{duration_str},ArabicTitle,,0,0,200,,{{\\an8}}{surah.name_arabic}
Dialogue: 0,0:00:00.00,{duration_str},Reciter,,0,0,200,,{{\\an8}}{reciter_label}: {surah.reciter_name}
Dialogue: 0,0:00:00.00,{duration_str},Reciter,,0,0,200,,{{\\an8}}{trans_label}: {translator_name}

; === Meta info ===
Dialogue: 0,0:00:00.00,{duration_str},MetaInfo,,0,0,200,,{{\\an8}}{surah_label}: {surah.number} | {juz_label}: {surah.juz} | {type_label}: {surah.revelation_type}
"""
        
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        logger.debug(f"Generated intro ASS file: {output_path}")
        return output_path
    
    def _generate_ass_header(self, include_intro: bool, first_ayah: Ayah) -> str:
        """Generate ASS header with styles for master file."""
        header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {self.screen_width}
PlayResY: {self.screen_height}
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
"""
        
        # Add intro styles if needed
        if include_intro:
            header += f"""Style: Basmalah,{self.settings.fonts.arabic},250,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,3,0,5,0,0,0,1
Style: IntroEnglishTitle,{self.settings.fonts.latin},100,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,3,0,5,0,0,50,1
Style: IntroArabicTitle,{self.settings.fonts.arabic},150,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,0,5,0,0,0,1
"""
        
        # Global styles (used in intro and ayah sections)
        header += f"""Style: Reciter,{self.settings.fonts.latin},50,&H00CCCCCC,&H000000FF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,3,0,5,0,0,0,1
Style: MetaInfo,{self.settings.fonts.latin},48,&H00CCCCCC,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,3,0,5,0,0,0,1
"""
        # Style for Background Overlay Plate (Drawing)
        # Using &HB2E0E0E0 (30% Opacity)
        header += f"""Style: OverlayPlate,Arial,10,&HCC000000,&H000000FF,&HCC000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1
Style: CombinedBlock,{self.settings.fonts.latin},{first_ayah.font_sizes['spanish']},&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,60,60,50,1
"""

        # Add individual ayah styles (Fallback or for intro usage)
        # Use BorderStyle=1 to ensure NO background box
        header += f"""Style: ArabicTitle,{self.settings.fonts.arabic},150,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,0,5,0,0,0,1
Style: EnglishTitle,{self.settings.fonts.latin},60,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,1,0,0,0,100,100,0,0,1,2,0,5,0,0,50,1
Style: ArabicAyah,{self.settings.fonts.arabic},{first_ayah.font_sizes['arabic']},&H00FFFFFF,&H000000FF,&H30000000,&H00000000,0,0,0,0,100,100,0,0,1,3,1,5,20,20,250,1
Style: SpanishAyah,{self.settings.fonts.latin},{first_ayah.font_sizes['spanish']},&H00FFFFFF,&H000000FF,&H30000000,&H00000000,0,0,0,0,100,100,0,0,1,3,1,5,60,60,550,1
Style: Transliteration,{self.settings.fonts.latin},{first_ayah.font_sizes['transliteration']},&H50EEEEEE,&H000000FF,&H30000000,&H00000000,0,1,0,0,100,100,0,0,1,3,1,5,60,60,800,1
"""
        
        header += "\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n\n"
        return header
    
    def _generate_intro_events(self, surah: SurahData, intro_duration: float) -> str:
        """Generate intro/Basmalah events for master ASS."""
        intro_end = self._format_duration(intro_duration)
        
        # Vertical orientation requires top margin to avoid overlap with reciter image
        margin_v = "200" if self.orientation == "vertical" else "0"
        
        # Get translated labels
        reciter_label = get_text("reciter", self.language)
        trans_label = get_text("translation", self.language)
        surah_label = get_text("surah", self.language)
        juz_label = get_text("juz", self.language)
        type_label = get_text("type", self.language)
        basmalah_text = get_text("basmalah", self.language)
        
        translator_name = TRANSLATORS.get(self.language, "Sheikh Isa García")
        
        # Use exact same positioning as generate_intro_ass_file
        # {\an8} = top-center
        events = f"""; === Intro Section ===
Dialogue: 0,0:00:00.00,{intro_end},Basmalah,,0,0,{margin_v},,{{\\an8}}{basmalah_text}
Dialogue: 0,0:00:00.00,{intro_end},IntroEnglishTitle,,0,0,{margin_v},,{{\\an8}}{surah.name_english}
Dialogue: 0,0:00:00.00,{intro_end},IntroEnglishTitle,,0,0,{margin_v},,{{\\an8}}({surah.name_spanish})
Dialogue: 0,0:00:00.00,{intro_end},IntroArabicTitle,,0,0,{margin_v},,{{\\an8}}{surah.name_arabic}
Dialogue: 0,0:00:00.00,{intro_end},Reciter,,0,0,{margin_v},,{{\\an8}}{reciter_label}: {surah.reciter_name}
Dialogue: 0,0:00:00.00,{intro_end},Reciter,,0,0,{margin_v},,{{\\an8}}{trans_label}: {translator_name}
Dialogue: 0,0:00:00.00,{intro_end},MetaInfo,,0,0,{margin_v},,{{\\an8}}{surah_label}: {surah.number} | {juz_label}: {surah.juz} | {type_label}: {surah.revelation_type}

"""
        return events
    
    def _generate_ayah_events(self, ayah: Ayah, surah: SurahData, start_time: float) -> str:
        """Generate events for a single ayah with absolute timing."""
        start_str = self._format_duration(start_time)
        end_str = self._format_duration(start_time + ayah.duration_seconds)
        use_overlay = self.settings.video.readability_overlay
        
        events = f"; === Ayah {ayah.number} ===\n"
        
        # Add titles for horizontal orientation
        if self.orientation == "horizontal":
            events += f"Dialogue: 0,{start_str},{end_str},EnglishTitle,,0,0,0,,{{\\an8}}{surah.name_english} ({surah.name_spanish})\n"
            events += f"Dialogue: 0,{start_str},{end_str},ArabicTitle,,0,30,0,,{{\\an9}}{surah.name_arabic}\n"
            # Metadata: 
            events += f"Dialogue: 0,{start_str},{end_str},MetaInfo,,0,0,0,,{{\\pos(120,60)}}Surah {surah.number}\n"
            events += f"Dialogue: 0,{start_str},{end_str},MetaInfo,,0,0,0,,{{\\pos(1820,180)}}Juz {surah.juz}\n"
        
        if use_overlay:
            # Combined Block Logic: 
            # 1. Single background plate (Layer 0) - FULL WIDTH "left to right"
            # 2. Text (Layer 1)
            center_x = self.screen_width // 2
            center_y = ayah.positions['spanish']['y']
            
            arabic_size = ayah.font_sizes['arabic']
            trans_size = ayah.font_sizes['transliteration']
            spanish_size = ayah.font_sizes['spanish']
            
            # FULL WIDTH Logic: We anchor at X=-100 and draw across the screen
            box_width = self.screen_width + 200
            
            ar_lines = ayah.arabic_text.count('\n') + 1
            es_lines = ayah.translation_text.count('\n') + 1
            box_h = int((arabic_size * ar_lines * 1.6) + (spanish_size * es_lines * 1.4) + (trans_size * 1.3) + 180)
            
            hh = box_h // 2
            # Drawing starting from 0,0 relative to its position
            drawing = f"m 0 0 l {box_width} 0 l {box_width} {box_h} l 0 {box_h}"
            
            # Layer 0: Background Plate
            # Using \an7 (top-left) at X=-100 ensures it spans the whole width regardless of renderer quirks
            plate_y = center_y - hh
            events += f"Dialogue: 0,{start_str},{end_str},OverlayPlate,,0,0,0,,{{\\an7\\be40\\pos(-100,{plate_y})\\p1}}{drawing}{{\\p0}}\n"
            
            # Construct Multiline String (Layer 1)
            # Add separation spacer ({\fs24}\N) and brighten transliteration color
            text_block = (
                f"{{\\shad1.5\\fn{self.settings.fonts.arabic}\\fs{arabic_size}}}{ayah.arabic_text}\\N"
                f"{{\\fn{self.settings.fonts.latin}\\r\\shad1.5}}{ayah.translation_text}\\N"
                f"{{\\fs24}}\\N"
                f"{{\\fs{trans_size}\\c&HE8E8E8&\\alpha&H40&\\shad1.5}}{ayah.transliteration_text}"
            )
            
            events += f"Dialogue: 1,{start_str},{end_str},CombinedBlock,,0,0,0,,{{\\an5\\pos({center_x},{center_y})}}{text_block}\n\n"
        else:
            # Separate Lines Logic
            events += f"Dialogue: 0,{start_str},{end_str},ArabicAyah,,0,0,0,,{{\\pos({ayah.positions['arabic']['x']},{ayah.positions['arabic']['y']})}}{ayah.arabic_text}\n"
            events += f"Dialogue: 0,{start_str},{end_str},SpanishAyah,,0,0,0,,{{\\pos({ayah.positions['spanish']['x']},{ayah.positions['spanish']['y']})}}{ayah.translation_text}\n"
            events += f"Dialogue: 0,{start_str},{end_str},Transliteration,,0,0,0,,{{\\pos({ayah.positions['transliteration']['x']},{ayah.positions['transliteration']['y']})}}{ayah.transliteration_text}\n\n"
        
        return events
    
    def generate_master_ass_file(
        self,
        surah: SurahData,
        output_path: Path,
        include_intro: bool = False,
        intro_duration: float = 0.0
    ) -> Path:
        """
        Generate single master ASS file for entire surah with absolute timestamps.
        
        For single-pass video rendering. Each dialogue event uses cumulative 
        timestamp from video start instead of per-clip relative timestamps.
        """
        current_time = 0.0
        
        # Generate header with styles
        content = self._generate_ass_header(include_intro, surah.ayahs[0])
        
        # Add intro events if requested
        if include_intro:
            content += self._generate_intro_events(surah, intro_duration)
            current_time = intro_duration
        
        # Add each ayah's events with cumulative timestamps
        for ayah in surah.ayahs:
            content += self._generate_ayah_events(ayah, surah, current_time)
            current_time += ayah.duration_seconds
        
        # Write to file
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(content, encoding="utf-8")
        
        logger.info(f"Generated master ASS file: {output_path.name} (total duration: {current_time:.2f}s)")
        return output_path
    
    def _format_duration(self, seconds: float) -> str:
        """Format duration as H:MM:SS.cc for ASS timecodes."""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = seconds % 60
        return f"{hours}:{minutes:02d}:{secs:05.2f}"
