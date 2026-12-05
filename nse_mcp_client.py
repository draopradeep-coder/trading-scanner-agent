"""Read-only client for NSE's official public MCP endpoints.

This module is intentionally separate from trade-plan generation. NSE MCP data is
for informational/educational research and must not be used as a real-time trading
or investment-advice feed.
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Any

SERVERS = {
    "bhavcopy": {
        "label": "NSE Bhavcopy (end-of-day)",
        "url": "https://mcp.nseindia.in/bhavcopy/cm/mcp",
        "freshness": "Official daily end-of-day history; not intraday data.",
    },
    "cmmkt": {
        "label": "NSE CM Market (delayed snapshot)",
        "url": "https://mcp.nseindia.in/cmmkt/mcp",
        "freshness": "NSE describes this feed as delayed; verify the returned timestamp.",
    },
}


def _field(obj: Any, *names: str, default=None):
    for name in names:
        if isinstance(obj, dict) and name in obj:
            return obj[name]
        if hasattr(obj, name):
            return getattr(obj, name)
    return default


def parse_tool_result(result: Any, tool_name: str):
    """Parse JSON or bare-number MCP text and detect NSE soft errors."""
    blocks = _field(result, "content", default=[]) or []
    raw = _field(blocks[0], "text", default="") if blocks else ""
    is_error = bool(_field(result, "is_error", "isError", default=False))
    if is_error:
        raise RuntimeError(f"{tool_name} returned an MCP error: {raw or 'unknown error'}")
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        data = raw
    if isinstance(data, dict) and data.get("error"):
        hint = data.get("hint")
        suffix = f" ({hint})" if hint else ""
        raise RuntimeError(f"{tool_name}: {data['error']}{suffix}")
    return data, raw


def _schema_dict(tool):
    schema = _field(tool, "inputSchema", "input_schema", default={}) or {}
    if hasattr(schema, "model_dump"):
        return schema.model_dump(by_alias=True)
    return schema if isinstance(schema, dict) else {}


async def _list_tools_async(server_key: str):
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    config = SERVERS[server_key]
    async with streamable_http_client(config["url"], terminate_on_close=False) as (read, write):
        async with ClientSession(read, write) as session:
            await asyncio.wait_for(session.initialize(), timeout=25)
            response = await asyncio.wait_for(session.list_tools(), timeout=25)
            output = []
            for tool in response.tools:
                output.append({
                    "name": _field(tool, "name", default=""),
                    "description": _field(tool, "description", default="") or "",
                    "input_schema": _schema_dict(tool),
                })
            return output


async def _call_tool_async(server_key: str, tool_name: str, arguments: dict):
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    config = SERVERS[server_key]
    async with streamable_http_client(config["url"], terminate_on_close=False) as (read, write):
        async with ClientSession(read, write) as session:
            await asyncio.wait_for(session.initialize(), timeout=25)
            catalog = await asyncio.wait_for(session.list_tools(), timeout=25)
            available = {t.name for t in catalog.tools}
            if tool_name not in available:
                raise ValueError("That tool is not currently exposed by the selected official NSE server.")
            result = await asyncio.wait_for(
                session.call_tool(tool_name, arguments=arguments), timeout=35
            )
            data, raw = parse_tool_result(result, tool_name)
            return {
                "server": config["label"],
                "tool": tool_name,
                "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
                "data": data,
                "raw_text": raw,
            }


def list_server_tools(server_key: str):
    if server_key not in SERVERS:
        raise ValueError("Unknown NSE server.")
    return asyncio.run(_list_tools_async(server_key))


def call_server_tool(server_key: str, tool_name: str, arguments: dict):
    if server_key not in SERVERS:
        raise ValueError("Unknown NSE server.")
    if not isinstance(arguments, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    return asyncio.run(_call_tool_async(server_key, tool_name, arguments))
