"""FFmpeg wrapper for executing video processing commands."""

import asyncio
import logging
import shutil
from pathlib import Path
from typing import List, Optional, Tuple

logger = logging.getLogger(__name__)


class FFmpegWrapper:
    """Wrapper for FFmpeg command execution."""
    
    def __init__(self, ffmpeg_path: Optional[str] = None):
        """
        Initialize FFmpeg wrapper.
        
        Args:
            ffmpeg_path: Custom path to FFmpeg binary, or None to use system PATH
        """
        self.ffmpeg_path = ffmpeg_path or "ffmpeg"
        
    def check_ffmpeg_available(self) -> bool:
        """
        Check if FFmpeg is available on the system.
        
        Returns:
            True if FFmpeg is found, False otherwise
        """
        return shutil.which(self.ffmpeg_path) is not None
    
    async def execute(
        self,
        command: List[str],
        check: bool = True,
        capture_output: bool = True,
    ) -> Tuple[str, str]:
        """
        Execute an FFmpeg command asynchronously.
        
        Args:
            command: Full command as list of arguments (including ffmpeg)
            check: Raise exception if command fails
            capture_output: Whether to capture stdout/stderr
            
        Returns:
            Tuple of (stdout, stderr) as strings
            
        Raises:
            RuntimeError: If command fails and check=True
        """
        logger.debug(f"Executing FFmpeg command: {' '.join(command)}")
        
        try:
            if capture_output:
                process = await asyncio.create_subprocess_exec(
                    *command,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                stdout_bytes, stderr_bytes = await process.communicate()
                stdout = stdout_bytes.decode("utf-8", errors="replace")
                stderr = stderr_bytes.decode("utf-8", errors="replace")
            else:
                process = await asyncio.create_subprocess_exec(*command)
                await process.wait()
                stdout, stderr = "", ""
            
            if check and process.returncode != 0:
                logger.error(f"FFmpeg command failed with code {process.returncode}")
                logger.error(f"stderr: {stderr}")
                raise RuntimeError(
                    f"FFmpeg command failed with exit code {process.returncode}. "
                    f"Error: {stderr[:500]}"
                )
            
            return stdout, stderr
            
        except FileNotFoundError:
            raise RuntimeError(
                f"FFmpeg not found at '{self.ffmpeg_path}'. "
                "Please install FFmpeg and ensure it's in your PATH."
            )
        except Exception as e:
            logger.error(f"Error executing FFmpeg command: {e}")
            raise
    
    @staticmethod
    def _parse_hms(time_str: str) -> Optional[float]:
        """Parse HH:MM:SS.ms string to total seconds."""
        parts = time_str.strip().split(":")
        if len(parts) == 3:
            hours = int(parts[0])
            minutes = int(parts[1])
            seconds = float(parts[2])
            return round(hours * 3600 + minutes * 60 + seconds, 2)
        return None

    async def get_duration(self, audio_path: Path) -> float:
        """
        Get exact duration of an audio/video file using FFmpeg.

        For audio files (.mp3, etc.), decodes to null to measure true audio length
        so corrupt VBR/Xing MP3 headers cannot skew subtitle timing.
        """
        is_audio = audio_path.suffix.lower() in {".mp3", ".aac", ".m4a", ".ogg", ".wav", ".flac"}
        if is_audio:
            command = [self.ffmpeg_path, "-i", str(audio_path), "-vn", "-f", "null", "-"]
        else:
            command = [self.ffmpeg_path, "-i", str(audio_path)]

        try:
            _, stderr = await self.execute(command, check=False, capture_output=True)

            if is_audio:
                import re
                matches = re.findall(r"time=(\d+:\d+:\d+(?:\.\d+)?)", stderr)
                if matches:
                    parsed = self._parse_hms(matches[-1])
                    if parsed is not None and parsed > 0:
                        return parsed

            # Fallback / video: parse container Duration header
            for line in stderr.split("\n"):
                if "Duration:" in line:
                    duration_str = line.split("Duration:")[1].split(",")[0].strip()
                    parsed = self._parse_hms(duration_str)
                    if parsed is not None:
                        return parsed

            raise ValueError(f"Could not find duration in FFmpeg output for {audio_path}")

        except Exception as e:
            logger.error(f"Failed to get duration for {audio_path}: {e}")
            raise
    
    def build_command(self, *args: str) -> List[str]:
        """
        Build an FFmpeg command with the configured binary path.
        
        Args:
            *args: Command arguments (without 'ffmpeg' prefix)
            
        Returns:
            Complete command as list
        """
        return [self.ffmpeg_path] + list(args)
