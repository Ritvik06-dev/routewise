"""Phase 5.2: run the 25 labelled sentences through one or more models and compare.

    python backend\\scripts\\eval_intent.py                         # qwen3:4b only (~3 min)
    python backend\\scripts\\eval_intent.py --models qwen3:4b qwen3:8b   # 8b adds ~15 min

Writes docs/intent_eval.md (summary table + every mistake) for the README.
"""
import argparse
import statistics
import sys
from datetime import date
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
from app.evaluation import grade_case, load_cases
from app.intent import OllamaClient, keyword_fallback, parse_intent

ROOT = Path(__file__).resolve().parents[2]
CHECKS = ["persona", "mode", "time", "essentials_f1", "high_factors", "overall"]

parser = argparse.ArgumentParser()
parser.add_argument("--models", nargs="+", default=["qwen3:4b"])
parser.add_argument("--no-baseline", action="store_true",
                    help="skip the keyword-only (no LLM) baseline row")
parser.add_argument("--limit", type=int, default=None, help="only the first N cases")
parser.add_argument("--out", default=str(ROOT / "docs" / "intent_eval.md"))
args = parser.parse_args()

cases = load_cases()[: args.limit]
summary, mistakes = {}, {}
BASELINE = "keywords only (no LLM)"


class KeywordClient:
    """Baseline: what we'd get with no LLM at all - just the keyword fallback."""
    model = BASELINE
    last_stats: dict = {}

    def generate_json(self, system, user, schema):
        return keyword_fallback(user).model_dump_json()


models = ([] if args.no_baseline else [BASELINE]) + args.models
for model in models:
    if model == BASELINE:
        client = KeywordClient()
    else:
        client = OllamaClient(model=model, timeout=180)
        print(f"\n=== {model}: warming up (loading the model)...")
        parse_intent("hello", client=client)
    print(f"\n=== {model}")

    rows, latencies, fallbacks = [], [], 0
    mistakes[model] = []
    for case in cases:
        result = parse_intent(case.text, client=client)
        grades = grade_case(case, result.intent)
        rows.append(grades)
        latencies.append(result.latency_ms / 1000)
        fallbacks += result.source == "fallback"

        bad = [k for k in CHECKS[:-1] if grades[k] is not None and grades[k] < 1]
        mark = "OK " if not bad else "x  "
        print(f"  {mark}#{case.id:<2} {grades['overall']:4.0%}  {result.latency_ms / 1000:4.1f}s  "
              f"{case.text[:60]}")
        if bad or result.source == "fallback":
            i = result.intent
            mistakes[model].append(
                f"| {case.id} | {case.text[:55]} | {', '.join(bad) or 'fallback'} | "
                f"{i.persona}, {i.travel_mode}, {i.time_of_day}, {sorted(i.essentials)} |")

    def avg(key):
        vals = [r[key] for r in rows if r[key] is not None]
        return sum(vals) / len(vals) if vals else 0.0

    summary[model] = {k: avg(k) for k in CHECKS}
    summary[model]["valid_json"] = 1 - fallbacks / len(cases)
    summary[model]["median_s"] = statistics.median(latencies)
    summary[model]["p90_s"] = (statistics.quantiles(latencies, n=10)[-1]
                               if len(latencies) >= 2 else latencies[0])

# ---------------------------------------------------------------- report
lines = [f"# Intent parser evaluation\n",
         f"{len(cases)} hand-labelled sentences (`backend/eval/intent_cases.json`), "
         f"run on {date.today()} on an RTX 3050 6 GB laptop GPU via Ollama.\n",
         "| Model | Valid JSON | Persona | Mode | Time | Essentials F1 | Key factors ≥2 | "
         "**Overall** | Median s | p90 s |",
         "|---|---|---|---|---|---|---|---|---|---|"]
for model, s in summary.items():
    lines.append(f"| {model} | {s['valid_json']:.0%} | {s['persona']:.0%} | {s['mode']:.0%} | "
                 f"{s['time']:.0%} | {s['essentials_f1']:.0%} | {s['high_factors']:.0%} | "
                 f"**{s['overall']:.0%}** | {s['median_s']:.1f} | {s['p90_s']:.1f} |")
for model, rows_md in mistakes.items():
    lines += [f"\n## Mistakes: {model}\n", "| # | Sentence | Wrong | Model said |",
              "|---|---|---|---|", *(rows_md or ["| - | none | - | - |"])]

out = Path(args.out)
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n" + "\n".join(lines[2:4 + len(summary)]))
print(f"\nFull report: {out}")
