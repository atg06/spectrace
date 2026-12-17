# OZ-023: minimal MCP server over stdio (newline-delimited JSON-RPC 2.0); read-only, locked to one project root
from __future__ import annotations

import json
import re
from typing import Any, Dict, Optional, TextIO

from . import __version__
from .analyze import scan_project
from .model import Config
from .specparse import ID_PATTERN
from .todo import build_todo

PROTOCOL = "2024-11-05"
MAX_LINE = 1024 * 1024
_ID = re.compile(r"^" + ID_PATTERN + r"$")

TOOLS = [
    {"name": "spectrace_todo",
     "description": "List what is still to do in this project: unimplemented and untested requirements, sorted by priority.",
     "inputSchema": {"type": "object", "properties": {
         "limit": {"type": "integer", "minimum": 1, "maximum": 500, "description": "Maximum items (default 50)"},
         "priority": {"type": "integer", "enum": [1, 2], "description": "Only this priority"}},
         "additionalProperties": False}},
    {"name": "spectrace_requirement",
     "description": "Show one requirement (status, code and test references) by ID, for example REQ-001.",
     "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"],
                     "additionalProperties": False}},
    {"name": "spectrace_summary",
     "description": "Coverage summary: totals, implemented and tested percentages, issue counts.",
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
]


class _Invalid(Exception):
    pass


def _call(root: str, config: Config, name: str, args: Dict[str, Any]) -> Any:
    if not isinstance(args, dict):
        raise _Invalid("arguments must be an object")
    data = scan_project(root, config).to_dict()
    if name == "spectrace_summary":
        return data["summary"]
    if name == "spectrace_todo":
        limit = args.get("limit", 50)
        prio = args.get("priority")
        if isinstance(limit, bool) or not isinstance(limit, int) or not (1 <= limit <= 500):
            raise _Invalid("limit must be an integer from 1 to 500")
        if prio is not None and (isinstance(prio, bool) or prio not in (1, 2)):
            raise _Invalid("priority must be 1 or 2")
        items = [i for i in build_todo(data) if prio is None or i["priority"] == prio]
        return {"count": len(items), "items": items[:limit]}
    if name == "spectrace_requirement":
        rid = args.get("id")
        if not isinstance(rid, str) or not _ID.match(rid.strip().upper()):
            raise _Invalid("id must look like REQ-001")
        rid = rid.strip().upper()
        for r in data["requirements"]:
            if r["id"] == rid:
                return r
        raise _Invalid("unknown requirement ID: %s" % rid)
    raise KeyError(name)


def _reply(id_: Any, result: Any = None, error: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    msg: Dict[str, Any] = {"jsonrpc": "2.0", "id": id_}
    if error is not None:
        msg["error"] = error
    else:
        msg["result"] = result
    return msg


def handle(root: str, config: Config, msg: Any) -> Optional[Dict[str, Any]]:
    """Handle one decoded message; None for notifications."""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        return _reply(msg.get("id") if isinstance(msg, dict) else None, error={"code": -32600, "message": "invalid request"})
    id_ = msg.get("id")
    method = msg["method"]
    if "id" not in msg:
        return None
    params = msg.get("params") or {}
    if method == "initialize":
        return _reply(id_, {"protocolVersion": PROTOCOL, "capabilities": {"tools": {}},
                            "serverInfo": {"name": "spectrace", "version": __version__}})
    if method == "ping":
        return _reply(id_, {})
    if method == "tools/list":
        return _reply(id_, {"tools": TOOLS})
    if method == "tools/call":
        if not isinstance(params, dict) or not isinstance(params.get("name"), str):
            return _reply(id_, error={"code": -32602, "message": "name is required"})
        try:
            result = _call(root, config, params["name"], params.get("arguments") or {})
        except KeyError:
            return _reply(id_, error={"code": -32602, "message": "unknown tool"})
        except _Invalid as exc:
            return _reply(id_, {"content": [{"type": "text", "text": str(exc)}], "isError": True})
        return _reply(id_, {"content": [{"type": "text", "text": json.dumps(result, indent=2)}]})
    return _reply(id_, error={"code": -32601, "message": "method not found"})


def serve(root: str, config: Config, stdin: TextIO, stdout: TextIO) -> None:
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        if len(line) > MAX_LINE:
            resp: Optional[Dict[str, Any]] = _reply(None, error={"code": -32600, "message": "message too large"})
        else:
            try:
                msg = json.loads(line)
            except ValueError:
                resp = _reply(None, error={"code": -32700, "message": "parse error"})
            else:
                try:
                    resp = handle(root, config, msg)
                except Exception:  # never let one bad call kill the server
                    resp = _reply(msg.get("id") if isinstance(msg, dict) else None,
                                  error={"code": -32603, "message": "internal error"})
        if resp is not None:
            stdout.write(json.dumps(resp) + "\n")
            stdout.flush()
