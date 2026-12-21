# Fifteen concurrency patterns in Rust

These patterns describe coordination, synchronization, scheduling, or work distribution. Structured concurrency adds ownership and lifetime rules across all of them. Do not label a primitive a structured-concurrency equivalent simply because it is available in Rust.

| Pattern | Rust building blocks | Review obligation |
|---|---|---|
| Thread Pool | Rayon, Tokio for async tasks, dedicated worker threads | Own worker lifetime and bound submission. Tokio tasks are not one OS thread each. |
| Producer–Consumer | Bounded `mpsc`, synchronous channels | Define backpressure, sender lifetime, queue closure, drain/discard policy, and consumer failure behavior. |
| Guarded Suspension | `Condvar` plus a mutex-protected predicate; channels; correctly used `Notify` | Recheck predicates, avoid lost wakeups, and ensure cancellation or shutdown wakes waiters. |
| Barrier | `std::sync::Barrier`, `tokio::sync::Barrier` | Prove all required participants arrive. Cancellation or failure of one participant can strand others; check API cancellation guarantees. |
| Read–Write Lock | Standard or Tokio `RwLock` | Writes exclude readers as well as writers. Check lock order, upgrade assumptions, contention, and await boundaries. |
| Active Object | A task owning state and processing commands through a channel | Own the actor task, bound the mailbox, define reply failures, and drain or reject pending commands at shutdown. |
| Monitor Object | A type encapsulating state, lock, and condition checks | Keep invariants inside the type. Do not leak lock sequencing or permit reentrant deadlock. |
| Double-Checked Locking | Prefer `OnceLock`, `LazyLock`, or runtime-specific async initialization cells | Avoid hand-written unsafe publication. Check MSRV and initialization failure, retry, reentrancy, and cancellation behavior. |
| Lock Split / Striped Locking | Sharded state with per-shard locks | Define lock ordering for multi-shard operations and preserve cross-shard invariants. |
| Scheduler | Tokio/Rayon scheduling; explicit application queues for priority | Do not assume FIFO, priorities, or starvation freedom from a default scheduler. Own dispatch and stop admission before shutdown. |
| Balking | Atomic state transition, state check under lock, `try_lock`, or `try_send` when semantics fit | Check and action must be atomic relative to competitors. Distinguish rejected, already done, busy, and retryable outcomes where necessary. |
| Future / Promise | `Future`, `async`/`await`, oneshot sender/receiver | Futures do not imply spawned tasks. Own polling or spawning and specify sender drop, receiver cancellation, and side effects. |
| Work Stealing | Rayon and Tokio's multi-thread runtime | Scheduling does not bound demand or supervise children. A current-thread Tokio runtime is not a work-stealing pool. |
| Rate Limiter | Token/leaky bucket, time-aware limiter | A semaphore alone is only a concurrency limit. Define rate, burst, waiting/rejection, fairness, and cancellation behavior. |
| Leader–Follower | Explicit handoff between workers; accept-loop ownership protocol | A generic worker pool is not automatically leader–follower. Prove responsibility is handed off if the leader fails or is cancelled. |

The transcript's “bulking” refers to **balking**. Preserve the intended concept rather than reproducing the transcription error in code.

## Choosing lifecycle structure independently

- A producer–consumer pipeline can be structured when a parent owns and joins every stage, propagates failures, and closes queues in a safe order.
- An active object can be a supervised service when an application supervisor owns it and waits for shutdown; it need not belong to one request.
- A thread pool can execute either scoped work or detached work. Its scheduler alone does not determine lifecycle guarantees.
- Locks and barriers solve coordination problems; they do not prevent tasks from escaping their owners.

Do not implement all fifteen patterns. Select only the mechanisms required by the workload and its lifecycle contract.
