---
name: cli-guidelines
description: Design, implement, or improve command-line interfaces using targeted retrieval from the official Command Line Interface Guidelines. Use for CLI flags, help, errors, stdout/stderr, interactive prompts, destructive operations, configuration, output, and CLI UX; optionally request a separate comprehensive CLI review.
---

# CLI Guidelines — retrieval-first

**Default: search, don't read every guideline section.** This skill only applies to CLI-facing behavior, not every code change. Its source is the [Command Line Interface Guidelines](https://clig.dev/) (CC BY-SA 4.0).

## Setup / missing index

The skill folder is the directory containing this `SKILL.md`. Run once (explicitly fetches upstream):

```sh
python3 "<skill-dir>/scripts/cli_guidelines.py" sync
```

If network access is restricted, tell the user how to sync locally; never fabricate quoted guidance. Do not re-sync on each task; the index is offline until an explicit update.

## Task-time retrieval protocol

1. Identify 1–2 CLI concerns directly implicated by the code/task. **Skip this skill** for unrelated backend/domain-only work.
2. Search in a **bounded output** (`--limit 3 --max-chars 3000` by default):

   ```sh
   python3 "<skill-dir>/scripts/cli_guidelines.py" search "stdout stderr logging when piped" --topic output --limit 3 --max-chars 2500
   ```

3. Read **one exact rule** only when the excerpt is ambiguous:

   ```sh
   python3 "<skill-dir>/scripts/cli_guidelines.py" get "<result-id>"
   ```

   Or list anchors with `sections`, then `get output` to read a whole section when necessary. Search again with a narrower query rather than bulk-loading every section.
4. Apply the relevant recommendations in context. Cite upstream anchors (`https://clig.dev/#<anchor>`). Note legitimate trade-offs. Do not portray recommendations as universally mandatory.
5. Never dump every guideline section into the main agent context. A `full` command (all guideline sections, omitting foreword) is **reserved for the dedicated reviewer**.

## Independent audit mode

When the user requests a CLI audit, release review, or explicitly asks for full guideline coverage, delegate to **a separate agent** using `<skill-dir>/agents/reviewer.md`. This is distinct from retrieval mode:

- Pass changed CLI files/diff, repo path, and tests, not the main agent's full conversation.
- The reviewer loads `python3 "<skill-dir>/scripts/cli_guidelines.py" full` into **its own context**, scans the in-scope CLI paths, and returns only prioritized evidence-backed findings, source anchors, and gaps.
- Run **once per cohesive change/release**, not after every edit. If no agent delegation is supported, say so and use the reviewer instructions in a separate supported session; don't claim independent context isolation.
- Read the reviewer report (not its full source material) back into the main context.

## Cost and rigor

Keep lookup output within the per-task character budget. Escalate from a rule to a section only when needed; escalate to the comprehensive review for a release or cross-cutting CLI change. Full-source reviews spend **more total tokens** but isolate that spend from the primary agent. A failed retrieval is not proof that a guideline does not exist.

Run evals after changing retrieval behavior or prompts: `python3 <skill-dir>/evals/run_retrieval.py` (offline fixture) and `python3 <skill-dir>/evals/run_retrieval.py --real` (after sync). Review-quality rubrics are in `evals/AGENT_EVAL.md`.
