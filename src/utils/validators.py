"""Input validation utilities."""

from typing import List
from src.models.reciter import Reciter


def validate_surah_number(surah_number: int) -> None:
    """
    Validate surah number is in valid range.
    
    Args:
        surah_number: Surah number to validate
        
    Raises:
        ValueError: If surah number is not between 1-114
    """
    if not 1 <= surah_number <= 114:
        raise ValueError(
            f"Invalid surah number: {surah_number}. Must be between 1 and 114."
        )


def validate_reciter_compatibility(
    reciter_id: str,
    available_reciters: List[Reciter]
) -> Reciter:
    """
    Validate reciter existence and return reciter object.
    
    Args:
        reciter_id: Reciter identifier to validate
        available_reciters: List of available reciters from API
        
    Returns:
        Matching Reciter object
        
    Raises:
        ValueError: If reciter not found
    """
    reciter = next(
        (r for r in available_reciters if r.identifier == reciter_id),
        None
    )
    
    if not reciter:
        available_ids = [r.identifier for r in available_reciters[:10]]
        raise ValueError(
            f"Reciter '{reciter_id}' not found. "
            f"Available reciters (first 10): {', '.join(available_ids)}"
        )
    
    if reciter.format != "audio":
        raise ValueError(
            f"Reciter '{reciter_id}' is not an audio recitation (format: {reciter.format})"
        )
    
    return reciter


def validate_orientation(orientation: str) -> None:
    """
    Validate video orientation.
    
    Args:
        orientation: Orientation string to validate
        
    Raises:
        ValueError: If orientation is not 'horizontal' or 'vertical'
    """
    valid_orientations = ["horizontal", "vertical"]
    if orientation not in valid_orientations:
        raise ValueError(
            f"Invalid orientation: '{orientation}'. Must be one of: {', '.join(valid_orientations)}"
        )


def validate_language(language: str) -> None:
    """
    Validate translation language code.
    
    Args:
        language: Language code to validate
        
    Raises:
        ValueError: If language is not supported
    """
    valid_languages = ["es", "fr", "en"]
    if language not in valid_languages:
        raise ValueError(
            f"Invalid language: '{language}'. Supported languages: {', '.join(valid_languages)}"
        )
