"""Ayah data model."""

from dataclasses import dataclass, field
from typing import Dict, Union


@dataclass
class Ayah:
    """Represents a single ayah (verse) with all associated data."""
    
    absolute_number: int
    """Global ayah number (1-6236)."""
    
    number: int
    """Ayah number within the surah."""
    
    arabic_text: str
    """Original Arabic text."""
    
    translation_text: str
    """Translated text in target language."""
    
    transliteration_text: str
    """Romanized transliteration."""
    
    juz: int
    """Juz (part) number this ayah belongs to."""
    
    sajda: Union[bool, Dict]
    """Prostration information (bool or dict with details)."""
    
    duration_seconds: float = 0.0
    """Audio duration in seconds."""
    
    font_sizes: Dict[str, float] = field(default_factory=dict)
    """Font sizes for each text type: {arabic, spanish, transliteration}."""
    
    positions: Dict[str, Dict[str, float]] = field(default_factory=dict)
    """Screen positions for each text: {arabic: {x, y}, spanish: {x, y}, transliteration: {x, y}}."""
    
    def __post_init__(self):
        """Initialize empty dicts if not provided."""
        if not self.font_sizes:
            self.font_sizes = {"arabic": 0, "spanish": 0, "transliteration": 0}
        if not self.positions:
            self.positions = {
                "arabic": {"x": 0, "y": 0},
                "spanish": {"x": 0, "y": 0},
                "transliteration": {"x": 0, "y": 0},
            }
