"""File system utilities."""

import subprocess
from pathlib import Path
from typing import List

from src.models.video_params import VideoGenerationParams


def create_directories(params: VideoGenerationParams) -> None:
    """
    Create necessary directories for video generation.
    
    Creates:
    - Input directory (base and reciter-specific)
    - Output directory (base and reciter-specific)
    - Temp directory
    
    Args:
        params: Video generation parameters
    """
    # Base directories
    params.input_dir.mkdir(parents=True, exist_ok=True)
    params.output_dir.mkdir(parents=True, exist_ok=True)
    params.temp_dir.mkdir(parents=True, exist_ok=True)
    
    # Reciter-specific directories
    reciter_input_dir = params.get_reciter_input_dir()
    reciter_output_dir = params.get_reciter_output_dir()
    
    reciter_input_dir.mkdir(parents=True, exist_ok=True)
    reciter_output_dir.mkdir(parents=True, exist_ok=True)
    
    # Create subdirectories for backgrounds and resources if they don't exist
    backgrounds_dir = params.input_dir / "backgrounds"
    backgrounds_dir.mkdir(parents=True, exist_ok=True)
    
    resources_dir = params.input_dir / "resources"
    resources_dir.mkdir(parents=True, exist_ok=True)


def cleanup_temp_files(reciter_id: str, input_dir: Path) -> List[str]:
    """
    Clean up temporary files after video generation.
    
    Deletes MP4 clips, MP3 files (except 1.mp3), ASS files, and list.txt
    from the reciter's input directory.
    
    Command from workflow line 788:
    find {input_dir}/{reciter_id} -type f \( -name "*.mp4" -o -name "*.mp3" -o -name "*.ass" -o -name "*.txt" \)
         ! -name "1.mp3" -exec rm -vf {} \;
    
    Args:
        reciter_id: Reciter identifier
        input_dir: Base input directory
        
    Returns:
        List of deleted file paths
    """
    reciter_dir = input_dir / reciter_id
    if not reciter_dir.exists():
        return []
    
    deleted_files = []
    patterns = ["*.mp4", "*.mp3", "*.ass", "*.txt"]
    
    for pattern in patterns:
        for file_path in reciter_dir.glob(pattern):
            # Keep 1.mp3 (Basmalah audio)
            if file_path.name == "1.mp3":
                continue
            
            try:
                file_path.unlink()
                deleted_files.append(str(file_path))
            except Exception as e:
                print(f"Warning: Could not delete {file_path}: {e}")
    
    return deleted_files


def cleanup_output_files(reciter_id: str, output_dir: Path) -> List[str]:
    """
    Clean up output directory after YouTube upload.
    
    Deletes final MP4 and PNG files from output directory.
    
    Command from workflow line 889:
    find {output_dir}/{reciter_id} -type f \( -name "*.mp4" -o -name "*.png" \) -delete
    
    Args:
        reciter_id: Reciter identifier
        output_dir: Base output directory
        
    Returns:
        List of deleted file paths
    """
    reciter_dir = output_dir / reciter_id
    if not reciter_dir.exists():
        return []
    
    deleted_files = []
    patterns = ["*.mp4", "*.png"]
    
    for pattern in patterns:
        for file_path in reciter_dir.glob(pattern):
            try:
                file_path.unlink()
                deleted_files.append(str(file_path))
            except Exception as e:
                print(f"Warning: Could not delete {file_path}: {e}")
    
    return deleted_files

def time_to_seconds(time_str: str) -> int:
    """
    Converts a time string (HH:MM:SS or MM:SS) to total seconds.

    Args:
        time_str: Time string in 'HH:MM:SS' or 'MM:SS' format.

    Returns:
        Total time in seconds.

    Raises:
        ValueError: If the time string format is invalid.
    """
    parts = list(map(int, time_str.split(':')))
    if len(parts) == 3:  # HH:MM:SS
        hours, minutes, seconds = parts
        return hours * 3600 + minutes * 60 + seconds
    elif len(parts) == 2:  # MM:SS
        minutes, seconds = parts
        return minutes * 60 + seconds
    elif len(parts) == 1:  # SS
        return parts[0]
    else:
        raise ValueError("Invalid time format. Expected 'HH:MM:SS', 'MM:SS', or 'SS'.")
