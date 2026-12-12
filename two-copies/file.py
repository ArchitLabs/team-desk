# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp==2.3.0"]
# ///
"""File one ticket at one address, and show each round.

    uv run file.py

create_ticket asks for a priority. On the current
protocol the server cannot call back to ask: it
RETURNS the question, and this script calls again
with the answer. A dry run: it writes outbox.json.
"""
import os

import anyio
from mcp import Client
from mcp.shared.exceptions import MCPError
from mcp.types import ElicitRequestParams, ElicitResult

URL = os.environ.get("TEAMDESK_URL",
                     "http://127.0.0.1:8000/team-desk/mcp")
TICKET = {"title": "Checkout button covers the total",
          "description": "On a narrow phone screen the "
                         "button hides the order total."}


async def ask(context, params: ElicitRequestParams) -> ElicitResult:
    """The user answers the server's question."""
    print(" asks:", params.message)
    answer = input(" priority (low/medium/high/urgent): ")
    return ElicitResult(action="accept",
                        content={"priority": answer})


async def main() -> None:
    # The callback also tells the server, in every
    # request, that this client can answer a form
    async with Client(URL, elicitation_callback=ask) as client:
        call = client.session.call_tool
        result = await call("create_ticket", TICKET,
                            allow_input_required=True)
        print("round 1:", result.result_type)
        print(" requestState:", result.request_state[:20]
              + "...", len(result.request_state), "chars")
        key, question = next(iter(result.input_requests.items()))
        reply = {key: await ask(None, question.params)}
        try:
            done = await call("create_ticket", TICKET,
                              input_responses=reply,
                              request_state=result.request_state,
                              allow_input_required=True)
        except MCPError as refused:
            print("round 2: error:", refused)
            return
        print("round 2:", done.result_type,
              done.structured_content)


anyio.run(main)
