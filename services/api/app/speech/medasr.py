"""Google Health's MedASR, a speech-to-text model for medical dictation, run on your own server.

MedASR transcribes a finished recording, not a live stream, and was trained for dictation rather
than conversation (Google Research, January 2026). It is therefore not a provider for the recorded
consultation: it is offered for evaluating a doctor's dictation mode against the streaming provider
(`app/speech/batch_eval.py`). Which languages and accents it handles is not stated in what Google
has published that we could read; measure it on your own recordings before relying on it.

The server is Google's container from github.com/Google-Health/medasr (`python/serving`). Its
contract, from that code: `POST <url>/v1/audio/transcriptions` with JSON
`{"instances": [{"file": "<base64 WAV, 16 kHz>"}]}`, answering `{"predictions": [{"text": ...}]}`
or `{"predictions": [{"error": ...}]}`. It transcribes each file in one pass, so long audio is cut
here into pieces of at most `max_seconds`, at the quietest moment near each boundary so a word is
not split. Audio never leaves the address you configure.
"""

import base64
import io
import wave
from array import array
from typing import Any

import httpx

from app.ai.self_hosted import address_problem
from app.speech.provider import SAMPLE_RATE

NAME = "medasr"
SAMPLE_WIDTH = 2  # 16-bit PCM, as the app records


class TranscriptionFailed(Exception):
    """The server could not be reached or refused the audio. Never carries content."""


def to_wav(pcm: bytes) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(SAMPLE_WIDTH)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(pcm)
    return out.getvalue()


def split_at_pauses(
    pcm: bytes, max_seconds: float = 20.0, search_seconds: float = 3.0
) -> list[bytes]:
    """Pieces of at most `max_seconds`, each cut at the quietest 100 ms before the limit."""
    frame = SAMPLE_RATE // 10  # 100 ms of samples
    limit = int(max_seconds * SAMPLE_RATE)
    search = int(search_seconds * SAMPLE_RATE)
    samples = array("h")
    samples.frombytes(pcm[: len(pcm) - len(pcm) % SAMPLE_WIDTH])
    pieces: list[bytes] = []
    start = 0
    while len(samples) - start > limit:
        best, best_energy = start + limit, None
        for at in range(start + limit - search, start + limit - frame + 1, frame):
            window = samples[at : at + frame]
            energy = sum(abs(s) for s in window)
            if best_energy is None or energy < best_energy:
                best, best_energy = at + frame // 2, energy
        pieces.append(samples[start:best].tobytes())
        start = best
    pieces.append(samples[start:].tobytes())
    return [p for p in pieces if p]


class MedAsrTranscriber:
    name = NAME
    model = "medasr"

    def __init__(
        self,
        base_url: str,
        *,
        timeout_seconds: float = 120.0,
        max_seconds: float = 20.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        problem = address_problem(base_url)
        if problem:
            raise ValueError(f"The MedASR address {problem}")
        self._url = base_url.rstrip("/") + "/v1/audio/transcriptions"
        self._timeout = timeout_seconds
        self._max_seconds = max_seconds
        self._transport = transport

    def transcribe(self, pcm: bytes) -> str:
        texts = []
        with httpx.Client(timeout=self._timeout, transport=self._transport) as http:
            for piece in split_at_pauses(pcm, self._max_seconds):
                body = {"instances": [{"file": base64.b64encode(to_wav(piece)).decode()}]}
                try:
                    r = http.post(self._url, json=body)
                except httpx.HTTPError as exc:
                    raise TranscriptionFailed(
                        f"MedASR unreachable ({type(exc).__name__})"
                    ) from None
                if r.status_code != 200:
                    raise TranscriptionFailed(f"MedASR answered {r.status_code}")
                texts.append(_text(r))
        return " ".join(t for t in texts if t)


def _text(r: httpx.Response) -> str:
    try:
        body: Any = r.json()
        prediction = body["predictions"][0]
    except (ValueError, KeyError, IndexError, TypeError):
        raise TranscriptionFailed("MedASR answered in an unexpected shape") from None
    if not isinstance(prediction, dict) or "error" in prediction:
        raise TranscriptionFailed("MedASR refused the audio")
    text = prediction.get("text")
    if not isinstance(text, str):
        raise TranscriptionFailed("MedASR answered without text")
    return " ".join(text.split())


def read_wav(path: str) -> bytes:
    """16 kHz, mono, 16-bit PCM from a WAV file, as the app records; anything else is refused."""
    with wave.open(path, "rb") as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (SAMPLE_RATE, 1, SAMPLE_WIDTH):
            raise ValueError(
                f"{path}: need 16 kHz mono 16-bit WAV, got {w.getframerate()} Hz, "
                f"{w.getnchannels()} channel(s), {8 * w.getsampwidth()}-bit. Convert it first, "
                "for example: ffmpeg -i in.m4a -ar 16000 -ac 1 -sample_fmt s16 out.wav"
            )
        return w.readframes(w.getnframes())
