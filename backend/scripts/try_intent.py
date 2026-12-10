"""Phase 5.1: try the intent parser on your own sentence (needs Ollama running).

    python backend\\scripts\\try_intent.py "I deliver for Swiggy at night, need petrol pumps"
    python backend\\scripts\\try_intent.py --model qwen3:4b "student walking back to my PG"
"""
import argparse
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
from app.intent import OllamaClient, departure_for, intent_to_profile, parse_intent

parser = argparse.ArgumentParser()
parser.add_argument("text")
parser.add_argument("--model", default=None, help="Ollama model, default from .env")
args = parser.parse_args()

client = OllamaClient(model=args.model)
result = parse_intent(args.text, client=client)
intent = result.intent

print(f"\nmodel: {client.model} | source: {result.source} | {result.latency_ms:,.0f} ms")
st = client.last_stats
if st:
    rate = st["output_tokens"] / st["output_s"] if st["output_s"] else 0
    print(f"  load {st['load_s']:.1f}s | read prompt: {st['prompt_tokens']} tokens in "
          f"{st['prompt_s']:.1f}s | wrote: {st['output_tokens']} tokens in "
          f"{st['output_s']:.1f}s ({rate:.0f} tokens/s)")
if result.error:
    print(f"LLM error (used fallback): {result.error}")
print(intent.model_dump_json(indent=2))

profile = intent_to_profile(intent)
total = sum(profile.weights.values()) or 1
print("\nScoring weights (normalized):")
for name, w in sorted(profile.weights.items(), key=lambda kv: -kv[1]):
    print(f"  {name:<13} {w / total:5.0%}")
print(f"Essentials: {profile.essentials or '-'}")
print(f"Evaluate at: {departure_for(intent):%a %H:%M}")
