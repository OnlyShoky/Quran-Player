"""Command-line interface for Quran Video Generator."""

import logging
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table
from rich.logging import RichHandler

from src.config import get_settings
from src.models import VideoGenerationParams
from src.utils import (
    validate_surah_number,
    validate_orientation,
    validate_language,
)

# Initialize Typer app
app = typer.Typer(
    name="quran-video-generator",
    help="Generate Quran recitation videos with multilingual subtitles",
)

console = Console()


def setup_logging(level: str = "INFO", log_file: Optional[Path] = None) -> Path:
    """Configure logging with Rich console handler and persistent FileHandler."""
    log_dir = Path("logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    target_file = log_file or (log_dir / "generator.log")

    root_logger = logging.getLogger()
    root_logger.handlers.clear()

    # Console handler (Rich)
    console_handler = RichHandler(rich_tracebacks=True, console=console)
    console_handler.setLevel(getattr(logging, level.upper(), logging.INFO))
    console_formatter = logging.Formatter("%(message)s", datefmt="[%X]")
    console_handler.setFormatter(console_formatter)

    # File handler (Always captures full tracebacks and line numbers at DEBUG level)
    file_handler = logging.FileHandler(target_file, mode="a", encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s (%(filename)s:%(lineno)d): %(message)s"
    )
    file_handler.setFormatter(file_formatter)

    root_logger.setLevel(logging.DEBUG)
    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)

    return target_file


@app.command()
def generate_video(
    surah: int = typer.Option(..., "--surah", help="Surah number (1-114)"),
    reciter: str = typer.Option(..., "--reciter", help="Reciter ID (e.g., ar.husary)"),
    reciter_name: str = typer.Option("", "--reciter-name", help="Full reciter name for metadata"),
    language: str = typer.Option("es", "--language", help="Translation language (es/fr/en)"),
    orientation: str = typer.Option("horizontal", "--orientation", help="Video orientation (horizontal/vertical)"),
    background_type: Optional[str] = typer.Option(None, "--background-type", help="Background type: image or video (defaults to config.yaml)"),
    background_start_time: Optional[float] = typer.Option(None, "--background-start-time", help="Seconds to skip at the start of a video background"),
    bitrate: str = typer.Option("128", "--bitrate", help="Audio bitrate (64/128)"),
    no_basmalah: bool = typer.Option(False, "--no-basmalah", is_flag=True, help="Skip Basmalah intro"),
    duration_no_basmalah: float = typer.Option(2.0, "--duration-no-basmalah", help="Duration of silent intro if no Basmalah audio"),
    playlist_id: str = typer.Option("", "--playlist-id", help="YouTube playlist ID"),
    publish_now: bool = typer.Option(False, "--publish-now", is_flag=True, help="Publish immediately"),
    schedule: str = typer.Option(None, "--schedule", help="Schedule time (HH:MM or YYYY-MM-DD HH:MM)"),
    upload: bool = typer.Option(False, "--upload", is_flag=True, help="Upload to YouTube after generation"),
    dry_run: bool = typer.Option(False, "--dry-run", is_flag=True, help="Validate parameters without generating"),
    log_level: str = typer.Option("INFO", "--log-level", help="Logging level (DEBUG/INFO/WARNING/ERROR)"),
):
    """
    Generate a Quran recitation video with subtitles.
    
    Example:
    
        python -m src.cli.main generate-video --surah 1 --reciter ar.husary \\
            --reciter-name "Mahmoud Khalil Al Hussary" --language es
    """
    active_log_file = setup_logging(log_level)
    logger = logging.getLogger(__name__)
    logger.info(f"=== Starting generation run: Surah {surah}, reciter {reciter}, orientation {orientation} ===")
    
    try:
        # Handle basmalah flag
        include_basmalah = not no_basmalah
        
        # Validate inputs
        validate_surah_number(surah)
        validate_orientation(orientation)
        validate_language(language)
        if background_type is not None and background_type not in {"image", "video"}:
            raise ValueError("Background type must be 'image' or 'video'")
        if background_start_time is not None and background_start_time < 0:
            raise ValueError("Background start time cannot be negative")
        
        # Load settings
        settings = get_settings()
        
        # Create parameters
        params = VideoGenerationParams(
            surah_number=surah,
            reciter_id=reciter,
            reciter_full_name=reciter_name or reciter,
            bitrate=bitrate,
            include_basmalah=include_basmalah,
            duration_no_basmalah=duration_no_basmalah,
            playlist_id=playlist_id,
            language=language,
            orientation=orientation,
            output_dir=settings.get_output_dir(),
            input_dir=settings.get_input_dir(),
            temp_dir=settings.get_temp_dir(),
            upload_youtube=upload,
            publish_now=publish_now,
            scheduled_time=schedule,
            dry_run=dry_run,
            background_type=background_type or settings.video.background_type,
            background_start_time=background_start_time,
        )
        
        if dry_run:
            console.print("[green]✓[/green] Parameters validated successfully!")
            console.print(f"\n[bold]Generation Parameters:[/bold]")
            console.print(f"  Surah: {surah}")
            console.print(f"  Reciter: {reciter} ({reciter_name or 'default name'})")
            console.print(f"  Language: {language}")
            console.print(f"  Orientation: {orientation}")
            console.print(f"  Bitrate: {bitrate}")
            console.print(f"  Background: {background_type or settings.video.background_type}")
            console.print(f"  Include Basmalah: {include_basmalah}")
            console.print(f"  Output: {params.get_reciter_output_dir()}")
            return
        
        # Execute video generation workflow
        console.print("\n[bold cyan]Starting video generation...[/bold cyan]\n")
        
        import asyncio
        from src.core.workflow import QuranVideoWorkflow
        
        workflow = QuranVideoWorkflow(params)
        video_path = asyncio.run(workflow.execute())
        
        console.print(f"\n[green]✓[/green] Video generated successfully!")
        console.print(f"[bold]Output:[/bold] {video_path}")
        
        # Generate thumbnail
        console.print("\n[cyan]Generating thumbnail...[/cyan]")
        from src.core.video_generator import VideoGenerator
        from src.utils.ffmpeg_wrapper import FFmpegWrapper
        
        ffmpeg = FFmpegWrapper(settings.ffmpeg_path)
        video_gen = VideoGenerator(params, ffmpeg)
        
        thumbnail_path = video_path.with_suffix(".png")
        asyncio.run(video_gen.generate_thumbnail(video_path, thumbnail_path))
        console.print(f"[green]✓[/green] Thumbnail: {thumbnail_path}")
        
        logger.info(f"=== Video and thumbnail generation finished successfully: {video_path} ===")
        console.print(f"[dim]Logs completos guardados en: {active_log_file.resolve()}[/dim]")
        
    except Exception as e:
        logger.error(f"Generation error: {e}", exc_info=True)
        console.print(f"[red]✗[/red] Error: {e}")
        console.print(f"\n[bold yellow]Log de diagnóstico guardado en:[/bold yellow] [underline]{active_log_file.resolve()}[/underline]")
        console.print("[dim]Si el proceso falló, comparte el contenido de ese archivo para analizar el error.[/dim]")
        raise typer.Exit(code=1)


@app.command()
def list_reciters(
    format_type: str = typer.Option("table", "--format", help="Output format (table/json)"),
    log_level: str = typer.Option("WARNING", "--log-level", help="Logging level"),
):
    """
    List all available Quran reciters from the API.
    
    Example:
    
        python -m src.cli.main list-reciters
    """
    setup_logging(log_level)
    
    try:
        import asyncio
        from src.api import QuranAPIClient
        from src.config import get_settings
        
        settings = get_settings()
        
        async def fetch_reciters():
            async with QuranAPIClient(
                base_url=settings.quran_api.base_url,
                audio_cdn=settings.quran_api.audio_cdn,
                timeout=settings.quran_api.timeout,
            ) as client:
                return await client.get_reciters()
        
        reciters = asyncio.run(fetch_reciters())
        
        if format_type == "json":
            import json
            reciter_data = [
                {
                    "identifier": r.identifier,
                    "name": r.english_name,
                    "language": r.language,
                    "format": r.format,
                }
                for r in reciters
            ]
            console.print_json(json.dumps(reciter_data, indent=2))
        else:
            table = Table(title="Available Quran Reciters")
            table.add_column("Identifier", style="cyan")
            table.add_column("Name", style="green")
            table.add_column("Language", style="yellow")
            table.add_column("Format")
            
            for reciter in reciters[:30]:  # Show first 30
                table.add_row(
                    reciter.identifier,
                    reciter.english_name,
                    reciter.language,
                    reciter.format,
                )
            
            console.print(table)
            if len(reciters) > 30:
                console.print(f"\n[dim]Showing 30 of {len(reciters)} reciters. Use --format json to see all.[/dim]")
    
    except Exception as e:
        console.print(f"[red]✗[/red] Error: {e}")
        raise typer.Exit(code=1)


@app.command()
def validate_config(
    config_path: Optional[Path] = typer.Option(None, "--config", help="Path to config file"),
):
    """
    Validate configuration file and show current settings.
    
    Example:
    
        python -m src.cli.main validate-config
    """
    try:
        from src.config import Settings
        
        if config_path:
            settings = Settings.from_yaml(config_path)
        else:
            settings = get_settings()
        
        console.print("[green]✓[/green] Configuration is valid!\n")
        
        console.print("[bold]Quran API:[/bold]")
        console.print(f"  Base URL: {settings.quran_api.base_url}")
        console.print(f"  Audio CDN: {settings.quran_api.audio_cdn}")
        
        console.print("\n[bold]Video Settings:[/bold]")
        console.print(f"  Horizontal: {settings.video.horizontal.width}x{settings.video.horizontal.height}")
        console.print(f"  Vertical: {settings.video.vertical.width}x{settings.video.vertical.height}")
        
        console.print("\n[bold]Paths:[/bold]")
        console.print(f"  Input: {settings.get_input_dir()}")
        console.print(f"  Output: {settings.get_output_dir()}")
        console.print(f"  Temp: {settings.get_temp_dir()}")
       
        console.print("\n[bold]FFmpeg:[/bold]")
        console.print(f"  Codec: {settings.ffmpeg.video_codec}")
        console.print(f"  Preset: {settings.ffmpeg.preset}")
        console.print(f"  CRF: {settings.ffmpeg.crf}")
        
    except Exception as e:
        console.print(f"[red]✗[/red] Configuration error: {e}")
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
