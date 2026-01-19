"""Command-line interface for Podcast Digest."""

from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from podcast_digest.config import get_settings
from podcast_digest.services.spotify import SpotifyClient
from podcast_digest.services.summarization import SummarizationService
from podcast_digest.services.transcription import TranscriptionService

app = typer.Typer(
    name="podcast-digest",
    help="Personal podcast processing agent - fetch, transcribe, and summarize podcasts.",
)
console = Console()


def episodes(
    limit: int = typer.Option(20, "--limit", "-l", help="Number of episodes to fetch"),
    offset: int = typer.Option(0, "--offset", "-o", help="Offset for pagination"),
) -> None:
    """List saved podcast episodes from Spotify."""
    settings = get_settings()
    client = SpotifyClient(settings)

    with console.status("Fetching saved episodes..."):
        episode_list = client.get_saved_episodes(limit=limit, offset=offset)

    if not episode_list:
        console.print("[yellow]No saved episodes found.[/yellow]")
        return

    table = Table(title="Saved Episodes")
    table.add_column("Show", style="cyan")
    table.add_column("Episode", style="green")
    table.add_column("Duration", justify="right")
    table.add_column("Released", justify="right")

    for ep in episode_list:
        table.add_row(
            ep.show_name[:30] + "..." if len(ep.show_name) > 30 else ep.show_name,
            ep.name[:40] + "..." if len(ep.name) > 40 else ep.name,
            ep.duration_formatted,
            ep.release_date,
        )

    console.print(table)


def transcribe(
    audio_file: Path = typer.Argument(..., help="Path to audio file to transcribe"),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="Output file path"),
) -> None:
    """Transcribe an audio file using Whisper."""
    if not audio_file.exists():
        console.print(f"[red]Error: Audio file not found: {audio_file}[/red]")
        raise typer.Exit(1)

    settings = get_settings()
    service = TranscriptionService(settings)

    console.print(f"[blue]Transcribing:[/blue] {audio_file}")
    console.print(f"[dim]Using Whisper model: {settings.whisper_model}[/dim]")

    with console.status("Transcribing audio (this may take a while)..."):
        result = service.transcribe(audio_file)

    if output:
        service.save_transcript(result, output)
        console.print(f"[green]Transcript saved to:[/green] {output}")
    else:
        console.print("\n[bold]Transcript:[/bold]\n")
        console.print(result.text)

    console.print(f"\n[dim]Detected language: {result.language}[/dim]")


def summarize(
    transcript_file: Path = typer.Argument(..., help="Path to transcript file"),
    podcast_name: Optional[str] = typer.Option(None, "--podcast", "-p", help="Podcast name"),
    episode_title: Optional[str] = typer.Option(None, "--episode", "-e", help="Episode title"),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="Output file path"),
) -> None:
    """Generate a summary of a podcast transcript using Claude."""
    if not transcript_file.exists():
        console.print(f"[red]Error: Transcript file not found: {transcript_file}[/red]")
        raise typer.Exit(1)

    settings = get_settings()
    service = SummarizationService(settings)

    console.print(f"[blue]Summarizing:[/blue] {transcript_file}")

    with console.status("Generating summary with Claude..."):
        summary = service.summarize_from_file(
            transcript_file,
            podcast_name=podcast_name,
            episode_title=episode_title,
        )

    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(summary, encoding="utf-8")
        console.print(f"[green]Summary saved to:[/green] {output}")
    else:
        console.print("\n[bold]Summary:[/bold]\n")
        console.print(summary)


def config() -> None:
    """Show current configuration."""
    settings = get_settings()

    table = Table(title="Configuration")
    table.add_column("Setting", style="cyan")
    table.add_column("Value", style="green")

    table.add_row("Spotify Client ID", "***" if settings.spotify_client_id else "[red]Not set[/red]")
    table.add_row("Spotify Client Secret", "***" if settings.spotify_client_secret else "[red]Not set[/red]")
    table.add_row("Spotify Redirect URI", settings.spotify_redirect_uri)
    table.add_row("Anthropic API Key", "***" if settings.anthropic_api_key else "[red]Not set[/red]")
    table.add_row("Whisper Model", settings.whisper_model)
    table.add_row("Data Directory", str(settings.data_dir))

    console.print(table)


# Register commands manually without decorators
app.command()(episodes)
app.command()(transcribe)
app.command()(summarize)
app.command()(config)


if __name__ == "__main__":
    app()
