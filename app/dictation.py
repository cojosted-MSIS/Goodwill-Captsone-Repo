"""Dictation: speech to text for a worker's note (add-dictation).

The worker records a short clip in the browser. The server turns it into text and returns only the text,
which goes into the note box for the worker to edit. Nothing is drafted or sent until the worker presses
Draft my note, and the review screen stays the safeguard: transcription can mishear names, dates, and
numbers.

The audio is handled in memory only: it is never written to disk, stored, logged, audited, cached, or put
on the device. The transcript passes through the same SSN masking and refusal as typed text before it is
returned; a refused transcript is never returned. The audit records the duration in seconds and the
character count only.

Providers (config `dictation.provider`):
- `local` (default): faster-whisper on this server, with the model size from config (base or small). The
  package is optional (`pip install -e .[dictation]`); without it dictation is unavailable and says so.
- `hosted`: an OpenAI-compatible `/audio/transcriptions` service, off unless its address, model, and key are
  configured. Whether audio may leave the server is [TBC with Goodwill].
- `off`: no dictation.
"""

from __future__ import annotations

import io
import logging
import os
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

import httpx

from .config_loader import AppConfig
from .ssn_guard import guard

logger = logging.getLogger(__name__)

DICTATION_REFUSED = "Nothing was saved. Please say only the last four digits."
NOT_AVAILABLE = "Dictation is not set up on this server. You can type your note."
TOO_LONG = "That recording is too long. Please keep it under {seconds} seconds, or type your note."
TOO_BIG = "That recording is too large. Please record a shorter clip, or type your note."
NOTHING_HEARD = "No words were heard. Please try again closer to the microphone, or type your note."
FAILED = "The recording could not be turned into text. Please try again, or type your note."
AUDIO_TYPES = ("audio/webm", "audio/ogg", "audio/mp4", "audio/mpeg", "audio/wav", "audio/x-wav")


class DictationUnavailable(Exception):
    """No provider can run: dictation is off, or its package or settings are missing."""


class DictationFailed(Exception):
    """The provider could not turn this audio into text. Never carries the audio or any text."""


@dataclass(frozen=True)
class Heard:
    text: str
    seconds: float  # the audio's length as the provider measured it


class Provider(Protocol):
    name: str

    def transcribe(self, audio: bytes, content_type: str) -> Heard: ...


class LocalWhisper:
    """faster-whisper on this server. The model loads once, on first use, from the Hugging Face cache (or
    `dictation.local.download_root`). The audio is decoded from memory: no file is written."""

    name = "local"

    def __init__(self, model_size: str, compute_type: str, download_root: str | None, language: str | None) -> None:
        self.model_size, self.compute_type, self.download_root, self.language = model_size, compute_type, download_root, language
        self._model = None
        self._lock = threading.Lock()

    @staticmethod
    def installed() -> bool:
        try:
            import faster_whisper  # noqa: F401
        except ImportError:
            return False
        return True

    def model(self):
        with self._lock:
            if self._model is None:
                try:
                    from faster_whisper import WhisperModel
                except ImportError as exc:
                    raise DictationUnavailable("faster-whisper is not installed") from exc
                self._model = WhisperModel(self.model_size, device="cpu", compute_type=self.compute_type, download_root=self.download_root)
            return self._model

    def transcribe(self, audio: bytes, content_type: str) -> Heard:
        model = self.model()
        try:
            segments, info = model.transcribe(io.BytesIO(audio), language=self.language, beam_size=1, vad_filter=True)
            text = " ".join(s.text.strip() for s in segments).strip()
        except Exception as exc:  # noqa: BLE001  (a bad clip; never log what was in it)
            raise DictationFailed(type(exc).__name__) from None
        return Heard(text=text, seconds=float(info.duration))


class HostedProvider:
    """An OpenAI-compatible transcription service. Off unless configured [TBC with Goodwill: may audio leave the server?]."""

    name = "hosted"

    def __init__(self, base_url: str, model: str, api_key: str, timeout: float) -> None:
        self.base_url, self.model, self._key, self.timeout = base_url.rstrip("/"), model, api_key, timeout

    def transcribe(self, audio: bytes, content_type: str) -> Heard:
        try:
            r = httpx.post(f"{self.base_url}/audio/transcriptions", headers={"Authorization": f"Bearer {self._key}"},
                           data={"model": self.model, "response_format": "verbose_json"},
                           files={"file": ("clip" + _suffix(content_type), audio, content_type)}, timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise DictationFailed(type(exc).__name__) from None
        if r.status_code != 200:
            raise DictationFailed(f"status {r.status_code}")
        body = r.json()
        return Heard(text=str(body.get("text", "")).strip(), seconds=float(body.get("duration") or 0))


def _suffix(content_type: str) -> str:
    return {"audio/webm": ".webm", "audio/ogg": ".ogg", "audio/mp4": ".m4a", "audio/mpeg": ".mp3"}.get(content_type, ".wav")


def build_provider(config: AppConfig, env: dict[str, str] | None = None) -> Provider | None:
    """The configured provider, or None when dictation is off or cannot run here."""
    d = config.settings.dictation
    env = os.environ if env is None else env
    if d.provider == "off":
        return None
    if d.provider == "hosted":
        key = env.get(d.hosted.api_key_env, "").strip()
        if not (d.hosted.base_url and d.hosted.model and key):
            return None
        return HostedProvider(d.hosted.base_url, d.hosted.model, key, d.hosted.timeout_seconds)
    if not LocalWhisper.installed():
        return None
    return LocalWhisper(d.local.model_size, d.local.compute_type, d.local.download_root, d.local.language)


class RateLimit:
    """At most `count` clips per worker in `window_seconds`, in memory (one app process)."""

    def __init__(self, count: int, window_seconds: float, now: Callable[[], float] = time.monotonic) -> None:
        self.count, self.window, self.now = count, window_seconds, now
        self._seen: dict[str, deque] = {}
        self._lock = threading.Lock()

    def take(self, who: str) -> float | None:
        """None when allowed (and counted), else the seconds until the next clip is allowed."""
        with self._lock:
            t = self.now()
            q = self._seen.setdefault(who, deque())
            while q and t - q[0] >= self.window:
                q.popleft()
            if len(q) >= self.count:
                return max(1.0, self.window - (t - q[0]))
            q.append(t)
            return None


@dataclass(frozen=True)
class Transcript:
    text: str | None  # None when refused, too long, or nothing was heard
    seconds: int
    message: str | None  # a plain message for the worker when there is no text
    masked: int = 0


def transcribe(provider: Provider, audio: bytes, content_type: str, config: AppConfig) -> Transcript:
    """Turn a clip into text and check it like typed text. The audio stays in memory and is dropped here."""
    d = config.settings.dictation
    try:
        heard = provider.transcribe(audio, content_type)
    finally:
        del audio  # the only reference this function holds
    seconds = round(heard.seconds)
    if heard.seconds > d.max_seconds + 1:
        return Transcript(None, seconds, TOO_LONG.format(seconds=d.max_seconds))
    if not heard.text.strip():
        return Transcript(None, seconds, NOTHING_HEARD)
    checked = guard(heard.text.strip(), config)
    if checked.refused:
        return Transcript(None, seconds, DICTATION_REFUSED)
    return Transcript(checked.text, seconds, None, checked.masked)
