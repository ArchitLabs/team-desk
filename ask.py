"""Ask Team Desk for its tools, the way a client does.

uv run ask.py        every tool's name and first line
uv run ask.py NAME   one tool, as the client receives it
"""
import asyncio
import json
import sys

from mcp import Client, StdioServerParameters

# what a client is given: the command that starts the server
SERVER = StdioServerParameters(
    command="uv", args=["run", "--quiet", "server.py"]
)


async def main():
    async with Client(SERVER) as client:
        tools = (await client.list_tools()).tools
    if len(sys.argv) == 1:
        print("tools:", len(tools))
        for tool in tools:
            first = tool.description.splitlines()[0]
            print(f"- {tool.name}: {first}")
        return
    tool = next(t for t in tools if t.name == sys.argv[1])
    print(tool.name)
    print(tool.description)
    print("input schema:")
    props = tool.input_schema["properties"]
    for name, prop in props.items():
        print(f"  {name}:")
        for key, value in prop.items():
            print(f"    {key}: {json.dumps(value)}")


asyncio.run(main())
