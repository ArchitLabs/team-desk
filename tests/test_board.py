"""The release board, an MCP App: the tool names a page,
the server serves it, and the page stays inside its frame.
The client here stands where an app such as Claude does.
"""
import re

import pytest
from mcp import Client

import access
import server

pytestmark = pytest.mark.anyio


async def page(client: Client):
    found = await client.read_resource(server.BOARD)
    return found.contents[0]


async def test_the_tool_names_a_page_the_server_has(
        client: Client):
    tools = {t.name: t for t in
             (await client.list_tools()).tools}
    uri = tools["show_board"].meta["ui"]["resourceUri"]
    assert uri == server.BOARD
    assert (await page(client)).mime_type == \
        "text/html;profile=mcp-app"


async def test_only_the_board_has_a_page(client: Client):
    tools = (await client.list_tools()).tools
    assert [t.name for t in tools
            if "ui" in (t.meta or {})] == ["show_board"]


async def test_the_result_is_useful_without_the_page(
        client: Client):
    result = await client.call_tool("show_board", {})
    board = result.structured_content
    assert [t["number"] for t in board["blocking"]] == [9, 8, 7]
    assert [t["number"] for t in board["others"]] == [6]
    # an app that shows no pages reads this
    assert "EU catalog prices" in result.content[0].text


async def test_the_page_loads_nothing_from_elsewhere(
        client: Client):
    html = (await page(client)).text
    assert not re.search(r"https?://|\bsrc=|@import", html)


async def test_the_page_never_puts_a_ticket_in_as_html(
        client: Client):
    html = (await page(client)).text
    assert not re.search(r"innerHTML|outerHTML|"
                         r"insertAdjacentHTML|document\.write",
                         html)


async def test_the_page_calls_only_tools_that_read(
        client: Client):
    html = (await page(client)).text
    called = set(re.findall(r'callTool\("(\w+)"', html))
    assert called == {"get_ticket", "show_board"}
    assert {access.TOOLS[name] for name in called} == {
        access.READ}
