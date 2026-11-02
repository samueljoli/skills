# Agent evaluation protocol

This eval suite has **three separate targets**. Do not conflate a successful parser test with a successful AI review.

## 1. Retrieval correctness (automated)

`python3 evals/run_retrieval.py` runs stable, synthetic cases offline; `--real` runs those cases against the downloaded *actual* upstream content. Both report:

- Recall@3: fraction of queries returning the expected **section anchor** among three selected excerpts (a coarse measure, not rule-level semantic relevance).
- Strict context-character ceiling and mean retrieved chars.
- Retrieval/all-guidelines character ratio (an unbilled **proxy** for prompt size, not a token measurement).
- SHA-256 hash of source for reproducibility.

After changes, extend `evals/retrieval_cases.json` with hard natural-language scenarios, ambiguous queries, and negative queries. Include rule-level annotations before claiming high retrieval quality; section hit alone can hide wrong-rule retrieval.

## 2. Code review fidelity (agent-dependent)

The six examples in `evals/review_cases.jsonl` include bugs and intentional negatives. For each case:

1. Provide `source`, `path`, and the synced complete Guidelines section to an **isolated reviewer agent**, with the canonical `agents/reviewer.md` as its system/task instructions.
2. In eval mode, **override the normal Markdown report** and require exactly one JSONL object:

   ```json
   {"case_id":"stdout-contamination","findings":[{"rule":"the-basics","file":"cli.py","line":4,"severity":"P1"}]}
   ```

   `rule` must be the upstream **section anchor**, not an invented guideline ID. No findings for unknown/compliant cases. Do not show the agent the `expected` field or the example predictions file; extract and pass only `case_id`, `language`, `path`, `source`.
3. Score output using `python3 evals/score_reviews.py --predictions /path/to/agent-output.jsonl`.
4. Report precision, recall, F1, false positives on compliant/uncertain cases, evidence validity, and each agent model/version/prompt and source SHA.

`example_predictions.jsonl` is an intentionally perfect fake for **testing the scorer only**. It is not evidence that any model achieved those results. The fixture code is illustrative and not a production test harness. A defensible benchmark should grow to multiple CLI languages, shell-level executions with TTY/non-TTY, and human-validated ambiguous cases.

## 3. Actual token efficiency (needs a model runner)

Compare three A/B architectures on **identical tasks**, same model, same input files, same quality threshold:

| Variant | Main agent | Reviewer |
|---|---|---|
| A — full inline | all guideline sections loaded for every CLI edit | none |
| B — retrieval only | bounded `search` and optional `get` | none |
| C — hybrid | same retrieval as B | full-guideline isolated reviewer **once per milestone** |

Collect using your agent runner's usage logs (do **not** substitute `len(text)/4` as fact):

- main-agent input tokens, output tokens, cache reads/writes
- subagent input/output tokens, including all full source reads
- tool output tokens, reviewer frequency, total execution cost, wall time
- task accuracy (unit/integration tests, rubric-based review correctness)
- misses (important guideline not retrieved), false-positive findings, human repair effort

Useful derived measurements:

`overall_tokens = sum(main input+output) + sum(reviewer input+output)` (report cache accounting separately)

`cost_per_correct_task = total dollar spend / number of tasks that meet the quality bar`

`review_amortized_tokens_per_task = reviewer_tokens_per_milestone / tasks_per_milestone`

**Hypotheses, not results:** B should usually reduce main prompt footprint versus A. C protects main context but may spend more overall tokens than B; its value depends on the incremental defects found per review. The prompts/data here do not include a live agent executor, so no LLM accuracy or token-saving claims have been measured.

## Release gates

- Unit tests pass and source/index hash matches.
- Synthetic retrieval Recall@3 ≥ 0.90 and observed context respects requested cap.
- Real upstream retrieval Recall@3 ≥ 0.70 initially (tighten after measuring/revising the test set).
- Agent review precision and recall ≥ 0.80 on held-out cases (when actually run); zero unsupported P0/P1 findings.
- No full-source command in a normal development-agent run; no hidden network calls or unapproved destructive testing.
