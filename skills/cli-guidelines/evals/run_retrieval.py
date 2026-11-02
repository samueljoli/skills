#!/usr/bin/env python3
"""Deterministic retrieval eval; standard library only. No LLM calls."""
from __future__ import annotations
import argparse
import importlib.util
import json
import math
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('cli_guidelines', BASE / 'scripts' / 'cli_guidelines.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def evaluate(source: str, cases: list[dict], *, top_k: int, budget: int) -> dict:
    index = mod.build_index(source)
    full_chars = len(mod.guidelines_only(source))
    passed = 0
    eligible = 0
    chars = []
    details = []
    for case in cases:
        ranked = mod.rank(index, case['query'], case.get('topic'))
        selected = []
        used = 0
        for _, item in ranked:
            if len(selected) >= top_k:
                break
            output = f"[{item['id']}] {item['title']}\n{item['url']}\n" + mod.preview(item['text'], case['query'], 600) + '\n'
            if used + len(output) > budget:
                continue
            selected.append(item)
            used += len(output)
        success = any(c['anchor'] == case['expected_anchor'] for c in selected)
        eligible += 1
        passed += int(success)
        chars.append(used)
        details.append({'query': case['query'], 'pass': success, 'expected_anchor': case['expected_anchor'], 'returned': [c['anchor'] for c in selected], 'chars': used})
    mean_chars = sum(chars) / max(len(chars), 1)
    return {
        'corpus_chunks': len(index['chunks']),
        'source_sha256': index['source_sha256'],
        'cases': eligible,
        'retrieval_recall_at_k': round(passed / max(eligible, 1), 3),
        'max_context_chars': budget,
        'max_observed_chars': max(chars, default=0),
        'mean_retrieval_chars': round(mean_chars),
        'reviewer_guidelines_chars': full_chars,
        'estimated_retrieval_to_full_ratio': round(mean_chars / full_chars, 3) if full_chars else None,
        'note': 'Character counts measure retrieval footprint, not billed model tokens. Real agent token counts need runner instrumentation.',
        'details': details,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--real', action='store_true', help='Evaluate the official source after sync')
    ap.add_argument('--top-k', type=int, default=3)
    ap.add_argument('--max-chars', type=int, default=3000)
    args = ap.parse_args()
    src = BASE / ('references/upstream.md' if args.real else 'fixtures/synthetic_guidelines.md')
    if not src.exists():
        ap.error(f'{src} unavailable. Run python3 scripts/cli_guidelines.py sync first.')
    cases = json.loads((BASE / 'evals/retrieval_cases.json').read_text())
    result = evaluate(src.read_text(), cases, top_k=args.top_k, budget=args.max_chars)
    print(json.dumps(result, indent=2))
    # Strict coverage and budget check; use conservative threshold for real corpus.
    threshold = 0.7 if args.real else 0.9
    return 0 if result['retrieval_recall_at_k'] >= threshold and result['max_observed_chars'] <= args.max_chars else 1

if __name__ == '__main__':
    raise SystemExit(main())
