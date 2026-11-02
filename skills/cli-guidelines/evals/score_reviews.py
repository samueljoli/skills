#!/usr/bin/env python3
"""Score review finding JSONL. Does not run an LLM or claim evaluation of one."""
from __future__ import annotations
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def load_jsonl(path: Path) -> dict:
    result = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.strip():
            obj = json.loads(line)
            cid = obj['case_id']
            if cid in result:
                raise ValueError(f'duplicate case_id: {cid}')
            result[cid] = obj
    return result


def score(expected: dict, predicted: dict) -> dict:
    tp = fp = fn = 0
    per_case = []
    all_case_ids = sorted(set(expected) | set(predicted))
    for cid in all_case_ids:
        truth = expected.get(cid, {}).get('expected', [])
        found = predicted.get(cid, {}).get('findings', [])
        matched = set()
        local_tp = 0
        for finding in found:
            hit = next((i for i, ref in enumerate(truth) if i not in matched
                        and ref['rule'] == finding.get('rule')
                        and ref['file'] == finding.get('file')
                        and isinstance(finding.get('line'), int)
                        and abs(ref['line'] - finding['line']) <= 2), None)
            if hit is None:
                fp += 1
            else:
                matched.add(hit)
                local_tp += 1
                tp += 1
        fn += len(truth) - len(matched)
        per_case.append({'case_id': cid, 'expected': len(truth), 'predicted': len(found), 'matched': local_tp, 'false_positives': len(found) - local_tp})
    precision = tp / (tp+fp) if tp+fp else (1.0 if tp+fn == 0 else 0.0)
    recall = tp / (tp+fn) if tp+fn else 1.0
    return {'true_positive': tp, 'false_positive': fp, 'false_negative': fn,
            'precision': round(precision, 3), 'recall': round(recall, 3),
            'f1': round(2*precision*recall/(precision+recall),3) if precision+recall else 0.,
            'cases': per_case}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--predictions', required=True, type=Path)
    ap.add_argument('--expected', default=ROOT/'review_cases.jsonl', type=Path)
    ap.add_argument('--min-precision', default=.8, type=float)
    ap.add_argument('--min-recall', default=.8, type=float)
    args = ap.parse_args()
    result = score(load_jsonl(args.expected), load_jsonl(args.predictions))
    print(json.dumps(result, indent=2))
    return 0 if result['precision'] >= args.min_precision and result['recall'] >= args.min_recall else 1

if __name__ == '__main__':
    raise SystemExit(main())
