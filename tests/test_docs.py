"""Team Desk's runbooks: resources and a search. They are
files in runbooks/, so these run once, not per system."""
import pytest
from mcp import Client, MCPError

import server

pytestmark = pytest.mark.anyio


@pytest.fixture
async def docs():
    async with Client(server.mcp, raise_exceptions=True) as c:
        yield c


async def test_reads_a_runbook_by_its_address(docs: Client):
    result = await docs.read_resource("docs://runbooks/vat-rates")
    assert "VAT" in result.contents[0].text


async def test_a_missing_runbook_is_refused(docs: Client):
    with pytest.raises(MCPError) as refused:
        await docs.read_resource("docs://runbooks/nothing")
    assert refused.value.error.code == -32602


async def test_search_docs_returns_links_not_text(docs: Client):
    result = await docs.call_tool("search_docs", {"text": "VAT"})
    assert result.content[0].uri == "docs://runbooks/vat-rates"
