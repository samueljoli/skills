---
name: rust-structured-concurrency
description: "Design, implement, or review structured concurrency in Rust: task ownership, scoped threads, async child lifetimes, Tokio JoinSet, cancellation safety, failure propagation, bounded fan-out, and graceful shutdown. Use for Rust code that spawns tasks or threads, runs workers or pipelines, races futures, or manages background services. Distinguish lifecycle guarantees from synchronization and scheduling patterns."
---

# Rust Structured Concurrency

## Goal

Make concurrent work have an explicit owner, bounded lifetime, failure policy, and shutdown contract. Reduce the cognitive load of tracing background work and the hidden dependencies that make cancellation changes affect unrelated modules.

Structured concurrency concerns **task lifetimes**, not simply using locks, channels, or a thread pool. None of the fifteen patterns in the companion reference automatically provides structured concurrency.

Load `../philosophy-of-software-design/SKILL.md` for design judgments. Apply its complexity-first approach proportionally; do not introduce a framework merely to satisfy a checklist. Read `references/rust-semantics.md` before implementation or review, and `references/patterns.md` when choosing primitives or mapping the fifteen patterns. Resolve these paths relative to this skill directory.

## 1. Establish context

- Read repository instructions, Cargo manifests, lockfile, Rust toolchain/MSRV, runtime features, existing task abstractions, and relevant tests.
- Establish whether work is CPU-bound, blocking I/O, async I/O, or mixed. Do not assume Tokio.
- Locate task and thread creation, including inside dependencies or helper functions. Inspect `spawn`, `spawn_blocking`, `JoinHandle`, `JoinSet`, `scope`, channels, `select!`, timeouts, cancellation tokens, and shutdown hooks. Searches are leads, not proof.
- Identify the root supervisor, request/job scopes, and intentionally long-lived services.
- Ask only questions that materially affect correctness and cannot be answered from the code. State other assumptions explicitly.

## 2. Write the lifecycle contract

For each concurrent boundary, record:

| Question | Required evidence or decision |
|---|---|
| Owner | Which scope or supervisor owns every child, including grandchildren? |
| Completion | Who joins/reaps it, and when is completion guaranteed? |
| Failure | How are application errors, panics, and cancellation distinguished? |
| Siblings | On failure, do siblings finish, cancel, or restart? |
| Parent cancellation | What happens if the parent future is dropped at any await? |
| Shutdown | Who stops admission, requests cancellation, drains, and escalates? |
| Limits | What bounds active work, queued work, bytes, and retained results? |
| Side effects | What can be partially committed when work is cancelled? |

Classify the boundary honestly:

- **Joined scope:** Children finish before scope exit, including exceptional paths supported by the abstraction.
- **Abort-on-drop task group:** Drop requests cancellation but does not synchronously wait for termination. Weaker than a joined scope.
- **Supervised service:** Work intentionally outlives callers but belongs to a longer-lived supervisor that owns shutdown and failure handling.
- **Detached work:** No effective completion owner. Treat as a finding unless a deliberate, documented lifecycle exception is justified.

Do not claim strict lexical joining for an async abstraction that only aborts on drop. Do not call `TaskTracker`, a token, or a stored handle a complete lifecycle solution by itself.

## 3. Design or implement

For consequential decisions, compare at least two materially different approaches, usually inline concurrent futures versus spawned child tasks. Choose the smallest abstraction that absorbs the lifecycle policy.

Preferred starting points:

- Borrowing native threads: `std::thread::scope`.
- CPU parallelism: Rayon scoped work, `join`, or parallel iterators.
- Fixed async fan-out without independent scheduling: inline `join!`/`try_join!`.
- Dynamic inline concurrency: bounded streams or `FuturesUnordered` with explicit admission limits.
- Independently scheduled async children: an owned task group such as `JoinSet`, with explicit result handling and shutdown.
- Service workers: supervisor-owned tasks, cooperative cancellation, stopped admission, and an explicit wait for termination.

Centralize sibling-failure and shutdown policy at the owner. Keep runtime handles and task-management details out of callers when they do not need them. Prefer existing local abstractions; add dependencies only when their guarantees justify the cost.

Handle both `Result<T, E>` from a task and `JoinError` from joining it. Do not use `unwrap`, ignored results, or early `?` exits that bypass necessary draining in production examples. Decide whether cleanup errors supplement or replace the primary error.

Implement shutdown as an explicit protocol:

1. Stop accepting new work and prevent racing producers from registering more children.
2. Decide whether queued work drains or is discarded; close channels accordingly.
3. Signal cooperative cancellation where required. Cancellation and draining order depends on the queue policy.
4. Await children and required cleanup within the grace budget.
5. If policy allows, request abort and continue joining to observe termination.
6. If termination cannot be guaranteed, report that limit and transfer responsibility only to an explicit owner. A timeout alone does not stop work.

A synchronously dropped async parent cannot await cleanup. If asynchronous teardown must finish after parent cancellation, give it a longer-lived supervisor and provide an explicit async close/join protocol. State whether guarantees apply to explicit shutdown, ordinary drop, or process termination.

## 4. Review

Trace normal completion, child error, child panic, caller cancellation, deadline expiry, channel closure, and service shutdown. Inspect descendants, not just direct children.

Prioritize these findings:

- Dropped `JoinHandle` detaches a task; timeout wraps a spawned handle without stopping its task.
- Early returns skip cancellation or draining; abort-on-drop is described as completed shutdown.
- A token is signalled but never observed, or cleanup is cancelled before it finishes.
- A losing `select!` branch loses partial progress, a message, a queue position, or a protocol invariant.
- A semaphore is acquired inside unlimited spawned tasks, bounding execution but not task allocation.
- Queues, payload bytes, completed task results, retries, or blocking work remain unbounded.
- `TaskTracker::close()` is mistaken for stopping admission, or tracker drop is mistaken for cancellation.
- Blocking code runs on an async worker; a started blocking task is assumed abortable.
- A lock crosses an await without a demonstrated need and deadlock analysis; callbacks re-enter locked state.
- Shutdown waits on itself, retains a sender needed for channel closure, or waits for a child waiting on its parent.
- Errors or panics are silently lost; retries duplicate non-idempotent side effects.
- Spawned grandchildren escape the parent's task group.

For each finding, cite file/line or symbol, the execution path that triggers it, the violated lifecycle contract, impact, and smallest useful fix. Distinguish verified defects from plausible risks needing evidence. Load the design skill's red-flags reference for architecture review.

## 5. Verify

Run the repository's relevant formatting, compile, lint, and test commands when available. Report actual commands and results; never imply tests ran when they did not.

Add deterministic tests for applicable cases:

- Successful completion and result collection.
- Child error and panic while a sibling is waiting.
- Parent cancellation and deadline expiry while children are active.
- Cancellation during send, receive, lock acquisition, and externally visible work.
- Shutdown with a full queue and racing task admission.
- Active-work and queue bounds under overload.
- Noncooperative or blocking children and documented escalation limits.
- No owned children or permits remain after the promised join point.

Use channels, barriers, explicit acknowledgements, drop guards, and counters to control interleavings. Avoid sleep-based correctness assertions. Tokio paused time tests timer behavior, not arbitrary scheduling. Use Loom for small synchronization algorithms where appropriate; it is not a proof of an entire async service.

## Output

For design/creation, provide the lifecycle contract, alternatives and tradeoff, implementation, and verification status. For review, lead with severity-ordered findings, then lifecycle gaps and tests. Keep depth proportional to the task.

Separate principle adherence from outcomes: evidence that ownership is centralized does not prove maintainability improved. State expected outcomes as pending until tested or observed.

End consequential design work by stating: what complexity was removed; what remains and who owns it; what knowledge is hidden; and what future observation would invalidate the design. Avoid scoring, blanket claims of cancellation safety, or claiming a timeout guarantees termination.
