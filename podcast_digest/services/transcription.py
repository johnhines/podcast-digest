"""Audio transcription service using OpenAI Whisper."""

from pathlib import Path
from typing import Optional

import whisper

from podcast_digest.config import Settings


class TranscriptionResult:
    """Result of a transcription operation."""

    def __init__(self, text: str, language: str, segments: list[dict]) -> None:
        """Initialize transcription result.

        Args:
            text: Full transcribed text.
            language: Detected language code.
            segments: List of timestamped segments.
        """
        self.text = text
        self.language = language
        self.segments = segments


class TranscriptionService:
    """Service for transcribing audio files using Whisper."""

    def __init__(self, settings: Settings) -> None:
        """Initialize transcription service.

        Args:
            settings: Application settings containing Whisper configuration.
        """
        self._settings = settings
        self._model: Optional[whisper.Whisper] = None

    def _get_model(self) -> whisper.Whisper:
        """Load Whisper model lazily."""
        if self._model is None:
            self._model = whisper.load_model(self._settings.whisper_model)
        return self._model

    def transcribe(self, audio_path: Path) -> TranscriptionResult:
        """Transcribe an audio file.

        Args:
            audio_path: Path to the audio file to transcribe.

        Returns:
            TranscriptionResult with text and metadata.

        Raises:
            FileNotFoundError: If audio file does not exist.
            ValueError: If file format is not supported.
        """
        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        model = self._get_model()
        result = model.transcribe(str(audio_path))

        return TranscriptionResult(
            text=result["text"],
            language=result["language"],
            segments=result["segments"],
        )

    def save_transcript(self, result: TranscriptionResult, output_path: Path) -> Path:
        """Save transcription result to a text file.

        Args:
            result: Transcription result to save.
            output_path: Path where transcript should be saved.

        Returns:
            Path to the saved transcript file.
        """
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(result.text, encoding="utf-8")
        return output_path
