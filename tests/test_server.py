"""End-to-end over the MCP protocol, using the SDK's in-process client."""

import anyio
import pytest
from mcp import Client

from exec_assistant_mcp.factory import build_demo
from exec_assistant_mcp.server import create_server

EXPECTED_TOOLS = {
    "brief_me", "find_time", "triage_inbox", "draft_reply", "summarize_channel",
    "propose_meeting", "confirm_action", "cancel_action", "list_pending_actions",
}


def run(coro_fn):
    return anyio.run(coro_fn)


@pytest.fixture
def server_and_world():
    assistant, world, _ = build_demo()
    return create_server(assistant), world


def test_tools_are_listed_with_annotations(server_and_world):
    server, _ = server_and_world

    async def go():
        async with Client(server) as client:
            return await client.list_tools()

    tools = {t.name: t for t in run(go).tools}
    assert set(tools) == EXPECTED_TOOLS
    assert tools["brief_me"].annotations.read_only_hint is True
    assert tools["confirm_action"].annotations.destructive_hint is True
    assert tools["draft_reply"].annotations.read_only_hint is False


def test_draft_then_confirm_over_protocol(server_and_world):
    server, world = server_and_world

    async def go():
        async with Client(server) as client:
            draft = await client.call_tool("draft_reply", {"thread_id": "t15", "intent": "Hardening first."})
            assert not draft.is_error
            action_id = draft.structured_content["action_id"]
            assert world.mail.sent == []
            sent = await client.call_tool("confirm_action", {"action_id": action_id})
            return sent.structured_content

    result = run(go)
    assert result["status"] == "sent"
    assert len(world.mail.sent) == 1


def test_find_time_over_protocol(server_and_world):
    server, _ = server_and_world

    async def go():
        async with Client(server) as client:
            r = await client.call_tool("find_time", {"attendees": ["priya@northwind.test"], "window_start": "2026-12-17"})
            return r.structured_content

    assert run(go)["slots"][0]["start"] == "2026-12-17T10:30-05:00"
