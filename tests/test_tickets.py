"""Team Desk's ticket tools, called the way Claude calls
them, on fake GitHub and fake Jira."""
import pytest
from mcp import Client

pytestmark = pytest.mark.anyio


def numbers(result) -> list[int]:
    """The ticket numbers a tool returned."""
    assert not result.is_error, result.content[0].text
    found = result.structured_content
    found = found.get("tickets", found.get("result"))
    return [t["number"] for t in found]


async def test_negotiates_the_current_protocol(client: Client):
    assert client.protocol_version == "2026-07-28"


async def test_lists_eight_tools(client: Client):
    tools = {t.name: t for t in (await client.list_tools()).tools}
    assert len(tools) == 8
    assert tools["get_ticket"].annotations.read_only_hint


async def test_search_finds_a_ticket_by_its_words(client: Client):
    result = await client.call_tool("search_tickets", {"text": "VAT"})
    assert numbers(result) == [8]


async def test_get_ticket_reads_its_comments(client: Client):
    result = await client.call_tool("get_ticket", {"number": 8})
    assert result.structured_content["comments"] == [
        '<untrusted source="a comment on ticket #8">\n'
        "Waiting on finance to confirm the rate for each country."
        "\n</untrusted>"]


async def test_a_missing_ticket_is_an_error_the_model_reads(client: Client):
    result = await client.call_tool("get_ticket", {"number": 80})
    assert result.is_error
    assert "No ticket #80" in result.content[0].text


async def test_search_all_reads_comments_and_reports_progress(client: Client):
    seen = []

    async def progress(done, total, message):
        seen.append(done)

    result = await client.call_tool(
        "search_all", {"text": "finance"}, progress_callback=progress)
    assert numbers(result) == [8]   # only a comment says it
    assert seen == [1, 2, 3, 4, 5]


async def test_search_all_pages_never_repeat_a_ticket(client: Client):
    first = await client.call_tool("search_all", {"text": "quote"})
    cursor = first.structured_content["next_cursor"]
    second = await client.call_tool(
        "search_all", {"text": "quote", "cursor": cursor})
    assert numbers(first) + numbers(second) == [9, 7, 6, 5]
    assert second.structured_content["next_cursor"] is None


async def test_create_ticket_asks_the_user_for_its_priority(client: Client):
    result = await client.call_tool("create_ticket", {
        "title": "Totals are off by one cent",
        "description": "Some totals are a cent out."})
    filed = result.structured_content
    assert filed["priority"] == "high"   # the user's answer
    assert filed["new"] and filed["url"] == "outbox.json"


async def test_triage_prompt_brings_the_right_runbook(client: Client):
    prompt = await client.get_prompt("triage", {"number": "8"})
    ticket, runbook, ask = prompt.messages
    assert "EU catalog prices are missing VAT" in ticket.content.text
    assert runbook.content.resource.uri == "docs://runbooks/vat-rates"
