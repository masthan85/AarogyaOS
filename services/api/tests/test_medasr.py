"""MedASR on your own server, and comparing speech engines on your own recordings.

No real MedASR server is used: a fake one answers in the shape Google's container does
(github.com/Google-Health/medasr, python/serving)."""

import base64
import io
import json
import math
import wave
from array import array
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.core.config import Settings
from app.speech import batch_eval
from app.speech.batch_eval import Case, score
from app.speech.medasr import (
    MedAsrTranscriber,
    TranscriptionFailed,
    read_wav,
    split_at_pauses,
    to_wav,
)
from app.speech.provider import SAMPLE_RATE

SECRET = "patient Lakshmi Devi"


def tone(seconds: float, loud: bool = True) -> bytes:
    n = int(seconds * SAMPLE_RATE)
    amp = 8000 if loud else 0
    return array("h", (int(amp * math.sin(i / 7)) for i in range(n))).tobytes()


def test_long_audio_is_cut_at_pauses_and_nothing_is_lost() -> None:
    # Speech with short silences at 18.2 s and 36.4 s: the cuts should land in them.
    pcm = tone(18) + tone(0.4, loud=False) + tone(18) + tone(0.4, loud=False) + tone(10)
    pieces = split_at_pauses(pcm, max_seconds=20)
    assert b"".join(pieces) == pcm
    lengths = [len(p) / 2 / SAMPLE_RATE for p in pieces]
    assert all(s <= 20 for s in lengths) and len(pieces) == 3
    assert 18.0 <= lengths[0] <= 18.4  # cut inside the first silence
    assert split_at_pauses(tone(5)) == [tone(5)]  # short audio is sent whole


def test_wav_round_trip_and_wrong_formats_are_refused(tmp_path: Path) -> None:
    pcm = tone(1)
    ok = tmp_path / "ok.wav"
    ok.write_bytes(to_wav(pcm))
    assert read_wav(str(ok)) == pcm
    stereo = tmp_path / "stereo.wav"
    with wave.open(str(stereo), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(44100)
        w.writeframes(b"\0" * 400)
    with pytest.raises(ValueError, match="16 kHz mono 16-bit"):
        read_wav(str(stereo))


def test_it_sends_wav_to_googles_container_route_and_joins_the_pieces() -> None:
    seen: list[dict[str, Any]] = []

    def handle(r: httpx.Request) -> httpx.Response:
        body = json.loads(r.content)
        seen.append({"url": str(r.url), **body})
        return httpx.Response(200, json={"predictions": [{"text": f"  part {len(seen)} "}]})

    asr = MedAsrTranscriber(
        "http://10.0.0.7:8600", max_seconds=20, transport=httpx.MockTransport(handle)
    )
    text = asr.transcribe(tone(25))
    assert text == "part 1 part 2"
    assert seen[0]["url"] == "http://10.0.0.7:8600/v1/audio/transcriptions"
    wav = base64.b64decode(seen[0]["instances"][0]["file"])
    with wave.open(io.BytesIO(wav)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000, 1, 2)


def test_refusals_and_failures_carry_no_content() -> None:
    answers = [
        httpx.Response(500, text=f"crash while reading {SECRET}"),
        httpx.Response(200, json={"predictions": [{"error": f"Invalid wav for {SECRET}"}]}),
        httpx.Response(200, text="not json"),
    ]
    for answer in answers:
        asr = MedAsrTranscriber(
            "http://127.0.0.1:8600", transport=httpx.MockTransport(lambda _r, a=answer: a)
        )
        with pytest.raises(TranscriptionFailed) as err:
            asr.transcribe(tone(1))
        assert SECRET not in str(err.value)


def test_the_address_rules_and_production_approval() -> None:
    with pytest.raises(ValueError, match="MedASR address"):
        MedAsrTranscriber("http://8.8.8.8:8600")
    with pytest.raises(ValueError, match="AAROGYA_MEDASR_URL"):
        Settings(medasr_url="http://medasr.example.com")
    strong = {
        "environment": "production",
        "jwt_secret": "s" * 40,
        "field_encryption_key": "MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTIzNDU2Nzg5MDE=",
        "database_url": "postgresql+psycopg://app:long-password@db.internal:5432/aarogya",
    }
    with pytest.raises(ValueError, match="PATIENT_DATA_PROVIDERS"):
        Settings(**strong, medasr_url="https://medasr.example.com")  # type: ignore[arg-type]
    Settings(**strong, medasr_url="https://medasr.example.com", patient_data_providers=["medasr"])  # type: ignore[arg-type]


class Fake:
    model = "fake-1"

    def __init__(self, name: str, answers: dict[bytes, str | Exception]) -> None:
        self.name, self.answers = name, answers

    def transcribe(self, pcm: bytes) -> str:
        a = self.answers[pcm]
        if isinstance(a, Exception):
            raise a
        return a


def test_scores_count_words_terms_and_failures_and_print_no_transcript() -> None:
    a, b, c = tone(1), tone(2), tone(3)
    cases = [
        Case("d1", a, "start metformin five hundred twice daily"),
        Case("d2", b, "amlodipine five milligram once daily"),
        Case("d3", c, "review in two weeks"),
    ]
    engine = Fake(
        "good",
        {
            a: "start met forming five hundred twice daily",  # drug name misheard
            b: f"amlodipine five milligram once daily {SECRET}",
            c: TranscriptionFailed("MedASR answered 500"),
        },
    )
    result = score(engine, cases, ["metformin", "amlodipine"])  # type: ignore[arg-type]
    assert result["recordings"] == 3 and result["failed_recordings"] == 1
    assert result["medical_terms_missed"] == 0.5  # metformin missed, amlodipine right
    assert result["word_error_rate_by_recording"]["d3"] == 1.0  # a failure counts as all wrong
    # d1: 1 substitution + 1 insertion; d2: 3 inserted words; d3: 4 missed; over 6 + 5 + 4 words
    assert result["word_error_rate"] == round((2 + 3 + 4) / 15, 3)
    assert SECRET not in json.dumps(result) and "met forming" not in json.dumps(result)


def test_the_command_compares_configured_engines(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "d1.wav").write_bytes(to_wav(tone(2)))
    manifest = {
        "language_hint": "en-IN",
        "lexicon": ["metformin"],
        "cases": [{"id": "d1", "audio": "d1.wav", "reference": "start metformin"}],
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest))
    batch_eval.main(["x", str(path), "--engine", "development"])
    out = json.loads(capsys.readouterr().out)
    assert out[0]["engine"] == "development" and out[0]["recordings"] == 1
    assert "start metformin" not in json.dumps(out)
    with pytest.raises(SystemExit, match="AAROGYA_MEDASR_URL"):
        batch_eval.main(["x", str(path), "--engine", "medasr"])
