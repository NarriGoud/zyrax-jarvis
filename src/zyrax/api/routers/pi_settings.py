"""Pi Agent Runtime settings & capability router (/settings/pi/*).

Reads directly from Pi's project configuration (.pi/settings.json, .pi/mcp.json),
Pi CLI (--list-models), and live Coordinator/PiRpcClient state. Never duplicates
Pi configuration or exposes secrets.
"""

from __future__ import annotations

import json
import os
import subprocess
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from zyrax.api.dependencies import get_coordinator
from zyrax.core.coordinator import Coordinator

router = APIRouter(prefix="/settings/pi", tags=["pi-settings"])


def _read_json(path: str) -> Dict[str, Any]:
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _pi_dir(coordinator: Coordinator) -> str:
    return os.path.join(coordinator.cwd, ".pi")


def _parse_cli_models(coordinator: Coordinator) -> List[Dict[str, Any]]:
    """Run `node <cli_path> --list-models` to get Pi's actual model catalog."""
    try:
        out = subprocess.check_output(
            ["node", coordinator.cli_path, "--list-models"],
            cwd=coordinator.cwd,
            timeout=10,
            text=True,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        return []

    models: List[Dict[str, Any]] = []
    for raw_line in out.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith("Provider") or line.startswith("---"):
            continue
        # Pi --list-models outputs whitespace/tab-separated columns or "provider/model"
        parts = line.split()
        if len(parts) >= 2 and "/" not in parts[0]:
            provider, model_id = parts[0], parts[1]
        elif "/" in parts[0]:
            provider, model_id = parts[0].split("/", 1)
        else:
            continue
        models.append({
            "id": model_id,
            "name": model_id,
            "provider": provider,
            "context_window": None,
        })
    return models


def _collect_models(coordinator: Coordinator, refresh: bool = False) -> List[Dict[str, Any]]:
    models: List[Dict[str, Any]] = []
    if not refresh:
        for sid in coordinator.list_sessions():
            sess = coordinator.get_session(sid)
            if sess is not None and sess.is_idle() and sess.client.is_running:
                try:
                    resp = sess.client.get_available_models(timeout=5.0)
                    raw_models = (resp.get("data") or {}).get("models") or resp.get("models") or []
                    if isinstance(raw_models, list):
                        for m in raw_models:
                            if isinstance(m, dict):
                                models.append({
                                    "id": m.get("id"),
                                    "name": m.get("name") or m.get("id"),
                                    "provider": m.get("provider"),
                                    "context_window": m.get("contextWindow"),
                                })
                        break
                except Exception:
                    pass

    if not models:
        models = _parse_cli_models(coordinator)

    return models


@router.get("")
def get_pi_overview(coordinator: Coordinator = Depends(get_coordinator)) -> dict:
    """Overview of Pi Agent Runtime configuration and live sessions."""
    pi_settings = _read_json(os.path.join(_pi_dir(coordinator), "settings.json"))
    mcp_cfg = _read_json(os.path.join(_pi_dir(coordinator), "mcp.json"))
    sessions = coordinator.list_sessions()
    return {
        "default_provider": pi_settings.get("defaultProvider") or coordinator.provider,
        "default_model": pi_settings.get("defaultModel") or coordinator.model,
        "default_thinking_level": pi_settings.get("defaultThinkingLevel"),
        "active_sessions": len(sessions),
        "mcp_servers_count": len(mcp_cfg.get("mcpServers") or {}),
        "read_only": True,
    }


@router.get("/models")
def get_pi_models(
    refresh: bool = Query(default=False),
    coordinator: Coordinator = Depends(get_coordinator),
) -> dict:
    """Return Pi's actual available models."""
    pi_settings = _read_json(os.path.join(_pi_dir(coordinator), "settings.json"))
    default_provider = pi_settings.get("defaultProvider") or coordinator.provider
    default_model = pi_settings.get("defaultModel") or coordinator.model

    models = _collect_models(coordinator, refresh=refresh)
    if not models and default_model:
        models.append({
            "id": default_model,
            "name": default_model,
            "provider": default_provider,
            "context_window": None,
        })

    return {
        "default_provider": default_provider,
        "default_model": default_model,
        "models": models,
        "read_only": True,
    }


class SetDefaultModelRequest(BaseModel):
    provider: str
    model_id: str


@router.put("/models/default")
def set_pi_default_model(
    body: SetDefaultModelRequest,
    coordinator: Coordinator = Depends(get_coordinator),
) -> dict:
    """Set defaultProvider and defaultModel in .pi/settings.json."""
    settings_path = os.path.join(_pi_dir(coordinator), "settings.json")
    pi_settings = _read_json(settings_path)
    pi_settings["defaultProvider"] = body.provider
    pi_settings["defaultModel"] = body.model_id
    os.makedirs(os.path.dirname(settings_path), exist_ok=True)
    with open(settings_path, "w", encoding="utf-8") as fh:
        json.dump(pi_settings, fh, indent=2)
        fh.write("\n")

    return {
        "default_provider": body.provider,
        "default_model": body.model_id,
        "note": "Saved to .pi/settings.json. New sessions will use this default; active sessions keep their current model unless switched.",
    }


@router.get("/providers")
def get_pi_providers(coordinator: Coordinator = Depends(get_coordinator)) -> dict:
    """Return Pi providers derived from Pi's model catalog and .pi/settings.json (no secrets)."""
    pi_settings = _read_json(os.path.join(_pi_dir(coordinator), "settings.json"))
    default_provider = pi_settings.get("defaultProvider") or coordinator.provider
    models = _collect_models(coordinator, refresh=False)

    counts: Dict[str, int] = {}
    for m in models:
        p = m.get("provider")
        if p:
            counts[p] = counts.get(p, 0) + 1

    if default_provider and default_provider not in counts:
        counts[default_provider] = 1

    providers = [
        {
            "name": name,
            "is_default": name == default_provider,
            "configured": name == default_provider,
            "model_count": count,
            "auth_type": "oauth_or_cli" if name in ("anthropic", "openai-codex", "github-copilot") else "api_key_or_cli",
        }
        for name, count in sorted(counts.items())
    ]

    return {
        "default_provider": default_provider,
        "providers": providers,
        "read_only_auth": True,
    }


@router.get("/mcp")
def get_pi_mcp(coordinator: Coordinator = Depends(get_coordinator)) -> dict:
    """Return MCP servers configured in project .pi/mcp.json and global ~/.pi/agent/mcp.json."""
    servers = []
    for scope, path in (
        ("project", os.path.join(_pi_dir(coordinator), "mcp.json")),
        ("global", os.path.join(os.path.expanduser("~"), ".pi", "agent", "mcp.json")),
    ):
        mcp_cfg = _read_json(path)
        raw_servers = mcp_cfg.get("mcpServers") or {}
        if isinstance(raw_servers, dict):
            for name, cfg in raw_servers.items():
                if not isinstance(cfg, dict):
                    continue
                cmd_str = " ".join([cfg.get("command", ""), *(cfg.get("args") or [])]).strip() or cfg.get("url", "")
                servers.append({
                    "name": name,
                    "scope": scope,
                    "type": cfg.get("type", "stdio"),
                    "command": cmd_str,
                    "exposure": cfg.get("exposure"),
                    "description": cfg.get("description", ""),
                    "enabled": True,
                })
    return {
        "servers": servers,
        "project_path": os.path.join(_pi_dir(coordinator), "mcp.json"),
        "global_path": os.path.join(os.path.expanduser("~"), ".pi", "agent", "mcp.json"),
        "read_only": True,
    }


def _agent_specs(coordinator: Coordinator) -> List[Dict[str, Any]]:
    project_pi = _pi_dir(coordinator)
    global_pi = os.path.join(os.path.expanduser("~"), ".pi", "agent")
    specs = [
        {
            "id": "project",
            "name": "Project Agent (ZYRAX)",
            "scope": "project",
            "description": "Project-scoped Pi agent configuration (.pi/SYSTEM.md & .pi/settings.json)",
            "dir": project_pi,
            "display_path": ".pi/SYSTEM.md",
        },
        {
            "id": "global",
            "name": "Global Default Agent",
            "scope": "global",
            "description": "Global Pi agent configuration (~/.pi/agent/SYSTEM.md & settings.json)",
            "dir": global_pi,
            "display_path": "~/.pi/agent/SYSTEM.md",
        },
    ]
    out: List[Dict[str, Any]] = []
    for sp in specs:
        sys_path = os.path.join(sp["dir"], "SYSTEM.md")
        cfg_path = os.path.join(sp["dir"], "settings.json")
        system_prompt = ""
        if os.path.isfile(sys_path):
            try:
                with open(sys_path, "r", encoding="utf-8") as fh:
                    system_prompt = fh.read()
            except OSError:
                system_prompt = ""
        cfg = _read_json(cfg_path)
        out.append(
            {
                "id": sp["id"],
                "name": sp["name"],
                "scope": sp["scope"],
                "description": sp["description"],
                "provider": cfg.get("defaultProvider") or "",
                "model": cfg.get("defaultModel") or "",
                "thinkingLevel": cfg.get("defaultThinkingLevel") or "",
                "systemPrompt": system_prompt,
                "configPath": sp["display_path"],
            }
        )
    return out


class UpdatePiAgentRequest(BaseModel):
    systemPrompt: Optional[str] = None
    provider: Optional[str] = None
    model: Optional[str] = None
    thinkingLevel: Optional[str] = None


@router.get("/agents")
def get_pi_agents(coordinator: Coordinator = Depends(get_coordinator)) -> dict:
    """Return Pi agent configurations and runtime status."""
    sessions = coordinator.list_sessions()
    return {
        "runtime": "pi-coding-agent",
        "active_sessions": sessions,
        "agents": _agent_specs(coordinator),
    }


@router.put("/agents/{agent_id}")
def update_pi_agent(
    agent_id: str,
    body: UpdatePiAgentRequest,
    coordinator: Coordinator = Depends(get_coordinator),
) -> dict:
    """Persist edits to a Pi agent's SYSTEM.md and settings.json."""
    if agent_id not in {"project", "global"}:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_id}' not found")

    target_dir = (
        _pi_dir(coordinator)
        if agent_id == "project"
        else os.path.join(os.path.expanduser("~"), ".pi", "agent")
    )
    os.makedirs(target_dir, exist_ok=True)

    if body.systemPrompt is not None:
        sys_path = os.path.join(target_dir, "SYSTEM.md")
        with open(sys_path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(body.systemPrompt)

    if any(v is not None for v in (body.provider, body.model, body.thinkingLevel)):
        cfg_path = os.path.join(target_dir, "settings.json")
        cfg = _read_json(cfg_path)
        if body.provider is not None:
            if body.provider.strip():
                cfg["defaultProvider"] = body.provider.strip()
            else:
                cfg.pop("defaultProvider", None)
        if body.model is not None:
            if body.model.strip():
                cfg["defaultModel"] = body.model.strip()
            else:
                cfg.pop("defaultModel", None)
        if body.thinkingLevel is not None:
            if body.thinkingLevel.strip():
                cfg["defaultThinkingLevel"] = body.thinkingLevel.strip()
            else:
                cfg.pop("defaultThinkingLevel", None)
        with open(cfg_path, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, indent=2)
            fh.write("\n")

    updated = next(a for a in _agent_specs(coordinator) if a["id"] == agent_id)
    return {"agent": updated}


@router.get("/skills")
def get_pi_skills(coordinator: Coordinator = Depends(get_coordinator)) -> dict:
    """Discover skills in project .pi/skills and global ~/.pi/agent/skills."""
    skills: List[Dict[str, Any]] = []
    for scope, skills_dir in (
        ("project", os.path.join(_pi_dir(coordinator), "skills")),
        ("global", os.path.join(os.path.expanduser("~"), ".pi", "agent", "skills")),
    ):
        if os.path.isdir(skills_dir):
            for entry in sorted(os.listdir(skills_dir)):
                full = os.path.join(skills_dir, entry)
                if os.path.isdir(full) or entry.endswith(".md"):
                    skills.append({"name": entry, "scope": scope, "source": skills_dir})
    return {"skills": skills, "read_only": True}


@router.get("/plugins")
def get_pi_plugins(coordinator: Coordinator = Depends(get_coordinator)) -> dict:
    """Discover Pi packages/plugins in project .pi/settings.json and global ~/.pi/agent/settings.json."""
    plugins: List[Dict[str, Any]] = []
    for scope, cfg_path in (
        ("project", os.path.join(_pi_dir(coordinator), "settings.json")),
        ("global", os.path.join(os.path.expanduser("~"), ".pi", "agent", "settings.json")),
    ):
        cfg = _read_json(cfg_path)
        pkgs = cfg.get("packages") or []
        if isinstance(pkgs, list):
            for pkg in pkgs:
                if isinstance(pkg, str):
                    plugins.append({"name": pkg, "scope": scope})
                elif isinstance(pkg, dict) and pkg.get("source"):
                    plugins.append({"name": pkg["source"], "scope": scope})
    return {"plugins": plugins, "read_only": True}


@router.get("/subagents")
def get_pi_subagents() -> dict:
    """Subagent configuration is managed by Pi; none exposed via RPC."""
    return {
        "subagents": [],
        "supported": False,
        "read_only": True,
        "note": "Subagent discovery is not exposed by the current Pi RPC interface.",
    }


@router.get("/permissions")
def get_pi_permissions() -> dict:
    """Reflect actual Pi RPC permission mode (--approve)."""
    return {
        "mode": "auto-approve",
        "flag": "--approve",
        "interactive_approval_supported": False,
        "read_only": True,
        "note": "PiRpcClient launches Pi with '--approve'; interactive approval is not supported.",
    }
