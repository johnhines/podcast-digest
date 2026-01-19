"""Configuration management for Podcast Digest.

Uses pydantic-settings to load configuration from environment variables
and .env files. PKCE OAuth flow means no client_secret is required.
"""

from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables.

    Configuration is loaded in this priority order:
    1. Environment variables (highest priority)
    2. .env file in current directory
    3. Default values (lowest priority)
    """

    # -------------------------------------------------------------------------
    # Spotify OAuth (PKCE flow - no client secret needed)
    # -------------------------------------------------------------------------
    spotify_client_id: str = Field(
        default="",
        description="Spotify API client ID from developer.spotify.com/dashboard",
    )
    spotify_redirect_uri: str = Field(
        default="http://localhost:8888/callback",
        description="OAuth redirect URI (must match Spotify app settings)",
    )

    # -------------------------------------------------------------------------
    # Anthropic API (Claude)
    # -------------------------------------------------------------------------
    anthropic_api_key: str = Field(
        default="",
        description="Anthropic API key from console.anthropic.com",
    )
    anthropic_model: str = Field(
        default="claude-sonnet-4-20250514",
        description="Claude model to use for summarization",
    )

    # -------------------------------------------------------------------------
    # Whisper Transcription
    # -------------------------------------------------------------------------
    whisper_model: str = Field(
        default="medium.en",
        description="Whisper model: tiny, base, small, medium, large-v3, or .en variants",
    )
    whisper_device: str = Field(
        default="auto",
        description="Device for Whisper: auto, cpu, cuda, or mps (Apple Silicon)",
    )

    # -------------------------------------------------------------------------
    # File Paths
    # -------------------------------------------------------------------------
    data_dir: Path = Field(
        default=Path.home() / ".podcast_digest",
        description="Base directory for all application data",
    )
    audio_dir: Optional[Path] = Field(
        default=None,
        description="Directory containing downloaded podcast audio files",
    )
    transcripts_dir: Optional[Path] = Field(
        default=None,
        description="Directory for cached transcripts (defaults to data_dir/transcripts)",
    )
    output_dir: Optional[Path] = Field(
        default=None,
        description="Directory for generated summaries (defaults to data_dir/output)",
    )
    interests_file: Optional[Path] = Field(
        default=None,
        description="Path to personal interests JSON file (defaults to data_dir/my_interests.json)",
    )

    # -------------------------------------------------------------------------
    # Pydantic Settings Configuration
    # -------------------------------------------------------------------------
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="",  # No prefix - use SPOTIFY_CLIENT_ID, not PODCAST_DIGEST_SPOTIFY_CLIENT_ID
        extra="ignore",  # Ignore unknown env vars
    )

    # -------------------------------------------------------------------------
    # Directory Accessors (with auto-creation)
    # -------------------------------------------------------------------------

    def get_data_dir(self) -> Path:
        """Get the base data directory, creating it if necessary."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        return self.data_dir

    def get_audio_dir(self) -> Path:
        """Get the audio files directory, creating it if necessary."""
        path = self.audio_dir or self.data_dir / "audio"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def get_transcripts_dir(self) -> Path:
        """Get the transcripts directory, creating it if necessary."""
        path = self.transcripts_dir or self.data_dir / "transcripts"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def get_output_dir(self) -> Path:
        """Get the output directory for summaries, creating it if necessary."""
        path = self.output_dir or self.data_dir / "output"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def get_interests_file(self) -> Path:
        """Get the path to the interests file."""
        return self.interests_file or self.data_dir / "my_interests.json"

    def get_cache_dir(self) -> Path:
        """Get the cache directory, creating it if necessary."""
        path = self.data_dir / "cache"
        path.mkdir(parents=True, exist_ok=True)
        return path


# Singleton instance for convenience
_settings: Optional[Settings] = None


def get_settings() -> Settings:
    """Get the application settings singleton.

    Returns:
        Settings instance loaded from environment.
    """
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reload_settings() -> Settings:
    """Force reload settings from environment.

    Useful for testing or when .env file changes.

    Returns:
        Fresh Settings instance.
    """
    global _settings
    _settings = Settings()
    return _settings
