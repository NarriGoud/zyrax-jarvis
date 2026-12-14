# ZYRAX Jarvis (V1.0.0)

**ZYRAX Jarvis** is a local-first AI agent workspace built around the **Pi Agent Runtime** (`@earendil-works/pi-coding-agent`), exposed through a **FastAPI** gateway and a **React + Vite** web interface.

---

## Overview & Key Capabilities

- **Pi-Native Agent Execution:** Pi Agent Runtime is the sole agent runtime, owning reasoning, tool execution, model/provider management, MCP servers, skills, extensions, and native `.jsonl` session history.
- **Persistent Sessions:** Conversations survive backend restarts via `SessionRegistryStore` (`data/sessions.json`) and Pi's native session files (`data/pi_sessions/`).
- **Context & Memory:** Long-term memory powered by the migrated **Memory MCP** server (`src/zyrax/mcp/memory/server.py`) with cross-platform file locking (`msvcrt` on Windows, `fcntl.flock` on Linux/POSIX) and a real-data Context & Memory UI.
- **File Attachments:** Chunked streaming uploads (`POST /api/attachments/upload`) supporting images (PNG, JPEG, WebP via Pi `ImageContent`), text/source-code files, and PDF text extraction (`pypdf`), with session-scoped storage (`data/uploads/{session_id}/`).
- **Composer & Chat UX:** Multi-line auto-resizing composer, Edit Message, Copy Response, smart auto-scrolling with floating scroll-to-bottom button, collapsible Chain of Thought & bounded tool output cards, Composer Agent Selector, and enforced Approval Modes (`ask`, `edits`, `full`) via `.pi/extensions/zyrax-approval.js`.
- **Browser Preview & Playwright MCP:** `BrowserMonitor` (`src/zyrax/browser/monitor.py`) streams Chromium CDP (`:9222`) screencast frames over `/ws/browser` while Playwright MCP (`@playwright/mcp@0.0.86`) attaches to the same browser instance.

---

## Architecture Overview

| Component | Role |
|---|---|
| **Pi Agent Runtime** | Sole agent runtime: LLM calls, tools, MCP, skills, extensions, and native session history. |
| **FastAPI (`src/zyrax/api/`)** | Thin HTTP/SSE/WebSocket gateway for sessions, agent runs, approvals, attachments, memory, settings, and browser streaming. |
| **React + Vite (`frontend/`)** | Web UI with runtime configuration (`window.__ZYRAX_CONFIG__` via `frontend/src/config/runtime.js`). |
| **Pipecat (`src/zyrax/voice/`)** | Separate, optional local voice I/O pipeline (`Whisper STT` + `Piper TTS`), not an agent runtime. |

---

## Technology Stack

- **Backend:** Python 3.12, FastAPI, Uvicorn, Pydantic, `pypdf`, `mcp`, `websocket-client`, `websockets`, `loguru`
- **Agent Runtime:** Node.js 22 (`>=22.19.0`), `@earendil-works/pi-coding-agent@1.8.0`, `@playwright/mcp@0.0.86`
- **Frontend:** React 19, Vite 8, Tailwind CSS 4, `marked`, `lucide-react`
- **Voice (Optional):** `pipecat-ai`, `piper-tts`, `onnxruntime`, `sounddevice`, `soundfile`

---

## Project Structure

```text
zyrax/
├── .pi/                        # Pi config (mcp.json, settings.json, SYSTEM.md, extensions/)
├── data/                       # Runtime data (settings.json tracked; sessions/memory/uploads ignored)
├── deployment/
│   └── backend/Dockerfile      # Dedicated lean backend Docker image (zyrax-backend:1.0.0)
├── frontend/                   # React + Vite frontend
├── src/zyrax/
│   ├── api/                    # FastAPI app and routers
│   ├── browser/                # BrowserMonitor (CDP screencast)
│   ├── config/                 # AppSettingsStore
│   ├── core/                   # Coordinator, Session, PiRpcClient, SessionRegistryStore
│   ├── mcp/memory/             # Memory MCP server
│   └── voice/                  # Optional Pipecat voice gateway
├── tests/                      # Backend unit and integration tests
├── .env.example                # Environment variable template
├── requirements.txt            # Standard local laptop installation contract
├── requirements-backend.txt    # Backend Docker image dependencies
└── requirements-voice.txt      # Voice environment dependencies
```

---

## Prerequisites

- **Python:** 3.12+
- **Node.js:** 22.19.0+ and npm
- **At least one LLM provider key** (`GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, or `OPENAI_API_KEY`)

---

## Local Installation & Setup

### 1. Python Environment
```powershell
python -m venv zyrax_env
.\zyrax_env\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Node.js Dependencies
```powershell
npm ci
```

### 3. Configuration
Copy `.env.example` to `.env` and configure your provider API key(s):
- `GEMINI_API_KEY` / `ANTHROPIC_API_KEY` / `OPENAI_API_KEY`
- `ZYRAX_PORT` (default `8787`)
- `ZYRAX_CDP_PORT` (default `9222`)
- `ZYRAX_MEMORY_FILE` (optional override for `data/memory.json`)

---

## Running Backend & Frontend Locally

```powershell
# Terminal 1: FastAPI backend
$env:PYTHONPATH = "D:\zyrax\src"
.\zyrax_env\Scripts\python.exe -m uvicorn zyrax.api.app:app --host 127.0.0.1 --port 8787

# Terminal 2: Vite dev server
cd frontend
..\node_modules\.bin\vite.cmd
```

---

## Docker Deployment (Backend Only)

A dedicated lean backend image is defined in `deployment/backend/Dockerfile` using `requirements-backend.txt`:

```bash
docker build -f deployment/backend/Dockerfile -t zyrax-backend:1.0.0 .

docker run -d --name zyrax-backend \
  -p 8787:8787 \
  -e GEMINI_API_KEY="your-key" \
  -v zyrax_data:/app/data \
  zyrax-backend:1.0.0

curl -f http://127.0.0.1:8787/health
```

- Persistent data (`sessions.json`, `pi_sessions/`, `uploads/`, `memory.json`, `settings.json`) is stored under `/app/data`.

---

## API Overview

- `GET /health` — Backend and Pi runtime readiness
- `GET /sessions`, `POST /sessions`, `POST /sessions/{id}/resume`, `DELETE /sessions/{id}` — Persistent session lifecycle
- `POST /api/agent/run`, `POST /api/agent/abort`, `POST /api/agent/approve` — SSE agent execution, abort, and tool approval
- `POST /api/attachments/upload`, `GET /api/attachments/{session_id}/{attachment_id}` — Validated attachment upload & retrieval
- `GET /api/memory`, `GET /api/memory/search`, `GET /api/memory/stats`, `POST /api/memory`, `DELETE /api/memory/{id}` — Memory CRUD
- `GET/PATCH /settings/app`, `GET/PUT /settings/pi/agents` — Application & Pi agent settings
- `GET /browser/status`, `POST /browser/start`, `POST /browser/stop`, `WS /ws/browser` — BrowserMonitor lifecycle & JPEG streaming

---

## Voice Integration Status

- Local standalone voice gateway (`python -m zyrax.voice.gateway --no-pi`) is available for local `Microphone -> Whisper STT -> Piper TTS` testing.
- Frontend-to-containerized Voice WebSocket integration is **deferred** to a future phase.

---

## Security & Configuration Notes

- Never commit `.env`, `.pi/auth.json`, `data/memory.json`, `data/sessions.json`, `data/pi_sessions/`, or `data/uploads/`.
- Attachment uploads enforce 10 MB per-file and 25 MB per-request streaming limits, magic-byte/UTF-8 validation, strict text extension allowlists, and atomic no-overwrite finalization.

---

## Known Limitations

- Independent `zyrax-frontend`, `zyrax-voice`, and `zyrax-browser` Docker images are not yet implemented (only `zyrax-backend:1.0.0` is built).
- Browser integration (`BrowserMonitor` + Playwright MCP) assumes a local Chromium/CDP `:9222` instance.
- Encrypted or image-only PDFs without extractable text return HTTP `422`.

---

## Testing

```powershell
$env:PYTHONPATH = "D:\zyrax\src"
.\zyrax_env\Scripts\python.exe -m pytest tests/test_attachments_upload.py tests/test_attachments_forwarding.py -v
```

Frontend production build:
```powershell
cd frontend
..\node_modules\.bin\vite.cmd build
```
