# ZYRAX Observability Architecture

## Overview

ZYRAX has two independent, non-overlapping infrastructure workers:

| Worker | Responsibility | Module |
|--------|---------------|--------|
| **Logging Worker** | Structured text log messages (JSONL), secret redaction, bounded queue | `src/zyrax/utils/logger.py`, `src/zyrax/utils/logging_worker.py` |
| **Observability Worker** | Structured runtime events, metrics, tracing context, lifecycle history | `src/zyrax/observability/` |

**They are not merged.** Logging records what happened (text + optional data); observability records structured runtime events for metrics, tracing, and future exporters.

## Observability Worker

### Location

`src/zyrax/observability/`

- `events.py` — `ObservabilityEvent` class, schema version, event type/category constants
- `worker.py` — `ObservabilityWorker` class (bounded queue, background processor)
- `interface.py` — singleton accessor, `emit_event_sync()`, `emit_event()`, category shortcuts
- `__init__.py` — package exports

### Event Schema

Every event is a structured record:

```json
{
  "schema_version": 1,
  "timestamp": "2026-12-10T23:44:33.737+00:00",
  "event_type": "session_created",
  "component": "zyrax.core.coordinator",
  "session_id": "session-abc123",
  "request_id": null,
  "execution_id": null,
  "trace_id": "trace-e0532d03c7134ac9",
  "category": "session",
  "level": "INFO",
  "message": "session created",
  "data": { "provider": "google", "model": "gemini-2.5-flash" }
}
```

Correlation fields (`session_id`, `request_id`, `execution_id`, `trace_id`) enable end-to-end tracing across the voice pipeline, Pi RPC session, and agent execution lifecycle.

### Design Principles

1. **Non-blocking emission**: `emit()` uses `put_nowait` with a drop-oldest overflow policy. Callers never block on observability.
2. **Asynchronous processing**: A background `asyncio` task drains the queue and processes events.
3. **Failure isolation**: Every event is wrapped in `try/except`. Worker or handler errors never propagate to callers and cannot interrupt voice processing or agent execution.
4. **Graceful shutdown**: `stop()` enqueues a sentinel, drains remaining events, then joins the background task.
5. **Thread-safe sync emission**: `emit_sync()` schedules events on the worker's event loop from non-async threads (e.g. Pi RPC stdout/stderr reader threads) via `asyncio.run_coroutine_threadsafe`.
6. **No external dependencies**: Uses only Python stdlib (`asyncio`, `threading`, `uuid`, `datetime`). No database, no exporter, no dashboard.

### Overflow Policy

- Queue is bounded (`maxsize`, default 10,000).
- When full, the oldest event is removed to make room for the newest (`overflow_count` incremented).
- If still full, the new event is dropped (`dropped_count` incremented).
- Stats are available via `worker.stats()`.

### Usage

**Application startup:**

```python
from zyrax.observability import get_observability_worker

worker = get_observability_worker()
await worker.start()
```

**Application shutdown:**

```python
await worker.stop(timeout=5.0)
```

**Emit from async context (voice pipeline, gateway):**

```python
from zyrax.observability import emit_event

await emit_event(
    event_type="request_submitted",
    component="zyrax.core.session",
    session_id=session.session_id,
    request_id=request_id,
    execution_id=execution_id,
    category="request",
    message="request submitted",
    data={"input_channel": "voice", "prompt_length": 42},
)
```

**Emit from sync context (Pi RPC reader threads):**

```python
from zyrax.observability import emit_event_sync

emit_event_sync(
    event_type="pi_process_started",
    component="zyrax.core.pi_client",
    session_id=client.session_id,
    category="pi",
    message="Pi RPC started",
    data={"pid": 12345},
)
```

**Category shortcuts:**

```python
from zyrax.observability import emit_session_event, emit_request_event, emit_execution_event

emit_session_event("session_created", "zyrax.core.coordinator", session_id=sid)
emit_request_event("request_submitted", "zyrax.core.session", session_id=sid, request_id=rid)
emit_execution_event("execution_completed", "zyrax.core.session", session_id=sid, request_id=rid, execution_id=eid)
```

**Register a handler callback:**

```python
worker.set_handler(my_event_handler)
```

Handler can be sync or async. Failures in the handler are isolated.

### Integration Points (not yet wired in Phase 1)

The following components are the intended emission points. Phase 1 implements the worker and interface only; wiring these is a future step:

- `src/zyrax/core/coordinator.py` — `session_created`, `session_removed`
- `src/zyrax/core/session.py` — `session_started`, `session_closed`, `request_submitted`, `execution_completed`, `execution_failed`, `cancellation_requested`
- `src/zyrax/core/pi_client.py` — `pi_process_started`, `pi_process_stopped`, `pi_process_exited`, `pi_stderr`, `pi_malformed_jsonl`
- `src/zyrax/voice/pi_boundary.py` — `voice_frame_received`, `voice_cancellation_requested`, `voice_cancellation_result`
- `src/zyrax/voice/gateway.py` — `gateway_starting`, `gateway_shutting_down`

None of these files are modified in Phase 1.

## Relationship to Logging Worker

| Aspect | Logging Worker | Observability Worker |
|--------|---------------|---------------------|
| Output | JSONL text log file | In-memory events + handler callback |
| Purpose | Audit trail, debugging, secret-safe logs | Metrics, tracing, runtime telemetry |
| Queue | `queue.Queue` (threading) | `asyncio.Queue` (async) |
| Overflow | Drop-oldest | Drop-oldest |
| Failure isolation | Worker errors to stderr | Errors swallowed, never propagate |
| Dependencies | loguru | stdlib only |

They operate independently. The Logging Worker is unchanged by this migration.

## Tests

`tests/observability/test_worker.py` — 14 tests covering:

1. Worker start/stop
2. Async event emission
3. Sync emission from non-async thread
4. Independent event processing
5. Queue overflow (drop-oldest)
6. Failure isolation (handler errors don't crash worker)
7. Correlation context preservation
8. `emit_event_sync` interface
9. Category shortcuts (session/request/execution)
10. Auto-generated trace_id
11. Stats tracking
12. `emit_sync` when worker not started

Run: `D:/zyrax/zyrax_env/Scripts/python.exe tests/observability/test_worker.py`

## Future Phases

- Phase 3.2: Wire emission points into Coordinator, Session, PiRpcClient, PiBoundaryProcessor
- Phase 3.3: Metrics aggregation (counters, histograms, latency percentiles)
- Phase 3.4: OpenTelemetry tracing integration
- Phase 3.5: External exporters (file, Prometheus, OTLP)
- Phase 3.6: Health check endpoint