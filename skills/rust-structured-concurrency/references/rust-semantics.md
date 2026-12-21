# Rust concurrency semantics

Verify API behavior against the project's pinned versions and enabled features. These are semantic guardrails, not a mandate to use Tokio.

## Threads and CPU work

- `std::thread::scope` automatically joins scoped threads before returning. Scoped threads can borrow non-`'static` data that outlives the scope. An unhandled panic from an automatically joined child makes the scope panic. It does not automatically cancel siblings.
- Dropping a regular `std::thread::JoinHandle` detaches its thread. Rust has no general safe forced thread cancellation.
- Rayon scopes and fork/join operations provide completion boundaries for CPU work. Work stealing is a scheduling strategy, not a cancellation contract.
- Started Tokio `spawn_blocking` work cannot be aborted. Cancellation before it starts may prevent execution. Running work needs cooperative stop checks or isolation if hard termination is required.
- Async deadlines are cooperative: code that does not yield can prevent a timer from being observed promptly.

## Inline futures versus spawned tasks

- A Rust future is not inherently an independently running task. Async function bodies run when polled. Construction of other futures can still have side effects.
- Inline `tokio::join!` polls branches within the same task and waits for all; it provides concurrency, not multi-core parallel execution of those branches.
- `tokio::try_join!` returns on the first error, dropping remaining inline futures. Dropping a future does not undo completed external side effects.
- Joining spawned handles is different: dropping the remaining handles detaches their tasks rather than cancelling them.
- `FuturesUnordered` manages futures, not automatically spawned tasks. Dropping a collection of handles detaches the underlying tasks; dropping a collection of inline operations drops those operations. Limit admission explicitly.
- A concurrency-limited stream is bounded only with respect to what it actually limits; its source, payloads, spawned descendants, and downstream queues may still be unbounded.

## Tokio task ownership

- Dropping a `JoinHandle` detaches its task.
- `JoinHandle::abort` requests cancellation. Await the handle to observe completion. A task may already have completed; abort is not a guarantee of rollback.
- Dropping `JoinSet` aborts tracked tasks but cannot await their termination. It is not equivalent to a synchronous thread scope.
- `JoinSet::abort_all` requests cancellation without removing tasks. Drain `join_next` until empty to observe termination.
- `JoinSet::shutdown` aborts and drains but ignores task panics during shutdown. Use an explicit drain when failures need recording.
- Continuously reap completed tasks: a `JoinSet` retains results until collected.
- `JoinSet` only tracks registered children. A child can still spawn detached descendants.
- A normal task returning `Result<T, E>` produces a nested join result: `Result<Result<T, E>, JoinError>`. Handle application failure separately from panic and task cancellation.

## Cooperative cancellation and service tracking

- `CancellationToken` signals intent; tasks must observe it and implement an appropriate stop protocol.
- Cloned tokens share cancellation state. A child token receives parent cancellation, but cancelling a child token does not cancel its parent.
- Cancellation is not rollback, nor proof of termination or cleanup completion.
- `TaskTracker` tracks lifetimes but does not collect results as a `JoinSet` does. Arrange error and panic reporting separately.
- Tracker `wait()` completes when it is both closed and empty. `close()` does not prohibit spawning new tasks. Admission control needs a separate protocol.
- Dropping a tracker does not abort tracked tasks.
- Preserve an explicit escalation capability if service policy requires aborting tracked tasks; a tracker and token alone do not provide it.

## Races, timeouts, and cancellation safety

For every `select!` and timeout, identify exactly which future is dropped and what work it owns.

- Losing locally owned inline futures are dropped. Borrowed or externally stored futures can remain alive; inspect ownership rather than assuming all losing operations stop.
- A timeout around an owned spawned handle drops that handle on expiry, detaching the task. Retain the handle when cancellation and joining are required.
- Tokio documents cancel-safe receive operations such as `mpsc::Receiver::recv`; use exact version-specific guarantees.
- Tokio `mpsc::Sender::send` in a losing branch does not send the message, but the moved message is dropped. Reserve capacity first when the application needs to retain ownership until admission.
- Operations such as `read_exact` and `write_all` can make partial progress before cancellation. Preserve progress explicitly or use a protocol that tolerates interruption.
- Fair lock/semaphore acquisition may lose its queue position when cancelled and retried. Repeated races can produce starvation even without data corruption.
- `Notify` is not a durable queue of events. Check the state predicate and documented registration protocol to avoid lost wakeups.
- `Drop` cannot await asynchronous cleanup. Explicit async shutdown needs an owner that survives long enough to finish it.

## Bounds and synchronization

A semaphore limits simultaneous permit holders, not operations per second. A real rate limit needs a time-based policy, such as a token bucket.

Acquire capacity before spawning, or use a bounded dispatcher. Also account for producers waiting to acquire capacity: unbounded upstream request tasks can still consume memory. Track limits on queue length, payload size, running work, retries, and uncollected results separately.

A synchronous mutex may be appropriate for short non-awaiting critical sections. An async mutex permits awaiting while locked, but does not eliminate deadlocks or contention. Prefer explicit ownership and shorter critical sections where they preserve the required invariant.

## Primary references

- [Scoped threads](https://doc.rust-lang.org/std/thread/fn.scope.html)
- [Rayon scope](https://docs.rs/rayon/latest/rayon/fn.scope.html)
- [Tokio JoinHandle](https://docs.rs/tokio/latest/tokio/task/struct.JoinHandle.html)
- [Tokio JoinSet](https://docs.rs/tokio/latest/tokio/task/struct.JoinSet.html)
- [Tokio select and cancellation safety](https://docs.rs/tokio/latest/tokio/macro.select.html)
- [Tokio join](https://docs.rs/tokio/latest/tokio/macro.join.html)
- [Tokio try_join](https://docs.rs/tokio/latest/tokio/macro.try_join.html)
- [Tokio spawn_blocking](https://docs.rs/tokio/latest/tokio/task/fn.spawn_blocking.html)
- [CancellationToken](https://docs.rs/tokio-util/latest/tokio_util/sync/struct.CancellationToken.html)
- [TaskTracker](https://docs.rs/tokio-util/latest/tokio_util/task/task_tracker/struct.TaskTracker.html)
- [Graceful shutdown](https://tokio.rs/tokio/topics/shutdown)
- [Loom](https://docs.rs/loom/latest/loom/)
