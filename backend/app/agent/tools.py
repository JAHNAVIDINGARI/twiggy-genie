"""Genie's connection to the MCP server. It uses the same public tools as any other client."""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from app.agent.llm import Tool

# Repeating this after a lost response is safe: the server returns the same order.
SAFE_TO_REPEAT = {"place_order"}


def read_error(text: str) -> dict[str, Any]:
    """Our refusals are JSON in the text. Anything else comes from the protocol itself."""
    try:
        data = json.loads(text)
        if isinstance(data["error"]["message"], str):
            return data
    except (ValueError, KeyError, TypeError):
        pass
    return {"error": {"code": "INVALID_CALL", "message": text[:500]}}


class ToolBox:
    def __init__(self, client: Client, tools: list[Any], timeout: float, retries: int) -> None:
        self.client = client
        self.timeout = timeout
        self.retries = retries
        self.tools = [Tool(t.name, t.description or "", t.input_schema) for t in tools]
        hints = {t.name: t.annotations for t in tools}
        self.read_only = {n for n, h in hints.items() if h and h.read_only_hint}
        # Tools without a hint are treated as destructive, which is the MCP default.
        self.destructive = {
            n
            for n, h in hints.items()
            if n not in self.read_only and (h is None or h.destructive_hint is not False)
        }

    async def call(self, name: str, arguments: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        """Return the result and whether it is an error. Never raises for a failed tool."""
        can_repeat = name in self.read_only or name in SAFE_TO_REPEAT
        for attempt in range(self.retries + 1 if can_repeat else 1):
            if attempt:
                await asyncio.sleep(0.3 * attempt)
            try:
                async with asyncio.timeout(self.timeout):
                    result = await self.client.call_tool(name, arguments)
            except Exception:  # noqa: S112  A timeout or lost connection: try again if safe.
                continue
            data = result.structured_content
            if data is None:
                data = read_error(" ".join(getattr(c, "text", "") for c in result.content))
            return data, bool(result.is_error)
        message = "The tool did not answer."
        if not can_repeat:
            message += " It is unknown whether the change was made, so check with view_cart."
        return {"error": {"code": "TOOL_UNAVAILABLE", "message": message}}, True


@asynccontextmanager
async def open_toolbox(
    url: str, token: str, tool_seconds: float, retries: int
) -> AsyncIterator[ToolBox]:
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx2.AsyncClient(headers=headers, timeout=tool_seconds) as http:
        async with Client(streamable_http_client(url, http_client=http)) as client:
            listed = await client.list_tools()
            yield ToolBox(client, listed.tools, tool_seconds, retries)


def as_text(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))
