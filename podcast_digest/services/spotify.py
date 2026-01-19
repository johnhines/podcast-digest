"""
Spotify API client for fetching saved podcast episodes and shows.

Uses Authorization Code with PKCE flow (no client secret required).
Implements automatic pagination, rate limit handling with exponential backoff,
and beautiful console output with rich.

Example usage:
    from podcast_digest.services.spotify import SpotifyClient
    from podcast_digest.config import get_settings

    client = SpotifyClient(get_settings())
    shows = client.get_saved_shows()
    episodes = client.get_saved_episodes(limit=50)
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable, Optional, TypeVar

import spotipy
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table
from spotipy.cache_handler import CacheFileHandler
from spotipy.oauth2 import SpotifyPKCE

from podcast_digest.config import Settings
from podcast_digest.models.episode import Episode
from podcast_digest.models.show import Show

# Type variable for generic retry logic
T = TypeVar("T")

# Rich console for beautiful output
console = Console()


class SpotifyAuthError(Exception):
    """Raised when Spotify authentication fails."""

    pass


class SpotifyAPIError(Exception):
    """Raised when Spotify API returns an error."""

    pass


class SpotifyRateLimitError(Exception):
    """Raised when Spotify rate limit is exceeded."""

    def __init__(self, retry_after: int = 1):
        self.retry_after = retry_after
        super().__init__(f"Rate limited. Retry after {retry_after} seconds.")


def retry_api_call(
    func: Callable[..., T],
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
) -> T:
    """
    Retry API calls with exponential backoff.

    Handles rate limiting (HTTP 429) and transient errors gracefully.
    Uses exponential backoff to avoid thundering herd.

    Args:
        func: Function to retry.
        max_retries: Maximum number of retry attempts.
        base_delay: Initial delay between retries in seconds.
        max_delay: Maximum delay cap in seconds.
        exponential_base: Base for exponential backoff calculation.

    Returns:
        Result of the function call.
    """
    last_exception: Optional[Exception] = None

    for attempt in range(max_retries + 1):
        try:
            return func()

        except spotipy.SpotifyException as e:
            last_exception = e

            # Handle rate limiting (HTTP 429)
            if e.http_status == 429:
                retry_after = int(e.headers.get("Retry-After", base_delay))
                console.print(
                    f"[yellow]Rate limited. Waiting {retry_after}s...[/yellow]"
                )
                time.sleep(retry_after)
                continue

            # Handle server errors (5xx) with retry
            if 500 <= e.http_status < 600:
                if attempt < max_retries:
                    delay = min(
                        base_delay * (exponential_base**attempt), max_delay
                    )
                    console.print(
                        f"[yellow]Server error. Retrying in {delay:.1f}s...[/yellow]"
                    )
                    time.sleep(delay)
                    continue

            # Don't retry client errors (4xx except 429)
            raise SpotifyAPIError(f"Spotify API error: {e.msg}") from e

        except Exception as e:
            last_exception = e
            if attempt < max_retries:
                delay = min(base_delay * (exponential_base**attempt), max_delay)
                console.print(
                    f"[yellow]Error: {e}. Retrying in {delay:.1f}s...[/yellow]"
                )
                time.sleep(delay)
                continue
            raise

    # Should not reach here, but just in case
    if last_exception:
        raise last_exception
    raise SpotifyAPIError("Max retries exceeded")


class SpotifyClient:
    """
    Client for interacting with Spotify API to fetch podcast data.

    Uses PKCE authorization flow which is ideal for desktop applications
    as it doesn't require storing a client secret.

    Attributes:
        SCOPES: Required Spotify OAuth scopes for podcast access.
        DEFAULT_CACHE_PATH: Default location for token cache file.
    """

    # Scopes needed for podcast functionality
    # - user-library-read: Access saved shows and episodes
    # - user-read-playback-position: Access resume/progress info
    # - user-read-currently-playing: Access current playback queue (optional)
    SCOPES = [
        "user-library-read",
        "user-read-playback-position",
        "user-read-currently-playing",
        "user-read-playback-state",
    ]

    # Default cache location in user's home directory
    DEFAULT_CACHE_PATH = Path.home() / ".podcast_digest" / ".spotify_cache"

    def __init__(
        self,
        settings: Settings,
        cache_path: Optional[Path] = None,
        show_auth_progress: bool = True,
    ) -> None:
        """
        Initialize Spotify client with PKCE OAuth flow.

        Args:
            settings: Application settings containing Spotify credentials.
            cache_path: Custom path for token cache file. Defaults to ~/.podcast_digest/.spotify_cache
            show_auth_progress: Whether to show authentication progress in console.
        """
        self._settings = settings
        self._show_progress = show_auth_progress

        # Set up cache path for token storage
        self._cache_path = cache_path or self.DEFAULT_CACHE_PATH
        self._cache_path.parent.mkdir(parents=True, exist_ok=True)

        # Lazy-initialized client
        self._client: Optional[spotipy.Spotify] = None

    def _get_cache_handler(self) -> CacheFileHandler:
        """Create a cache handler for storing OAuth tokens."""
        return CacheFileHandler(cache_path=str(self._cache_path))

    def _get_auth_manager(self) -> SpotifyPKCE:
        """
        Create PKCE auth manager for secure desktop authentication.

        PKCE (Proof Key for Code Exchange) is the recommended flow for
        desktop/mobile apps as it doesn't require a client secret.
        """
        return SpotifyPKCE(
            client_id=self._settings.spotify_client_id,
            redirect_uri=self._settings.spotify_redirect_uri,
            scope=" ".join(self.SCOPES),
            cache_handler=self._get_cache_handler(),
            open_browser=True,  # Automatically open browser for auth
        )

    def _get_client(self) -> spotipy.Spotify:
        """
        Get or create authenticated Spotify client.

        Handles the OAuth PKCE flow, opening browser for authorization
        if no valid cached token exists.

        Returns:
            Authenticated Spotify client instance.

        Raises:
            SpotifyAuthError: If authentication fails.
        """
        if self._client is not None:
            return self._client

        if not self._settings.spotify_client_id:
            raise SpotifyAuthError(
                "SPOTIFY_CLIENT_ID not set. Please configure in .env file."
            )

        try:
            auth_manager = self._get_auth_manager()

            # Check if we have a cached token
            token_info = auth_manager.cache_handler.get_cached_token()

            if token_info is None and self._show_progress:
                console.print(
                    Panel(
                        "[bold blue]Spotify Authentication Required[/bold blue]\n\n"
                        "A browser window will open for you to authorize this app.\n"
                        "After authorizing, you'll be redirected back automatically.",
                        title="Authentication",
                        border_style="blue",
                    )
                )

            # Create client (will trigger auth flow if needed)
            self._client = spotipy.Spotify(auth_manager=auth_manager)

            # Verify authentication by making a simple API call
            self._client.current_user()

            if self._show_progress:
                console.print("[green]Successfully authenticated with Spotify![/green]")

            return self._client

        except spotipy.SpotifyException as e:
            raise SpotifyAuthError(f"Authentication failed: {e.msg}") from e
        except Exception as e:
            raise SpotifyAuthError(f"Authentication error: {e}") from e

    def is_authenticated(self) -> bool:
        """
        Check if client has valid authentication.

        Returns:
            True if authenticated with valid token, False otherwise.
        """
        try:
            auth_manager = self._get_auth_manager()
            token_info = auth_manager.cache_handler.get_cached_token()
            if token_info is None:
                return False
            # Check if token is expired
            if auth_manager.is_token_expired(token_info):
                # Try to refresh
                token_info = auth_manager.refresh_access_token(
                    token_info["refresh_token"]
                )
            return token_info is not None
        except Exception:
            return False

    def clear_auth_cache(self) -> None:
        """Clear the cached authentication token, forcing re-authentication."""
        if self._cache_path.exists():
            self._cache_path.unlink()
            console.print("[yellow]Authentication cache cleared.[/yellow]")
        self._client = None

    # -------------------------------------------------------------------------
    # Saved Shows (Podcasts)
    # -------------------------------------------------------------------------

    def get_saved_shows(
        self,
        limit: Optional[int] = None,
        show_progress: bool = True,
    ) -> list[Show]:
        """
        Fetch all saved podcast shows from user's library.

        Automatically handles pagination to retrieve all shows.

        Args:
            limit: Maximum number of shows to return. None for all.
            show_progress: Whether to show progress indicator.

        Returns:
            List of Show objects with full metadata.
        """
        def _fetch() -> list[Show]:
            client = self._get_client()
            shows: list[Show] = []
            offset = 0
            page_size = 50  # Spotify's max per request

            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=console,
                disable=not show_progress,
            ) as progress:
                task = progress.add_task("Fetching saved shows...", total=None)

                while True:
                    # Respect limit if specified
                    fetch_limit = page_size
                    if limit is not None:
                        remaining = limit - len(shows)
                        if remaining <= 0:
                            break
                        fetch_limit = min(page_size, remaining)

                    results = client.current_user_saved_shows(
                        limit=fetch_limit, offset=offset
                    )
                    items = results.get("items", [])

                    if not items:
                        break

                    for item in items:
                        show_data = item.get("show", {})
                        added_at = item.get("added_at")
                        shows.append(Show.from_spotify_data(show_data, added_at=added_at))

                    progress.update(task, description=f"Fetched {len(shows)} shows...")

                    # Check if there are more pages
                    if results.get("next") is None:
                        break

                    offset += len(items)

                    # Stop if we've reached the requested limit
                    if limit is not None and len(shows) >= limit:
                        break

            if show_progress:
                console.print(f"[green]Found {len(shows)} saved shows.[/green]")

            return shows

        return retry_api_call(_fetch, max_retries=3)

    # -------------------------------------------------------------------------
    # Saved Episodes
    # -------------------------------------------------------------------------

    def get_saved_episodes(
        self,
        limit: int = 50,
        show_progress: bool = True,
    ) -> list[Episode]:
        """
        Fetch saved episodes from user's library.

        Args:
            limit: Maximum number of episodes to return (will paginate if > 50).
            show_progress: Whether to show progress indicator.

        Returns:
            List of Episode objects with full metadata including resume_point.
        """
        def _fetch() -> list[Episode]:
            client = self._get_client()
            episodes: list[Episode] = []
            offset = 0
            page_size = 50  # Spotify's max per request

            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=console,
                disable=not show_progress,
            ) as progress:
                task = progress.add_task("Fetching saved episodes...", total=None)

                while len(episodes) < limit:
                    fetch_limit = min(page_size, limit - len(episodes))

                    results = client.current_user_saved_episodes(
                        limit=fetch_limit, offset=offset
                    )
                    items = results.get("items", [])

                    if not items:
                        break

                    for item in items:
                        episode_data = item.get("episode", {})
                        added_at = item.get("added_at")
                        episodes.append(
                            Episode.from_spotify_data(episode_data, added_at=added_at)
                        )

                    progress.update(
                        task, description=f"Fetched {len(episodes)} episodes..."
                    )

                    # Check if there are more pages
                    if results.get("next") is None:
                        break

                    offset += len(items)

            if show_progress:
                console.print(f"[green]Found {len(episodes)} saved episodes.[/green]")

            return episodes

        return retry_api_call(_fetch, max_retries=3)

    # -------------------------------------------------------------------------
    # Show Episodes
    # -------------------------------------------------------------------------

    def get_show_episodes(
        self,
        show_id: str,
        limit: int = 20,
        show_progress: bool = True,
    ) -> list[Episode]:
        """
        Fetch recent episodes of a specific podcast show.

        Args:
            show_id: Spotify show ID.
            limit: Maximum number of episodes to return.
            show_progress: Whether to show progress indicator.

        Returns:
            List of Episode objects (newest first).
        """
        def _fetch() -> list[Episode]:
            client = self._get_client()
            episodes: list[Episode] = []
            offset = 0
            page_size = 50

            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                console=console,
                disable=not show_progress,
            ) as progress:
                task = progress.add_task(f"Fetching episodes for show...", total=None)

                while len(episodes) < limit:
                    fetch_limit = min(page_size, limit - len(episodes))

                    results = client.show_episodes(
                        show_id, limit=fetch_limit, offset=offset
                    )
                    items = results.get("items", [])

                    if not items:
                        break

                    for item in items:
                        episodes.append(Episode.from_spotify_data(item))

                    progress.update(
                        task, description=f"Fetched {len(episodes)} episodes..."
                    )

                    if results.get("next") is None:
                        break

                    offset += len(items)

            if show_progress:
                console.print(f"[green]Found {len(episodes)} episodes.[/green]")

            return episodes

        return retry_api_call(_fetch, max_retries=3)

    # -------------------------------------------------------------------------
    # Episode Details
    # -------------------------------------------------------------------------

    def get_episode_metadata(self, episode_id: str) -> Optional[Episode]:
        """
        Fetch full details for a specific episode including resume_point.

        Args:
            episode_id: Spotify episode ID.

        Returns:
            Episode object with full metadata, or None if not found.
        """
        def _fetch() -> Optional[Episode]:
            client = self._get_client()

            try:
                episode_data = client.episode(episode_id)
                return Episode.from_spotify_data(episode_data)
            except spotipy.SpotifyException as e:
                if e.http_status == 404:
                    console.print(f"[yellow]Episode not found: {episode_id}[/yellow]")
                    return None
                raise

        return retry_api_call(_fetch, max_retries=3)

    def get_episodes_batch(self, episode_ids: list[str]) -> list[Episode]:
        """
        Fetch multiple episodes in a single API call (max 50).

        Args:
            episode_ids: List of Spotify episode IDs (max 50).

        Returns:
            List of Episode objects for found episodes.
        """
        if not episode_ids:
            return []

        if len(episode_ids) > 50:
            console.print(
                "[yellow]Warning: Only first 50 episodes will be fetched.[/yellow]"
            )
            episode_ids = episode_ids[:50]

        def _fetch() -> list[Episode]:
            client = self._get_client()
            results = client.episodes(episode_ids)
            episodes = results.get("episodes", [])

            return [
                Episode.from_spotify_data(ep) for ep in episodes if ep is not None
            ]

        return retry_api_call(_fetch, max_retries=3)

    # -------------------------------------------------------------------------
    # Playback Queue (Optional Feature)
    # -------------------------------------------------------------------------

    def get_playback_queue(self) -> dict[str, Any]:
        """
        Get current playback queue (requires active Spotify session).

        Note: This only works when Spotify is actively playing on a device.

        Returns:
            Dict containing 'currently_playing' and 'queue' items.
            Returns empty dict if no active session.
        """
        def _fetch() -> dict[str, Any]:
            client = self._get_client()

            try:
                queue_data = client.queue()

                # Parse currently playing if it's an episode
                currently_playing = None
                if queue_data.get("currently_playing"):
                    cp = queue_data["currently_playing"]
                    if cp.get("type") == "episode":
                        currently_playing = Episode.from_spotify_data(cp)

                # Parse queue items that are episodes
                queue_episodes = []
                for item in queue_data.get("queue", []):
                    if item.get("type") == "episode":
                        queue_episodes.append(Episode.from_spotify_data(item))

                return {
                    "currently_playing": currently_playing,
                    "queue": queue_episodes,
                    "raw": queue_data,  # Include raw data for debugging
                }

            except spotipy.SpotifyException as e:
                if e.http_status == 204:
                    # No active device
                    return {"currently_playing": None, "queue": [], "raw": None}
                raise

        return retry_api_call(_fetch, max_retries=3)

    # -------------------------------------------------------------------------
    # Display Helpers
    # -------------------------------------------------------------------------

    def print_shows_table(self, shows: list[Show]) -> None:
        """Print shows in a beautiful table format."""
        table = Table(title="Saved Podcast Shows", show_header=True, header_style="bold magenta")
        table.add_column("#", style="dim", width=4)
        table.add_column("Name", style="cyan", max_width=40)
        table.add_column("Publisher", style="green", max_width=25)
        table.add_column("Episodes", justify="right")
        table.add_column("ID", style="dim", max_width=22)

        for i, show in enumerate(shows, 1):
            table.add_row(
                str(i),
                show.name[:40],
                show.publisher[:25] if show.publisher else "-",
                str(show.total_episodes),
                show.id,
            )

        console.print(table)

    def print_episodes_table(self, episodes: list[Episode]) -> None:
        """Print episodes in a beautiful table format."""
        table = Table(title="Episodes", show_header=True, header_style="bold magenta")
        table.add_column("#", style="dim", width=4)
        table.add_column("Title", style="cyan", max_width=35)
        table.add_column("Show", style="blue", max_width=20)
        table.add_column("Duration", justify="right")
        table.add_column("Progress", justify="right")
        table.add_column("Date", style="dim")

        for i, ep in enumerate(episodes, 1):
            # Format progress
            if ep.is_finished:
                progress_str = "[green]Done[/green]"
            elif ep.is_started:
                progress_str = f"[yellow]{ep.progress_percent:.0f}%[/yellow]"
            else:
                progress_str = "-"

            table.add_row(
                str(i),
                ep.name[:35],
                ep.show_name[:20] if ep.show_name else "-",
                ep.duration_formatted,
                progress_str,
                ep.release_date,
            )

        console.print(table)


# =============================================================================
# Main function for testing
# =============================================================================


def main() -> None:
    """
    Test the Spotify client by fetching and displaying saved shows and episodes.

    Run with: python -m podcast_digest.services.spotify
    """
    from podcast_digest.config import get_settings

    console.print(
        Panel(
            "[bold]Podcast Digest - Spotify Client Test[/bold]",
            border_style="blue",
        )
    )

    try:
        # Load settings from .env
        settings = get_settings()

        if not settings.spotify_client_id:
            console.print(
                "[red]Error: SPOTIFY_CLIENT_ID not configured.[/red]\n"
                "Please copy .env.example to .env and add your Spotify credentials."
            )
            return

        # Create client
        client = SpotifyClient(settings)

        # Test: Get saved shows
        console.print("\n[bold]Fetching your saved podcast shows...[/bold]")
        shows = client.get_saved_shows(limit=5)

        if shows:
            client.print_shows_table(shows)

            # Get episodes from first show
            first_show = shows[0]
            console.print(f"\n[bold]Latest episodes from '{first_show.name}':[/bold]")
            episodes = client.get_show_episodes(first_show.id, limit=5)
            if episodes:
                client.print_episodes_table(episodes)
        else:
            console.print("[yellow]No saved shows found.[/yellow]")

        # Test: Get saved episodes
        console.print("\n[bold]Fetching your saved episodes...[/bold]")
        saved_episodes = client.get_saved_episodes(limit=5)

        if saved_episodes:
            client.print_episodes_table(saved_episodes)

            # Show detailed info for first episode
            first_ep = saved_episodes[0]
            console.print(f"\n[bold]Detailed info for '{first_ep.name}':[/bold]")

            details = client.get_episode_metadata(first_ep.id)
            if details:
                console.print(f"  ID: {details.id}")
                console.print(f"  Show: {details.show_name}")
                console.print(f"  Duration: {details.duration_formatted}")
                console.print(f"  Release: {details.release_date}")
                if details.resume_point:
                    console.print(
                        f"  Progress: {details.resume_point.resume_position_formatted} "
                        f"({details.progress_percent:.1f}%)"
                    )
                if details.external_url:
                    console.print(f"  URL: {details.external_url}")
        else:
            console.print("[yellow]No saved episodes found.[/yellow]")

        # Test: Playback queue (optional, may fail if no active session)
        console.print("\n[bold]Checking playback queue...[/bold]")
        try:
            queue = client.get_playback_queue()
            if queue.get("currently_playing"):
                ep = queue["currently_playing"]
                console.print(f"  Currently playing: {ep.name}")
            else:
                console.print("  [dim]No active playback session[/dim]")
        except Exception as e:
            console.print(f"  [dim]Queue not available: {e}[/dim]")

        console.print("\n[green]All tests completed successfully![/green]")

    except SpotifyAuthError as e:
        console.print(f"[red]Authentication error: {e}[/red]")
    except SpotifyAPIError as e:
        console.print(f"[red]API error: {e}[/red]")
    except Exception as e:
        console.print(f"[red]Unexpected error: {e}[/red]")
        raise


if __name__ == "__main__":
    main()
