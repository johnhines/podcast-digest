"""Episode data model for podcast episodes."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class ResumePoint(BaseModel):
    """Playback resume point for an episode."""

    fully_played: bool = Field(default=False, description="Whether episode is fully played")
    resume_position_ms: int = Field(default=0, description="Resume position in milliseconds")

    @property
    def resume_position_formatted(self) -> str:
        """Get formatted resume position (HH:MM:SS)."""
        total_seconds = self.resume_position_ms // 1000
        hours, remainder = divmod(total_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        if hours > 0:
            return f"{hours}:{minutes:02d}:{seconds:02d}"
        return f"{minutes}:{seconds:02d}"


class Episode(BaseModel):
    """Represents a podcast episode with full metadata."""

    # Core identifiers
    id: str = Field(description="Spotify episode ID")
    uri: str = Field(default="", description="Spotify URI (spotify:episode:...)")
    href: str = Field(default="", description="API endpoint for this episode")

    # Content metadata
    name: str = Field(description="Episode title")
    description: str = Field(default="", description="Episode description (may contain HTML)")
    html_description: str = Field(default="", description="HTML-formatted description")
    duration_ms: int = Field(description="Episode duration in milliseconds")
    release_date: str = Field(description="Release date string (YYYY-MM-DD)")
    release_date_precision: str = Field(default="day", description="Precision: year, month, or day")
    explicit: bool = Field(default=False, description="Whether episode has explicit content")
    language: str = Field(default="", description="ISO 639-1 language code")
    languages: list[str] = Field(default_factory=list, description="List of languages")

    # Show (podcast) info
    show_name: str = Field(default="", description="Name of the podcast show")
    show_id: str = Field(default="", description="Spotify show ID")
    show_publisher: str = Field(default="", description="Show publisher name")

    # URLs and media
    external_url: Optional[str] = Field(default=None, description="Spotify web URL")
    audio_preview_url: Optional[str] = Field(default=None, description="30-second preview URL")
    images: list[dict[str, Any]] = Field(default_factory=list, description="Cover art images")

    # Playback state
    resume_point: Optional[ResumePoint] = Field(default=None, description="Playback progress")
    is_playable: bool = Field(default=True, description="Whether episode is playable")
    is_externally_hosted: bool = Field(default=False, description="Hosted outside Spotify")

    # Library state (when fetched from saved episodes)
    added_at: Optional[datetime] = Field(default=None, description="When added to library")

    @property
    def duration_minutes(self) -> float:
        """Get episode duration in minutes."""
        return self.duration_ms / 60000

    @property
    def duration_formatted(self) -> str:
        """Get formatted duration string (HH:MM:SS or MM:SS)."""
        total_seconds = self.duration_ms // 1000
        hours, remainder = divmod(total_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        if hours > 0:
            return f"{hours}:{minutes:02d}:{seconds:02d}"
        return f"{minutes}:{seconds:02d}"

    @property
    def progress_percent(self) -> float:
        """Get playback progress as percentage (0-100)."""
        if not self.resume_point or self.duration_ms == 0:
            return 0.0
        return (self.resume_point.resume_position_ms / self.duration_ms) * 100

    @property
    def is_started(self) -> bool:
        """Check if episode has been started."""
        return self.resume_point is not None and self.resume_point.resume_position_ms > 0

    @property
    def is_finished(self) -> bool:
        """Check if episode is fully played."""
        return self.resume_point is not None and self.resume_point.fully_played

    @property
    def remaining_ms(self) -> int:
        """Get remaining playback time in milliseconds."""
        if not self.resume_point:
            return self.duration_ms
        return max(0, self.duration_ms - self.resume_point.resume_position_ms)

    @property
    def remaining_formatted(self) -> str:
        """Get formatted remaining time."""
        total_seconds = self.remaining_ms // 1000
        hours, remainder = divmod(total_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        if hours > 0:
            return f"{hours}:{minutes:02d}:{seconds:02d}"
        return f"{minutes}:{seconds:02d}"

    @property
    def cover_image_url(self) -> Optional[str]:
        """Get the best available cover image URL."""
        if not self.images:
            return None
        # Prefer medium-sized image (usually index 1), fallback to first
        if len(self.images) > 1:
            return self.images[1].get("url")
        return self.images[0].get("url")

    @classmethod
    def from_spotify_data(cls, data: dict[str, Any], added_at: Optional[str] = None) -> "Episode":
        """Create Episode from Spotify API response data.

        Args:
            data: Episode data from Spotify API.
            added_at: ISO timestamp when episode was added to library.

        Returns:
            Episode instance populated with Spotify data.
        """
        show_data = data.get("show", {})
        external_urls = data.get("external_urls", {})
        resume_data = data.get("resume_point")

        # Parse added_at timestamp if provided
        parsed_added_at = None
        if added_at:
            try:
                parsed_added_at = datetime.fromisoformat(added_at.replace("Z", "+00:00"))
            except (ValueError, AttributeError):
                pass

        # Parse resume point if available
        resume_point = None
        if resume_data:
            resume_point = ResumePoint(
                fully_played=resume_data.get("fully_played", False),
                resume_position_ms=resume_data.get("resume_position_ms", 0),
            )

        return cls(
            id=data.get("id", ""),
            uri=data.get("uri", ""),
            href=data.get("href", ""),
            name=data.get("name", "Unknown Episode"),
            description=data.get("description", ""),
            html_description=data.get("html_description", ""),
            duration_ms=data.get("duration_ms", 0),
            release_date=data.get("release_date", ""),
            release_date_precision=data.get("release_date_precision", "day"),
            explicit=data.get("explicit", False),
            language=data.get("language", ""),
            languages=data.get("languages", []),
            show_name=show_data.get("name", ""),
            show_id=show_data.get("id", ""),
            show_publisher=show_data.get("publisher", ""),
            external_url=external_urls.get("spotify"),
            audio_preview_url=data.get("audio_preview_url"),
            images=data.get("images", []),
            resume_point=resume_point,
            is_playable=data.get("is_playable", True),
            is_externally_hosted=data.get("is_externally_hosted", False),
            added_at=parsed_added_at,
        )
