"""Surah data model."""

from dataclasses import dataclass
from typing import List

from .ayah import Ayah


@dataclass
class SurahData:
    """Represents a complete surah with all ayahs and metadata."""
    
    number: int
    """Surah number (1-114)."""
    
    name_arabic: str
    """Arabic name of the surah."""
    
    name_english: str
    """English transliterated name."""
    
    name_spanish: str
    """Spanish translation of the name."""
    
    english_name_translation: str
    """English translation/meaning of the name."""
    
    revelation_type: str
    """Type of revelation: 'Meccan' or 'Medinan'."""
    
    number_of_ayahs: int
    """Total number of ayahs in this surah."""
    
    juz: int
    """Starting juz number (from first ayah)."""
    
    reciter_name: str
    """English name of the reciter for this generation."""
    
    reciter_id: str
    """Reciter identifier."""
    
    bitrate: str
    """Audio bitrate used."""
    
    translation_language: str
    """Language code for translation (es/fr/en)."""
    
    ayahs: List[Ayah]
    """List of all ayahs in this surah."""
    
    def __repr__(self) -> str:
        return (
            f"SurahData(number={self.number}, name='{self.name_english}', "
            f"ayahs={len(self.ayahs)}, reciter='{self.reciter_name}')"
        )
