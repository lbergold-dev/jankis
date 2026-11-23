"""Helpers for tests that talk to the server the way a real MCP client does."""

import asyncio
from typing import Any

from fastmcp import Client, FastMCP


def call(server: FastMCP, tool: str, **arguments: Any) -> str:
    """Call one tool and return its text result."""

    async def run() -> str:
        async with Client(server) as client:
            return (await client.call_tool(tool, arguments)).data

    return asyncio.run(run())


def list_tools(server: FastMCP) -> list[Any]:
    """All tools as a client sees them: name, description and input schema."""

    async def run() -> list[Any]:
        async with Client(server) as client:
            return await client.list_tools()

    return asyncio.run(run())


def prompt_text(server: FastMCP, name: str) -> str:
    """The text of one MCP prompt, as a client receives it."""

    async def run() -> str:
        async with Client(server) as client:
            result = await client.get_prompt(name)
            return result.messages[0].content.text

    return asyncio.run(run())


def hash_from(tool_output: str) -> str:
    """Tool outputs contain a line like 'hash: abc123'."""
    for line in tool_output.splitlines():
        if "hash: " in line:
            return line.split("hash: ", 1)[1].strip()
    raise AssertionError(f"no hash in: {tool_output}")
