"""Offline evaluation of clinical extraction against hand-labelled synthetic transcripts.

    python -m app.ai.eval [evals/extraction_gold.json] [--provider NAME]

Without --provider it scores the built-in development model, which shows the harness works. With
--provider (self_hosted, sarvam, anthropic) it builds that provider from the API's settings (.env)
and scores the real model: for example MedGemma 2 behind vLLM, with AAROGYA_SELF_HOSTED_LLM_*. The
cases are sent to that provider, so use invented or consented text only.

It runs the provider's output through the same guardrails the product uses and scores what
survives. A case whose answer cannot be used (an error, a timeout, malformed JSON) is counted as
failed and its expected findings as missed, so an unreliable model cannot score well by failing.
It reports error rates alongside precision/recall because a model that is "accepted
a lot" can still be unsafe: acceptance by clinicians is not a target to optimise on its own.

Limits: the bundled fixtures are tiny and synthetic, so the numbers only show that the harness
works. Meaningful numbers need transcripts labelled by clinicians, in the languages you serve.
Suggestion quality (unsafe / unsupported rates) needs clinician-labelled cases and is not scored
here; at runtime every dropped suggestion is counted instead.
"""

import asyncio
import json
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from app.ai import guardrails
from app.ai.dev_llm import DevelopmentLLMProvider
from app.ai.llm import LLMError, LLMProvider, LLMRequest, LLMUnavailable
from app.ai.prompts import EXTRACTION_VERSION, render_extraction
from app.ai.schemas import KINDS_BY_PURPOSE

DEFAULT_FILE = Path(__file__).resolve().parents[2] / "evals" / "extraction_gold.json"


def _norm(s: str) -> str:
    return " ".join(s.casefold().split())


def run_case(llm: LLMProvider, case: dict[str, Any]) -> list[dict[str, str]]:
    segs = case["segments"]
    payload = {
        "allowed_kinds": sorted(KINDS_BY_PURPOSE[case["purpose"]]),
        "segments": [
            {"seq": s["seq"], "speaker_role": s["role"], "language": None, "text": s["text"]}
            for s in segs
        ],
    }
    system, prompt = render_extraction(payload)
    resp = asyncio.run(
        llm.complete(LLMRequest("clinical_extraction", EXTRACTION_VERSION, system, prompt, payload))
    )
    raw = json.loads(resp.text)["candidates"]
    views = [guardrails.SegmentView(s["seq"], s["text"], s["role"], str(s["seq"])) for s in segs]
    vetted = guardrails.vet_candidates(raw, views, case["purpose"])
    return [
        {"kind": v.candidate.kind, "text": v.candidate.text, "assertion": v.candidate.assertion}
        for v in vetted.kept
    ]


def score(cases: list[dict[str, Any]], llm: LLMProvider) -> dict[str, Any]:
    tp: dict[str, int] = defaultdict(int)
    fp: dict[str, int] = defaultdict(int)
    fn: dict[str, int] = defaultdict(int)
    neg_total = neg_right = 0
    failed: dict[str, int] = defaultdict(int)
    seconds: list[float] = []
    for case in cases:
        started = time.monotonic()
        try:
            found = run_case(llm, case)
        except (LLMError, ValueError, KeyError, TypeError) as exc:
            # Counted, never printed: an error could quote the case's text.
            failed[type(exc).__name__] += 1
            found = []
        seconds.append(time.monotonic() - started)
        got = {(g["kind"], _norm(g["text"]), g["assertion"]) for g in found}
        gold = {(g["kind"], _norm(g["text"]), g["assertion"]) for g in case["gold"]}
        for k, _t, _a in got & gold:
            tp[k] += 1
        for k, _t, _a in got - gold:
            fp[k] += 1
        for k, _t, _a in gold - got:
            fn[k] += 1
        for kind, text, assertion in gold:
            if assertion == "ABSENT":
                neg_total += 1
                neg_right += (kind, text, "ABSENT") in got
    kinds = sorted(set(tp) | set(fp) | set(fn))

    def ratio(a: int, b: int) -> float | None:
        return round(a / b, 3) if b else None

    per_kind = {
        k: {
            "precision": ratio(tp[k], tp[k] + fp[k]),
            "recall": ratio(tp[k], tp[k] + fn[k]),
            "tp": tp[k],
            "fp": fp[k],
            "fn": fn[k],
        }
        for k in kinds
    }
    t, f, m = sum(tp.values()), sum(fp.values()), sum(fn.values())
    return {
        "provider": llm.name,
        "model": llm.model,
        "cases": len(cases),
        "per_kind": per_kind,
        "precision": ratio(t, t + f),
        "recall": ratio(t, t + m),
        "unsupported_extra_rate": ratio(f, t + f),  # extracted but not in the gold labels
        "omission_rate": ratio(m, t + m),  # in the gold labels but missed
        "negation_accuracy": ratio(neg_right, neg_total),
        "failed_cases": sum(failed.values()),
        "failures_by_type": dict(failed),
        "seconds_per_case": round(sum(seconds) / len(seconds), 2) if seconds else None,
        "slowest_case_seconds": round(max(seconds), 2) if seconds else None,
    }


def provider_from_settings(name: str) -> LLMProvider:
    """The named provider exactly as the API would build it from its settings."""
    from app.ai.registry import get_llm
    from app.core.config import get_settings
    from app.main import create_app

    settings = get_settings()
    create_app(settings)  # registers the configured providers; connects to nothing
    return get_llm(name, environment=settings.environment)


def main(argv: list[str]) -> None:
    args = list(argv[1:])
    name = None
    if "--provider" in args:
        i = args.index("--provider")
        if i + 1 >= len(args):
            raise SystemExit("--provider needs a name, e.g. --provider self_hosted")
        name = args[i + 1]
        del args[i : i + 2]
    path = Path(args[0]) if args else DEFAULT_FILE
    cases = json.loads(path.read_text(encoding="utf-8"))
    try:
        llm = provider_from_settings(name) if name else DevelopmentLLMProvider()
    except LLMUnavailable as exc:
        raise SystemExit(str(exc)) from None
    print(json.dumps(score(cases, llm), indent=2))  # noqa: T201


if __name__ == "__main__":
    main(sys.argv)
