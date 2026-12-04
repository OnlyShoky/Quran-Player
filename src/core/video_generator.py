"""Video generation using FFmpeg."""

import asyncio
import logging
from pathlib import Path
from typing import List

from src.models.ayah import Ayah
from src.models.surah import SurahData
from src.models.video_params import VideoGenerationParams
from src.utils.ffmpeg_wrapper import FFmpegWrapper
from src.config import get_settings

logger = logging.getLogger(__name__)


class VideoGenerator:
    """Generates video clips using FFmpeg."""
    
    def __init__(
        self,
        params: VideoGenerationParams,
        ffmpeg: FFmpegWrapper,
    ):
        """
        Initialize video generator.
        
        Args:
            params: Generation parameters
            ffmpeg: FFmpeg wrapper
        """
        self.params = params
        self.ffmpeg = ffmpeg
        self.settings = get_settings()
    
    async def create_ayah_clip(
        self,
        ayah: Ayah,
        surah: SurahData,
        audio_path: Path,
        ass_path: Path,
        output_path: Path,
    ) -> Path:
        """
        Create a video clip for a single ayah.
        
        Args:
            ayah: Ayah data
            surah: Parent surah
            audio_path: Path to audio file
            ass_path: Path to ASS subtitle file
            output_path: Where to save video clip
            
        Returns:
            Path to generated clip
        """
        if output_path.exists():
            # Force overwrite to fix potential errors from previous runs
            output_path.unlink()
        
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        if self.params.orientation == "horizontal":
            await self._create_horizontal_clip(
                ayah, surah, audio_path, ass_path, output_path
            )
        else:
            await self._create_vertical_clip(
                ayah, surah, audio_path, ass_path, output_path
            )
        
        logger.debug(f"Created clip: {output_path.name}")
        return output_path
    
    async def _create_horizontal_clip(
        self,
        ayah: Ayah,
        surah: SurahData,
       audio_path: Path,
        ass_path: Path,
        output_path: Path,
    ) -> None:
        """Create horizontal (1920x1080) video clip."""
        background = self.settings.video.horizontal.background
        
        # Convert paths to forward slashes and escape colons for FFmpeg filter
        ass_path_str = str(ass_path).replace('\\', '/').replace(':', '\\:')
        
        # FFmpeg command from workflow line 310-320
        command = self.ffmpeg.build_command(
            "-loglevel", "error",
            "-hide_banner",
            "-loop", "1",
            "-t", str(ayah.duration_seconds),
            "-s", "1920x1080",
            "-i", str(Path(background).resolve()),
            "-i", str(audio_path),
            "-vf",
            f"ass='{ass_path_str}'"
            f",drawtext=text='Surah {surah.number}':x=50:y=60:fontsize=48:fontcolor=white:font='{self.settings.fonts.latin}'"
            f",drawtext=text='Juz {surah.juz}':x=w-tw-50:y=150:fontsize=30:fontcolor=lightgrey:font='{self.settings.fonts.latin}'",
            "-c:v", self.settings.ffmpeg.video_codec,
            "-pix_fmt", self.settings.ffmpeg.pixel_format,
            "-c:a", self.settings.ffmpeg.audio_codec,
            "-b:a", self.settings.ffmpeg.audio_bitrate,
            "-shortest",
            str(output_path),
        )
        
        await self.ffmpeg.execute(command)
    
    async def _create_vertical_clip(
        self,
        ayah: Ayah,
        surah: SurahData,
        audio_path: Path,
        ass_path: Path,
        output_path: Path,
    ) -> None:
        """Create vertical (1080x1920) video clip with background image."""
        background = self.settings.video.vertical.background
        
        # Convert path to forward slashes and escape colons for FFmpeg filter
        ass_path_str = str(ass_path).replace('\\', '/').replace(':', '\\:')
        
        # FFmpeg command with forced vertical resolution
        # Use center crop: scale to cover entire frame, then crop center to 1080x1920
        # This ensures no black bars - maintains full screen coverage
        command = self.ffmpeg.build_command(
            "-loglevel", "error",
            "-hide_banner",
            "-loop", "1",
            "-t", str(ayah.duration_seconds),
            "-i", str(Path(background).resolve()),
            "-i", str(audio_path),
            "-vf", f"scale=1920:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,ass='{ass_path_str}'",
            "-c:v", self.settings.ffmpeg.video_codec,
            "-pix_fmt", self.settings.ffmpeg.pixel_format,
            "-c:a", self.settings.ffmpeg.audio_codec,
            "-b:a", self.settings.ffmpeg.audio_bitrate,
            "-shortest",
            str(output_path),
        )
        
        await self.ffmpeg.execute(command)
    


    async def process_reciter_image(
        self,
        image_path: Path,
        output_path: Path,
    ) -> Path:
        """
        Round reciter image and scale to 400x400.
        
        Args:
            image_path: Path to raw reciter image
            output_path: Path to save processed image
            
        Returns:
            Path to processed image
        """
        if output_path.exists():
            output_path.unlink()
            
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # FFmpeg command to round image (from workflow line 653)
        # scale='if(gt(iw,ih),400,-2)':'if(gt(iw,ih),-2,400)' -> scale to fit 400 box
        # pad=400:400:(ow-iw)/2:(oh-ih)/2:color=0x00000000 -> center in 400x400 transparent box
        # geq=... -> apply circular mask
        
        filter_complex = (
            "scale='if(gt(iw,ih),400,-2)':'if(gt(iw,ih),-2,400)',"
            "pad=400:400:(ow-iw)/2:(oh-ih)/2:color=0x00000000,"
            "format=rgba,"
            "geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='255*lte(pow(X-200,2)+pow(Y-200,2),pow(200,2))'"
        )
        
        command = self.ffmpeg.build_command(
            "-y",
            "-loglevel", "error",
            "-i", str(image_path),
            "-vf", filter_complex,
            str(output_path),
        )
        
        await self.ffmpeg.execute(command)
        logger.debug(f"Processed reciter image: {output_path.name}")
        return output_path
    
    def _is_video_background(self, background_path: Path) -> bool:
        """
        Check if background is a video file or static image.
        
        Args:
            background_path: Path to background file
            
        Returns:
            True if video, False if image
        """
        video_extensions = {'.mp4', '.mov', '.avi', '.mkv', '.webm', '.flv'}
        return background_path.suffix.lower() in video_extensions

    async def create_intro_clip(
        self,
        audio_path: Path,
        ass_path: Path,
        output_path: Path,
        reciter_image_path: Path = None,
    ) -> Path:
        """
        Create intro clip with Basmalah and Surah info.
        
        Args:
            audio_path: Path to Basmalah audio
            ass_path: Path to intro ASS file
            output_path: Output path for intro clip
            reciter_image_path: Optional path to rounded reciter image
            
        Returns:
            Path to generated clip
        """
        # Always overwrite intro clip to ensure correct settings
        if output_path.exists():
            output_path.unlink()
            
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        background = self.settings.video.horizontal.background if self.params.orientation == "horizontal" else self.settings.video.vertical.background
        
        # Convert paths to forward slashes and escape colons for FFmpeg filter
        ass_path_str = str(ass_path).replace('\\', '/').replace(':', '\\:')
        
        # Determine duration
        duration = await self.ffmpeg.get_duration(audio_path)
        
        # Determine resolution based on orientation
        resolution = "1920x1080" if self.params.orientation == "horizontal" else "1080x1920"
        
        if reciter_image_path:
            # Overlay reciter image
            # For vertical: position at middle-bottom (horizontally centered, near bottom)
            # For horizontal: position at left-center (original position)
            
            if self.params.orientation == "vertical":
                # Vertical: center crop background + position image at middle-bottom
                filter_complex = (
                    f"[0:v]scale=1920:1920:force_original_aspect_ratio=increase,"
                    f"crop=1080:1920,setsar=1[bg];"
                    f"[bg][1:v] overlay=x=(W-w)/2:y=H-h-200 [tmp];"
                    f"[tmp]ass='{ass_path_str}' [vout]"
                )
            else:
                # Horizontal: keep original left-center position
                filter_complex = f"[0:v][1:v] overlay=x=50:y=(H/2)-(h/2) [tmp];[tmp]ass='{ass_path_str}' [vout]"
            
            command = self.ffmpeg.build_command(
                "-y",
                "-loglevel", "error",
                "-hide_banner",
                "-loop", "1",
                "-t", str(duration),
                "-i", str(Path(background).resolve()),
                "-i", str(reciter_image_path),
                "-i", str(audio_path),
                "-filter_complex", 
                filter_complex,
                "-map", "[vout]",
                "-map", "2:a",
                "-c:v", self.settings.ffmpeg.video_codec,
                "-pix_fmt", self.settings.ffmpeg.pixel_format,
                "-c:a", self.settings.ffmpeg.audio_codec,
                "-b:a", self.settings.ffmpeg.audio_bitrate,
                "-shortest",
                str(output_path),
            )
            
        else:
            # No image, just background + audio + ass
            # For vertical: center crop background
            if self.params.orientation == "vertical":
                vf_filter = f"scale=1920:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,ass='{ass_path_str}'"
            else:
                vf_filter = f"ass='{ass_path_str}'"
                
            command = self.ffmpeg.build_command(
                "-y",
                "-loglevel", "error",
                "-hide_banner",
                "-loop", "1",
                "-t", str(duration),
                "-i", str(Path(background).resolve()),
                "-i", str(audio_path),
                "-vf", vf_filter,
                "-c:v", self.settings.ffmpeg.video_codec,
                "-pix_fmt", self.settings.ffmpeg.pixel_format,
                "-c:a", self.settings.ffmpeg.audio_codec,
                "-b:a", self.settings.ffmpeg.audio_bitrate,
                "-shortest",
                str(output_path),
            )
        
        await self.ffmpeg.execute(command)
        logger.debug(f"Created intro clip: {output_path.name}")
        return output_path
    
    async def concatenate_clips(
        self,
        clip_paths: List[Path],
        output_path: Path,
    ) -> Path:
        """
        Concatenate multiple video clips into one.
        
        Args:
            clip_paths: List of video clip paths
            output_path: Output video path
            
        Returns:
            Path to concatenated video
        """
        logger.info(f"Concatenating {len(clip_paths)} clips...")
        
        # Create list file for FFmpeg concat
        list_file = output_path.parent / "concat_list.txt"
        with open(list_file, "w", encoding="utf-8") as f:
            for clip_path in clip_paths:
                # Use forward slashes for FFmpeg and absolute path
                clip_str = str(clip_path.resolve()).replace("\\", "/")
                f.write(f"file '{clip_str}'\n")
        
        # Concatenate using concat demuxer (workflow line 344)
        command = self.ffmpeg.build_command(
            "-y",
            "-loglevel", "error",
            "-f", "concat",
            "-safe", "0",
            "-i", str(list_file),
            "-c", "copy",
            str(output_path),
        )
        
        await self.ffmpeg.execute(command)
        
        # Clean up list file
        list_file.unlink()
        
        logger.info(f"Created concatenated video: {output_path}")
        return output_path
    
    async def apply_chroma_key(
        self,
        input_video: Path,
        background_video: Path,
        output_path: Path,
    ) -> Path:
        """
        Apply chroma key overlay (vertical orientation only).
        
        Args:
            input_video: Video with cyan background
            background_video: Background video to overlay on
            output_path: Final output path
            
        Returns:
            Path to final video
        """
        logger.info("Applying chroma key overlay...")
        
        # FFmpeg command from workflow line 937-947
        settings = self.settings.video.vertical
        
        command = self.ffmpeg.build_command(
            "-y",
            "-loglevel", "error",
            "-i", str(input_video),
            "-stream_loop", "-1",
            "-i", str(background_video),
            "-filter_complex",
            f"[1:v]scale={settings.width}:{settings.height}:force_original_aspect_ratio=increase,"
            f"crop={settings.width}:{settings.height}[bg];"
            f"[0:v]chromakey={settings.chroma_color}:{settings.chroma_similarity}:{settings.chroma_blend}[fg];"
            f"[bg][fg]overlay=0:0:format=auto[outv]",
            "-map", "[outv]",
            "-map", "0:a",
            "-c:v", self.settings.ffmpeg.video_codec,
            "-preset", self.settings.ffmpeg.preset,
            "-crf", str(self.settings.ffmpeg.crf),
            "-c:a", self.settings.ffmpeg.audio_codec,
            "-b:a", self.settings.ffmpeg.audio_bitrate,
            "-shortest",
            str(output_path),
        )
        
        await self.ffmpeg.execute(command)
        
        logger.info(f"Applied chroma key: {output_path}")
        return output_path
    
    async def generate_thumbnail(
        self,
        video_path: Path,
        output_path: Path,
        timestamp: float = 1.0,
    ) -> Path:
        """
        Generate a thumbnail from video.
        
        Args:
            video_path: Source video
            output_path: Thumbnail output path
            timestamp: Timestamp to capture (seconds)
            
        Returns:
            Path to thumbnail
        """
        command = self.ffmpeg.build_command(
            "-y",
            "-loglevel", "error",
            "-ss", str(timestamp),
            "-i", str(video_path),
            "-frames:v", "1",
            "-q:v", "2",
            str(output_path),
        )
        
        await self.ffmpeg.execute(command)
        
        logger.debug(f"Generated thumbnail: {output_path}")
        return output_path
    
    async def _create_audio_concat_file(self, audio_files: List[Path], output_path: Path) -> Path:
        """
        Concatenate multiple audio files using FFmpeg concat demuxer.
        
        Args:
            audio_files: List of audio file paths in order
            output_path: Path for concatenated audio output
            
        Returns:
            Path to concatenated audio file
        """
        # Create concat list file
        concat_list = output_path.parent / "audio_concat_list.txt"
        with open(concat_list, "w", encoding="utf-8") as f:
            for audio_file in audio_files:
                # FFmpeg concat format requires absolute paths and proper escaping
                escaped_path = str(audio_file.resolve()).replace("\\", "/")
                f.write(f"file '{escaped_path}'\n")
        
        # Concatenate using concat demuxer
        command = self.ffmpeg.build_command(
            "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat_list),
            "-c", "copy",
            str(output_path),
        )
        
        await self.ffmpeg.execute(command)
        
        # Cleanup concat list
        concat_list.unlink()
        
        logger.debug(f"Concatenated {len(audio_files)} audio files")
        return output_path
    
    async def generate_complete_video(
        self,
        total_duration: float,
        master_ass: Path,
        audio_path: Path,
        output_path: Path,
        reciter_image: Path = None,
        intro_duration: float = 0.0,
    ) -> Path:
        """
        Generate complete video in single FFmpeg operation (single-pass rendering).
        
        Supports both image and video backgrounds with automatic looping/trimming.
        
        Args:
            total_duration: Total video duration in seconds
            master_ass: Path to master ASS file with absolute timestamps
            audio_path: Path to concatenated audio file
            output_path: Output video path
            reciter_image: Optional reciter image for intro overlay
            intro_duration: Duration of intro for overlay timing
            
        Returns:
            Path to generated video
        """
        if output_path.exists():
            output_path.unlink()
        
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Get background based on orientation and background type
        orientation_settings = (
            self.settings.video.vertical 
            if self.params.orientation == "vertical" 
            else self.settings.video.horizontal
        )
        
        # Select background based on configured type
        if self.params.background_type == "video":
            background = orientation_settings.background_video
            bg_type_label = "Video"
        else:
            background = orientation_settings.background_image
            bg_type_label = "Image"
        
        background_path = Path(background).resolve()
        
        # Check if file exists
        if not background_path.exists():
            logger.warning(f"{bg_type_label} background not found: {background_path}")
            logger.warning(f"Falling back to image background")
            background = orientation_settings.background_image
            background_path = Path(background).resolve()
            bg_type_label = "Image (fallback)"
        
        is_video_bg = self._is_video_background(background_path)
        
        logger.info(f"Using {bg_type_label} background: {background_path.name}")
        logger.info(f"Background type detected: {'VIDEO' if is_video_bg else 'IMAGE'}")
        
        # Escape ASS path for FFmpeg filter
        ass_path_str = str(master_ass).replace('\\', '/').replace(':', '\\:')
        
        # Build FFmpeg inputs and filters
        inputs = []
        filter_complex_parts = []
        
        # Input 0: Background (video or image)
        if is_video_bg:
            # Video background
            bg_duration = await self.ffmpeg.get_duration(background_path)
            
            # Apply start time offset if specified
            if self.params.background_start_time is not None and self.params.background_start_time > 0 :
                logger.info(f"Starting background video at {self.params.background_start_time:.2f}s")
                # Seek to start time, then loop if needed
                if bg_duration < total_duration:
                    # Loop video to cover duration
                    inputs.extend(["-stream_loop", "-1"])
                inputs.extend(["-ss", str(self.params.background_start_time), "-i", str(background_path), "-t", str(total_duration)])
            else:
                # Normal processing without start time offset
                if bg_duration < total_duration:
                    # Loop video to cover duration
                    inputs.extend(["-stream_loop", "-1"])
                inputs.extend(["-i", str(background_path), "-t", str(total_duration)])
        else:
            # Image background
            inputs.extend(["-loop", "1", "-t", str(total_duration), "-i", str(background_path)])
        
        # Input 1: Audio
        inputs.extend(["-i", str(audio_path)])
        
        # Input 2: Reciter Image (Optional)
        has_reciter_image = False
        if reciter_image and reciter_image.exists():
            inputs.extend(["-i", str(reciter_image)])
            has_reciter_image = True
        
        # Build filter complex
        
        # 1. Prepare background [bg]
        if self.params.orientation == "vertical":
            # Vertical: scale/crop background to 1080x1920
            filter_complex_parts.append(
                "[0:v]scale=1920:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1[bg_base]"
            )
        else:
            # Horizontal: use background as-is
            filter_complex_parts.append("[0:v]null[bg_base]")
            
        current_video_stream = "[bg_base]"
        
        # 2. Overlay Reciter Image (if present)
        if has_reciter_image and intro_duration > 0:
            logger.info(f"Applying reciter image overlay (duration: {intro_duration:.2f}s)")
            # Determine coordinates based on orientation
            if self.params.orientation == "vertical":
                # Vertical: Middle-bottom (y=H-h-200)
                overlay_coords = "x=(W-w)/2:y=H-h-200"
            else:
                # Horizontal: Left-center (x=50, y=(H-h)/2)
                overlay_coords = "x=50:y=(H-h)/2"
            
            logger.info(f"Overlay coordinates: {overlay_coords}")
            
            # Apply overlay only during intro
            filter_complex_parts.append(
                f"{current_video_stream}[2:v]overlay={overlay_coords}:enable='between(t,0,{intro_duration})'[bg_with_reciter]"
            )
            current_video_stream = "[bg_with_reciter]"
        else:
            if has_reciter_image:
                logger.warning("Reciter image present but intro_duration is 0, skipping overlay")
            elif intro_duration > 0:
                logger.warning("Intro duration > 0 but no reciter image found, skipping overlay")
        
        # 3. Apply ASS subtitles
        filter_complex_parts.append(f"{current_video_stream}ass='{ass_path_str}'[vout]")
        
        filter_complex = ";".join(filter_complex_parts)
        
        # Build complete command
        command = self.ffmpeg.build_command(
            "-y",
            "-loglevel", "error",
            "-hide_banner",
            *inputs,
            "-filter_complex", filter_complex,
            "-map", "[vout]",
            "-map", "1:a",
            "-c:v", self.settings.ffmpeg.video_codec,
            "-pix_fmt", self.settings.ffmpeg.pixel_format,
            "-c:a", self.settings.ffmpeg.audio_codec,
            "-b:a", self.settings.ffmpeg.audio_bitrate,
            "-shortest",
            str(output_path),
        )
        
        await self.ffmpeg.execute(command)
        logger.info(f"Generated complete video: {output_path.name} ({total_duration:.2f}s)")
        return output_path
