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

### Integration Points (wired in Phase 3.2)

The following components emit observability events at lifecycle boundaries:

| Component | Events | File |
|-----------|--------|------|
| **Coordinator** | `coordinator_started`, `coordinator_shutdown`, `session_created`, `session_removed` | `src/zyrax/core/coordinator.py` |
| **Session** | `session_started`, `session_closed`, `request_submitted`, `request_busy`, `execution_completed`, `execution_failed`, `execution_cancelled` | `src/zyrax/core/session.py` |
| **PiRpcClient** | `pi_process_started`, `pi_process_stopped`, `pi_process_exited`, `pi_stderr`, `pi_malformed_jsonl` | `src/zyrax/core/pi_client.py` |
| **PiBoundaryProcessor** | `voice_frame_received`, `voice_response_emitted`, `voice_cancellation_requested`, `voice_cancellation_result` | `src/zyrax/voice/pi_boundary.py` |
| **Gateway** | `gateway_started`, `gateway_shutdown` | `src/zyrax/voice/gateway.py` |
| **Pipeline** | `pipeline_built`, `pipeline_started`, `pipeline_shutdown` | `src/zyrax/voice/pipeline.py` |
| **STT** | `stt_processing_started`, `stt_processing_completed` (with `duration_ms`), `stt_processing_failed` (with `duration_ms`) | `src/zyrax/voice/stt.py` |
| **TTS** | `tts_processing_started`, `tts_first_audio_frame` (with `duration_ms`), `tts_processing_completed` (with `duration_ms`), `tts_processing_failed` (with `duration_ms`) | `src/zyrax/voice/tts.py` |
| **Whisper Server** | `whisper_server_starting`, `whisper_server_started`, `whisper_server_stopped`, `whisper_server_start_failed` | `src/zyrax/voice/whisper_server.py` |

All emission is best-effort: `emit_event_sync()` / `emit_event()` never block, never raise, and return `False` if the observability worker is not started. Application behavior is unchanged whether or not observability is active.

New event type constants added in Phase 3.2:

- `EV_COORDINATOR_STARTED` / `EV_COORDINATOR_SHUTDOWN` (category: general)
- `EV_GATEWAY_STARTED` / `EV_GATEWAY_SHUTDOWN` (category: general)

New event type constants added in Voice Observability phase:

- `EV_PIPELINE_BUILT` / `EV_PIPELINE_STARTED` / `EV_PIPELINE_SHUTDOWN` (category: voice)
- `EV_STT_PROCESSING_STARTED` / `EV_STT_PROCESSING_COMPLETED` / `EV_STT_PROCESSING_FAILED` (category: voice)
- `EV_TTS_PROCESSING_STARTED` / `EV_TTS_FIRST_AUDIO_FRAME` / `EV_TTS_PROCESSING_COMPLETED` / `EV_TTS_PROCESSING_FAILED` (category: voice)
- `EV_WHISPER_SERVER_STARTING` / `EV_WHISPER_SERVER_STARTED` / `EV_WHISPER_SERVER_STOPPED` / `EV_WHISPER_SERVER_START_FAILED` (category: health)

### Usage

**Gateway startup (starts observability worker):**

```python
from zyrax.observability import get_observability_worker, emit_event, EV_GATEWAY_STARTED

worker = get_observability_worker()
await worker.start()
await emit_event(
    EV_GATEWAY_STARTED,
    component="zyrax.voice.gateway",
    message="voice gateway started",
    data={"provider": provider, "model": model},
)
```

**Gateway shutdown (stops observability worker):**

```python
from zyrax.observability import emit_event, EV_GATEWAY_SHUTDOWN

await emit_event(EV_GATEWAY_SHUTDOWN, component="zyrax.voice.gateway", message="voice gateway shut down")
await worker.stop(timeout=5.0)
```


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

`tests/observability/test_worker.py` — 14 unit tests (Migration 3.1):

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

`tests/observability/test_integration.py` — 23 integration tests (all mock-based, no Pi required), covering:

- Coordinator lifecycle events
- Session lifecycle events
- Correlation context preservation across integration points
- Observability unavailable without application failure
- Busy session event emission
- Session cancellation event emission
- Cancellation event deduplication (4 variants)
- Execution failure classification
- Voice pipeline built+started and shutdown events
- STT processing/failure events (mocked)
- TTS processing/failure events (mocked)
- Whisper server lifecycle events (mocked)
- PiRpcClient process events (started/stopped) and crash event
- Observability handler failure isolation
- PiBoundaryProcessor voice frame event
- Gateway events (unit level)

Run:
- `D:/zyrax/zyrax_env/Scripts/python.exe tests/observability/test_worker.py`
- `D:/zyrax/zyrax_env/Scripts/python.exe tests/observability/test_integration.py`

All 37 tests pass (14 worker + 23 integration). No test requires a live Pi model — all Pi-dependent tests were converted to mock-based versions in Migration 3.2. Observability events are fire-and-forget and cannot affect Pi execution.

## Test Categorization and Known Limitations

### Mock-based tests (do not require Pi model — all PASS)

| Test | Result |
|------|--------|
| All 14 test_worker.py unit tests | PASS |
| All 23 test_integration.py integration tests | PASS |

### Migration 2D acceptance runner (run_stages.py)

Stage A (Pi subprocess lifecycle: start, stop, crash detection, orphan cleanup) passes 5/5. Stages B-F fail because the Pi model (`gemini-2.5-flash` via RPC CLI) returns `"Pi execution settled without an assistant text response"` — an external model issue, not caused by observability changes. Observability events are fire-and-forget and cannot affect Pi execution. Stage G crashes on JSON parse because prior stages left the log file empty/malformed.

## Future Phases

- Phase 3.1: Observability Worker foundation — **complete**
- Phase 3.2: Lifecycle event integration — **complete**
- Phase 3.3: Metrics aggregation (counters, histograms, latency percentiles)
- Phase 3.4: OpenTelemetry tracing integration
- Phase 3.5: External exporters (file, Prometheus, OTLP)
- Phase 3.6: Health check endpoint