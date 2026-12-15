"""Test providers against fixed public agendas without publishing or using caches."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from scraper import summarize as s


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=["cloudflare", "openai", "extract", "combined"])
    parser.add_argument("--limit", type=int, choices=range(1, 9), default=8)
    args = parser.parse_args()
    models = {"cloudflare": [s.CF_MODEL], "openai": [s.DEFAULT_MODEL], "extract": [],
              "combined": [s.CF_MODEL, s.DEFAULT_MODEL]}[args.provider]
    if not set(models).issubset(s._configured_models()):
        print(f"::error::{args.provider} is not configured for this run")
        return 2

    corpus = Path(__file__).resolve().parents[1] / "tests" / "editorial_agendas.json"
    rows = []
    for case in json.loads(corpus.read_text(encoding="utf-8"))[:args.limit]:
        fetch = s._fetch_text_url if case["kind"] == "text" else s._fetch_pdf_url
        source, _ = fetch(case["url"])
        if not source or hashlib.sha256(source.encode()).hexdigest() != case["sha256"]:
            print(f"::warning::{case['city']} agenda unavailable or changed")
            continue
        if models:
            briefing, model, _, attempts, warnings, issue = s._generate(source, models)
        else:
            briefing, warnings = s._deterministic_briefing(source)
            model, issue, attempts = None, "", 0
        count = len(briefing.get("items", []))
        print(f"{case['city']} {case['date']} {model} {count} stories, {attempts} attempts, "
              f"{len(warnings)} warnings, {issue or 'ok'}", flush=True)
        rows.append(dict(case=case, model=model, briefing=briefing, attempts=attempts,
                         warnings=warnings, issue=issue))
        if not count and issue in {"authentication", "invalid-account-id", "model-not-found",
                                   "out-of-credit", "rate-limited", "model-unavailable"}:
            break

    Path("trial.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    return int(len(rows) != args.limit or any(not row["briefing"].get("items") for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
