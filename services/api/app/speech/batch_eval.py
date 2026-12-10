"""Compare speech-to-text engines on your own recordings, for example for a dictation mode.

    python -m app.speech.batch_eval manifest.json --engine medasr --engine sarvam

The manifest lists recordings with a reference transcript a person has checked, and the medical
terms to score (drug names, conditions, tests):

    {
      "language_hint": "en-IN",
      "lexicon": ["metformin", "amlodipine", "hba1c"],
      "cases": [{"id": "dictation-01", "audio": "dictation-01.wav", "reference": "..."}]
    }

Audio is 16 kHz mono 16-bit WAV, as the app records; paths are relative to the manifest.

Engines: `medasr` (Google Health's MedASR on your server, AAROGYA_MEDASR_URL), or any speech
provider the API has configured (`sarvam`, `development`) through its own `transcribe`. Each
engine's audio goes to that engine: use invented or consented recordings only.

Scores per engine: word error rate (pooled over all words, and the mean per recording), character
error rate, the share of lexicon terms missed, failed recordings, and seconds of processing per
second of audio. A failed recording counts as entirely wrong, so an unreliable engine cannot look
accurate. Only scores are printed: never a transcript, which could hold patient details.
"""

import asyncio
import json
import sys
import time
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from app.speech.eval import _edit_distance, character_error_rate, medical_term_error_rate, tokens
from app.speech.medasr import MedAsrTranscriber, TranscriptionFailed, read_wav
from app.speech.provider import BYTES_PER_SECOND, ProviderError, SpeechProvider, StreamOptions


class Transcriber(Protocol):
    name: str
    model: str

    def transcribe(self, pcm: bytes) -> str: ...


class ProviderTranscriber:
    """A configured streaming provider, used on a finished recording."""

    def __init__(self, provider: SpeechProvider, language_hint: str) -> None:
        self._provider = provider
        self.name, self.model = provider.name, provider.model
        self._opts = StreamOptions(language_hint=language_hint, diarise=False)

    def transcribe(self, pcm: bytes) -> str:
        segments = asyncio.run(self._provider.transcribe(pcm, self._opts))
        return " ".join(s.text for s in segments if s.is_final and s.text.strip())


@dataclass
class Case:
    id: str
    pcm: bytes
    reference: str


def load(path: Path) -> tuple[list[Case], list[str], str]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    cases = [
        Case(str(c["id"]), read_wav(str(path.parent / c["audio"])), str(c["reference"]))
        for c in data["cases"]
    ]
    return cases, [str(t) for t in data.get("lexicon", [])], str(data.get("language_hint", "auto"))


def score(engine: Transcriber, cases: list[Case], lexicon: list[str]) -> dict[str, Any]:
    edits = words = 0
    wers: list[float] = []
    cers: list[float] = []
    terms: list[float] = []
    failed: dict[str, int] = defaultdict(int)
    busy = audio = 0.0
    per_case: dict[str, float] = {}
    for case in cases:
        started = time.monotonic()
        try:
            hypothesis = engine.transcribe(case.pcm)
        except (TranscriptionFailed, ProviderError, OSError, ValueError) as exc:
            failed[type(exc).__name__] += 1
            hypothesis = ""
        busy += time.monotonic() - started
        audio += len(case.pcm) / BYTES_PER_SECOND
        ref = tokens(case.reference)
        distance = _edit_distance(ref, tokens(hypothesis))
        edits += distance
        words += len(ref)
        wer = distance / len(ref) if ref else float(bool(tokens(hypothesis)))
        wers.append(wer)
        per_case[case.id] = round(wer, 3)
        cers.append(character_error_rate(case.reference, hypothesis))
        if any(t in {x.casefold() for x in lexicon} for t in ref):
            terms.append(medical_term_error_rate(case.reference, hypothesis, lexicon))

    def mean(xs: list[float]) -> float | None:
        return round(sum(xs) / len(xs), 3) if xs else None

    return {
        "engine": engine.name,
        "model": engine.model,
        "recordings": len(cases),
        "audio_seconds": round(audio, 1),
        "word_error_rate": round(edits / words, 3) if words else None,
        "word_error_rate_mean_per_recording": mean(wers),
        "character_error_rate": mean(cers),
        "medical_terms_missed": mean(terms),
        "failed_recordings": sum(failed.values()),
        "failures_by_type": dict(failed),
        "processing_seconds_per_audio_second": round(busy / audio, 3) if audio else None,
        "word_error_rate_by_recording": per_case,
    }


def engine_from_settings(name: str, language_hint: str) -> Transcriber:
    from app.core.config import get_settings

    settings = get_settings()
    if name == "medasr":
        if not settings.medasr_url:
            raise SystemExit("MedASR is not configured: set AAROGYA_MEDASR_URL.")
        return MedAsrTranscriber(settings.medasr_url)
    from app.main import create_app
    from app.speech.provider import ProviderNotAvailable
    from app.speech.registry import get_provider

    create_app(settings)  # registers the configured providers; connects to nothing
    try:
        return ProviderTranscriber(
            get_provider(name, environment=settings.environment), language_hint
        )
    except ProviderNotAvailable as exc:
        raise SystemExit(str(exc)) from None


def main(argv: list[str]) -> None:
    args = list(argv[1:])
    names: list[str] = []
    while "--engine" in args:
        i = args.index("--engine")
        if i + 1 >= len(args):
            raise SystemExit("--engine needs a name, e.g. --engine medasr")
        names.append(args[i + 1])
        del args[i : i + 2]
    if len(args) != 1 or not names:
        raise SystemExit(
            "usage: python -m app.speech.batch_eval manifest.json --engine NAME [--engine NAME]"
        )
    try:
        cases, lexicon, hint = load(Path(args[0]))
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    results = [score(engine_from_settings(n, hint), cases, lexicon) for n in names]
    print(json.dumps(results, indent=2))  # noqa: T201


if __name__ == "__main__":
    main(sys.argv)
