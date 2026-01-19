# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Personal podcast processing agent that fetches saved episodes from Spotify, transcribes audio locally with Whisper, and generates personalized summaries using Claude API.

## Tech Stack

- Python 3.11+
- spotipy - Spotify API integration
- openai-whisper - Local audio transcription
- anthropic SDK - Claude API for summaries
- rich - Terminal formatting
- typer - CLI framework

## Build and Development Commands

```bash
# Install dependencies
pip install -r requirements.txt

# Run CLI
python -m podcast_digest --help
```

## Architecture

```
podcast_digest/
├── cli.py              # Typer CLI commands (episodes, transcribe, summarize, config)
├── config.py           # Pydantic settings from .env
├── models/
│   └── episode.py      # Episode dataclass with Spotify data mapping
└── services/
    ├── spotify.py      # SpotifyClient - fetches saved episodes via spotipy
    ├── transcription.py # TranscriptionService - Whisper audio-to-text
    └── summarization.py # SummarizationService - Claude API summaries
```

**Data flow:** Spotify API → Episode metadata → Local audio file → Whisper transcription → Claude summarization

**Configuration:** Uses pydantic-settings to load from `.env` file. Copy `.env.example` to `.env` and fill in credentials.

## Code Guidelines

- Use type hints on all functions and methods
- Be extremely careful with file paths - never delete files without explicit user confirmation
