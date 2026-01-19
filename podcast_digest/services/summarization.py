"""Summarization service using Claude API."""

from pathlib import Path
from typing import Optional

import anthropic

from podcast_digest.config import Settings


class SummarizationService:
    """Service for generating podcast summaries using Claude."""

    DEFAULT_MODEL = "claude-sonnet-4-20250514"

    def __init__(self, settings: Settings) -> None:
        """Initialize summarization service.

        Args:
            settings: Application settings containing Anthropic API key.
        """
        self._settings = settings
        self._client: Optional[anthropic.Anthropic] = None

    def _get_client(self) -> anthropic.Anthropic:
        """Get or create Anthropic client."""
        if self._client is None:
            self._client = anthropic.Anthropic(api_key=self._settings.anthropic_api_key)
        return self._client

    def summarize(
        self,
        transcript: str,
        podcast_name: Optional[str] = None,
        episode_title: Optional[str] = None,
        model: Optional[str] = None,
    ) -> str:
        """Generate a summary of a podcast transcript.

        Args:
            transcript: Full transcript text to summarize.
            podcast_name: Optional name of the podcast for context.
            episode_title: Optional episode title for context.
            model: Claude model to use (defaults to claude-sonnet-4-20250514).

        Returns:
            Generated summary text.
        """
        client = self._get_client()

        context_parts: list[str] = []
        if podcast_name:
            context_parts.append(f"Podcast: {podcast_name}")
        if episode_title:
            context_parts.append(f"Episode: {episode_title}")

        context = "\n".join(context_parts) + "\n\n" if context_parts else ""

        message = client.messages.create(
            model=model or self.DEFAULT_MODEL,
            max_tokens=1024,
            messages=[
                {
                    "role": "user",
                    "content": f"""Please provide a concise summary of this podcast episode transcript.
Include key topics discussed, main takeaways, and any notable quotes or insights.

{context}Transcript:
{transcript}""",
                }
            ],
        )

        return message.content[0].text

    def summarize_from_file(
        self,
        transcript_path: Path,
        podcast_name: Optional[str] = None,
        episode_title: Optional[str] = None,
    ) -> str:
        """Generate a summary from a transcript file.

        Args:
            transcript_path: Path to the transcript text file.
            podcast_name: Optional name of the podcast for context.
            episode_title: Optional episode title for context.

        Returns:
            Generated summary text.

        Raises:
            FileNotFoundError: If transcript file does not exist.
        """
        if not transcript_path.exists():
            raise FileNotFoundError(f"Transcript file not found: {transcript_path}")

        transcript = transcript_path.read_text(encoding="utf-8")
        return self.summarize(transcript, podcast_name, episode_title)
