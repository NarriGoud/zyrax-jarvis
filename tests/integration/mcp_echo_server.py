
"""Minimal newline-delimited JSON-RPC MCP server for ZYRAX verification."""

from __future__ import annotations

import json
import sys


def send_message(message: dict) -> None:
    sys.stdout.write(json.dumps(message, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def handle_request(message: dict) -> None:
    method = message.get("method")
    msg_id = message.get("id")
    params = message.get("params", {}) or {}

    if method == "initialize":
        result = {
            "protocolVersion": params.get("protocolVersion", "2025-03-26"),
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {
                "name": "zyrax-verify-mcp",
                "version": "0.1.0",
            },
        }

    elif method == "notifications/initialized":
        return

    elif method == "ping":
        result = {}

    elif method == "tools/list":
        result = {
            "tools": [
                {
                    "name": "zyrax_echo",
                    "description": "Echoes back the provided message.",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "message": {"type": "string"}
                        },
                        "required": ["message"],
                    },
                }
            ]
        }

    elif method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments", {}) or {}

        if name == "zyrax_echo":
            result = {
                "content": [
                    {
                        "type": "text",
                        "text": str(arguments.get("message", "")),
                    }
                ],
                "isError": False,
            }
        else:
            result = {
                "content": [
                    {"type": "text", "text": f"Unknown tool: {name}"}
                ],
                "isError": True,
            }

    else:
        if msg_id is not None:
            send_message({
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {
                    "code": -32601,
                    "message": f"Method not found: {method}",
                },
            })
        return

    if msg_id is not None:
        send_message({
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": result,
        })


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue

        try:
            message = json.loads(line)
            handle_request(message)
        except Exception as exc:
            print(
                f"MCP server error: {exc}",
                file=sys.stderr,
                flush=True,
            )


if __name__ == "__main__":
    main()
