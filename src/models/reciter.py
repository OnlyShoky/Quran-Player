"""Reciter data model."""

from dataclasses import dataclass


@dataclass
class Reciter:
    """Represents a Quran reciter from the API."""
    
    identifier: str
    """Unique reciter ID (e.g., 'ar.husary')."""
    
    language: str
    """Language code of the recitation."""
    
    name: str
    """Native language name of the reciter."""
    
    english_name: str
    """English name of the reciter."""
    
    format: str
    """Audio format (usually 'audio')."""
    
    type: str
    """Type of recitation (e.g., 'versebyverse')."""
    
    bitrate: str
    """Available bitrate (e.g., '128', '64')."""
    
    def __repr__(self) -> str:
        return f"Reciter(identifier='{self.identifier}', name='{self.english_name}', bitrate='{self.bitrate}')"
