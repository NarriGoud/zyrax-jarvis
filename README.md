# ZYRAX

ZYRAX is a voice-first assistant built on the Pipecat framework, with the Pi Coding Agent
(`@earendil-works/pi-coding-agent`) as its sole agent runtime.

## Project layout

```
src/zyrax/
  voice/        Pipecat voice gateway (STT -> agent -> TTS). Unchanged by Migration 2A.
  utils/
    logger.py          Centralized Loguru config + non-blocking log handoff.
    logging_worker.py  Bounded-queue background worker writing structured JSONL.
.pi/
  settings.json Project-level Pi settings (default provider/model placeholders).
  SYSTEM.md     Project system prompt.
  mcp.json      Project MCP server declarations (no secrets).
package.json    @earendil-works/pi-coding-agent@1.8.0 (Node.js >= 22.19.0).
requirements.txt Python voice-gateway dependencies.
```

## Pi Coding Agent (Migration 2A)

Pi is the sole agent runtime. ZYRAX Core (deferred) will spawn Pi as a child process in
RPC mode (`pi --mode rpc --no-session`) and drive it over JSONL stdin/stdout. Pi owns all
agent reasoning, tool selection/execution, MCP, and model management. No second reasoning
loop, tool selector, MCP registry, or model manager is implemented alongside Pi.

### Prerequisites

- Node.js >= 22.19.0 (Pi engine requirement)
- Python 3.12.2 + the packages in `requirements.txt` (voice gateway)

### Install

```powershell
# In D:\zyrax
npm install
```

This installs `@earendil-works/pi-coding-agent@1.8.0` into `node_modules/`. The CLI is
available at `node_modules/.bin/pi.cmd`.

Verify:
```powershell
node_modules/.bin/pi.cmd --version   # -> 1.8.0
node_modules/.bin/pi.cmd --mode rpc --no-session --help
```

### Provider / API key (never commit secrets)

Pi needs a cloud model provider and API key. Configure these per-machine, never in git:

- User-level settings: `~/.pi/agent/settings.json` (`defaultProvider`, `defaultModel`)
- Credentials: `~/.pi/agent/auth.json` (or environment variables such as
  `GOOGLE_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, ...)
- Project-level provider/model: `.pi/settings.json` (`defaultProvider`, `defaultModel`)
  — currently placeholders; set these once a provider is selected.

API keys must never be written to `.pi/`, `logs/`, or any project file. The logging
worker redacts known secret patterns before any output.

### Environment variables

| Variable | Purpose |
|---|---|
| `PI_CODING_AGENT_DIR` | Relocate Pi config dir (default `~/.pi/agent`) |
| `PI_CODING_AGENT_SESSION_DIR` | Relocate Pi session storage |
| `PI_OFFLINE=1` | Disable network calls to pi.dev (air-gapped / offline) |

### RPC session model

One `pi --mode rpc --no-session` subprocess **per session** is the selected process model.
A live test confirmed that a single subprocess *can* multiplex independent sessions
(`new_session` + `switch_session` by `sessionId` work, `messageCount` resets per session),
but per-session subprocesses give maximal isolation for the per-conversation voice-gateway
semantics and avoid any shared failure domain.

### Verified capabilities (Migration 2A)

- Genuine cloud model response + streaming (`message_update` / `text_delta`)
- Built-in tool execution (read tool invoked for file reads)
- Multi-step agent tasks (multiple sequential tool calls)
- Session independence + `switch_session` by `sessionId`
- Cancellation (`abort`) returns process to idle (`isStreaming: false`)
- Provider/model error surfaced in event stream; recovery via `set_model`
- Asynchronous logging: non-blocking, structured JSONL, secret redaction, failure
  isolation, graceful shutdown (queue drain + flush)

### Deferred (out of scope for Migration 2A)

- ZYRAX Core integration (`src/zyrax/core/`, `src/zyrax/integrations/pi/`)
- Modifications to `src/zyrax/voice/` (Pipecat voice gateway)
- Observability/telemetry worker, MLflow
- Frontend
- Local LLM (llama.cpp)
- Wake-word detection
- Typed-input interface
- Any second agent runtime alongside Pi

## Phase 6: Frontend Integration

Completed React frontend integration with the FastAPI gateway (`http://127.0.0.1:8787`) and Pi Agent Runtime:

- Connected React frontend (`frontend/src/App.jsx`, `frontend/src/hooks/usePiAgentRuntime.js`) to FastAPI gateway.
- Integrated backend health checks (`GET /health`) and session synchronization (`GET /sessions`).
- Integrated session creation (`POST /sessions`), listing, switching, and deletion (`DELETE /sessions/{session_id}`).
- Integrated real Pi prompt execution through SSE (`POST /api/agent/run`).
- Integrated incremental text streaming (`text_delta`) and tool execution event rendering (`tool_call`).
- Integrated active request cancellation (`POST /api/agent/abort`).
- Fixed Promise propagation in `runAgentTurn()` so `Composer` maintains its `isSubmitting` state throughout streaming.

## Phase 6.1: Live Browser Verification

Live browser testing was performed against the actual FastAPI gateway (`127.0.0.1:8787`) and Pi runtime. Production build (`vite build`) passed in Phase 6.1.1; Phase 6.1.2 required no code modifications.

| Test | Result |
|---|---|
| Backend connection | PASS |
| Session creation/listing/deletion | PASS |
| Real Gemini prompt execution | PASS |
| Incremental text streaming | PASS |
| Composer recovery | PASS |
| Active cancellation | PASS |
| Session recovery after cancellation | PASS |
| Tool execution event rendering | PASS |
| Session isolation | PASS |
| Backend disconnect/reconnect | PASS |
| Browser console errors | 0 |
| Thinking event rendering | NOT TESTED |

Note: Thinking events were not verified because the configured Gemini model did not emit `thinking_delta` during testing.

## Git

`node_modules/`, `.pi/auth.json`, `.pi/sessions/`, `logs/`, `zyrax_env/`, and
`assets/*` are git-ignored. Only source, `package.json`, `.pi/{settings.json,SYSTEM.md,mcp.json}`,
and `requirements.txt` are committed.


## Docker & Sandbox Deployment (JEE)

### Build Image
```bash
docker build -t zyrax:v1 .
```

### Run Container
```bash
docker run -d --name zyrax \
  -p 8787:8787 \
  -e GEMINI_API_KEY="your-key" \
  -v zyrax_data:/app/data \
  zyrax:v1
```

### Verify Readiness
```bash
curl -f http://127.0.0.1:8787/health
```
- UI is served at `http://127.0.0.1:8787/`.
- Persistent data (`sessions.json`, `pi_sessions/`, `uploads/`, `memory.json`, `settings.json`) is stored in `/app/data`.
- Voice I/O (Whisper/Piper) is optional and not required for headless container startup.
