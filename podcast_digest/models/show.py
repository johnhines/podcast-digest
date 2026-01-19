"""Show (podcast) data model."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class Show(BaseModel):
    """Represents a podcast show with metadata."""

    # Core identifiers
    id: str = Field(description="Spotify show ID")
    uri: str = Field(default="", description="Spotify URI (spotify:show:...)")
    href: str = Field(default="", description="API endpoint for this show")

    # Content metadata
    name: str = Field(description="Show/podcast name")
    description: str = Field(default="", description="Show description")
    html_description: str = Field(default="", description="HTML-formatted description")
    publisher: str = Field(default="", description="Publisher/creator name")
    media_type: str = Field(default="audio", description="Media type (audio/video)")
    explicit: bool = Field(default=False, description="Whether show has explicit content")

    # Locale info
    languages: list[str] = Field(default_factory=list, description="Available languages")

    # URLs and images
    external_url: Optional[str] = Field(default=None, description="Spotify web URL")
    images: list[dict[str, Any]] = Field(default_factory=list, description="Cover art images")

    # Episode info
    total_episodes: int = Field(default=0, description="Total number of episodes")

    # Library state (when fetched from saved shows)
    added_at: Optional[datetime] = Field(default=None, description="When added to library")

    # Availability
    is_externally_hosted: bool = Field(default=False, description="Hosted outside Spotify")
    available_markets: list[str] = Field(default_factory=list, description="Available markets")

    @property
    def cover_image_url(self) -> Optional[str]:
        """Get the best available cover image URL (medium size preferred)."""
        if not self.images:
            return None
        # Images are typically ordered by size (largest first)
        # Prefer medium-sized image for display
        if len(self.images) > 1:
            return self.images[1].get("url")
        return self.images[0].get("url")

    @property
    def thumbnail_url(self) -> Optional[str]:
        """Get smallest available image URL for thumbnails."""
        if not self.images:
            return None
        return self.images[-1].get("url")

    @classmethod
    def from_spotify_data(cls, data: dict[str, Any], added_at: Optional[str] = None) -> "Show":
        """Create Show from Spotify API response data.

        Args:
            data: Show data from Spotify API.
            added_at: ISO timestamp when show was added to library.

        Returns:
            Show instance populated with Spotify data.
        """
        external_urls = data.get("external_urls", {})

        # Parse added_at timestamp if provided
        parsed_added_at = None
        if added_at:
            try:
                parsed_added_at = datetime.fromisoformat(added_at.replace("Z", "+00:00"))
            except (ValueError, AttributeError):
                pass

        return cls(
            id=data.get("id", ""),
            uri=data.get("uri", ""),
            href=data.get("href", ""),
            name=data.get("name", "Unknown Show"),
            description=data.get("description", ""),
            html_description=data.get("html_description", ""),
            publisher=data.get("publisher", ""),
            media_type=data.get("media_type", "audio"),
            explicit=data.get("explicit", False),
            languages=data.get("languages", []),
            external_url=external_urls.get("spotify"),
            images=data.get("images", []),
            total_episodes=data.get("total_episodes", 0),
            added_at=parsed_added_at,
            is_externally_hosted=data.get("is_externally_hosted", False),
            available_markets=data.get("available_markets", []),
        )
