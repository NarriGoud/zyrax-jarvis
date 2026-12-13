"""Pi Agent Runtime settings & capability router (/settings/pi/*).

Reads directly from Pi's project configuration (.pi/settings.json, .pi/mcp.json)
and live Coordinator/PiRpcClient state. Never duplicates Pi configuration or
exposes secrets.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List

from fastapi import APIRouter, Depends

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
def get_pi_models(coordinator: Coordinator = Depends(get_coordinator)) -> dict:
    """Return configured/available Pi models without hardcoded fake lists."""
    pi_settings = _read_json(os.path.join(_pi_dir(coordinator), "settings.json"))
    default_provider = pi_settings.get("defaultProvider") or coordinator.provider
    default_model = pi_settings.get("defaultModel") or coordinator.model

    models: List[Dict[str, Any]] = []
    # Query a live idle session if one exists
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
                            })
                    break
            except Exception:
                pass

    if not models and default_model:
        models.append({
            "id": default_model,
            "name": default_model,
            "provider": default_provider,
        })

    return {
        "default_provider": default_provider,
        "default_model": default_model,
        "models": models,
        "read_only": True,
    }


@router.get("/providers")
def get_pi_providers(coordinator: Coordinator = Depends(get_coordinator)) -> dict:
    """Return configured Pi providers (never exposing API keys or secrets)."""
    pi_settings = _read_json(os.path.join(_pi_dir(coordinator), "settings.json"))
    default_provider = pi_settings.get("defaultProvider") or coordinator.provider
    providers = []
    if default_provider:
        providers.append({
            "name": default_provider,
            "is_default": True,
            "configured": True,
        })
    return {
        "default_provider": default_provider,
        "providers": providers,
        "read_only": True,
    }


@router.get("/mcp")
def get_pi_mcp(coordinator: Coordinator = Depends(get_coordinator)) -> dict:
    """Return MCP servers configured in .pi/mcp.json (no fabricated tools)."""
    mcp_cfg = _read_json(os.path.join(_pi_dir(coordinator), "mcp.json"))
    raw_servers = mcp_cfg.get("mcpServers") or {}
    servers = []
    if isinstance(raw_servers, dict):
        for name, cfg in raw_servers.items():
            if not isinstance(cfg, dict):
                continue
            servers.append({
                "name": name,
                "type": cfg.get("type", "stdio"),
                "exposure": cfg.get("exposure"),
                "description": cfg.get("description", ""),
                "enabled": True,
            })
    return {"servers": servers, "read_only": True}


@router.get("/agents")
def get_pi_agents(coordinator: Coordinator = Depends(get_coordinator)) -> dict:
    """Return Pi agent runtime status (Pi is the sole agent runtime)."""
    sessions = coordinator.list_sessions()
    return {
        "runtime": "pi-coding-agent",
        "active_sessions": sessions,
        "read_only": True,
    }


@router.get("/skills")
def get_pi_skills(coordinator: Coordinator = Depends(get_coordinator)) -> dict:
    """Discover skills in .pi/skills if present."""
    skills_dir = os.path.join(_pi_dir(coordinator), "skills")
    skills: List[Dict[str, Any]] = []
    if os.path.isdir(skills_dir):
        for entry in sorted(os.listdir(skills_dir)):
            full = os.path.join(skills_dir, entry)
            if os.path.isdir(full) or entry.endswith(".md"):
                skills.append({"name": entry, "source": ".pi/skills"})
    return {"skills": skills, "read_only": True}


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
