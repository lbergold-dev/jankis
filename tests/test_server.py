"""The server starts in local mode and answers ping."""

import asyncio
from pathlib import Path

from fastmcp import Client

from agents_brain.config import Mode, Settings
from agents_brain.server import create_server


def test_ping_answers_pong_in_local_mode(tmp_path: Path) -> None:
    server = create_server(Settings(mode=Mode.LOCAL, port=8000, vault_path=tmp_path, github=None))

    async def call_ping() -> str:
        async with Client(server) as client:
            result = await client.call_tool("ping")
            return result.data

    assert asyncio.run(call_ping()) == "pong"
