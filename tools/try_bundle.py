"""Try a packed Team Desk the way a host starts it:
unpack the .mcpb into an empty folder, start it with the
command its manifest names, and ask it what it has. No
model, no ticket system, no token.

`uv run tools/try_bundle.py dist/team-desk.mcpb`
"""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

import anyio
from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client


def command(manifest: dict, folder: str) -> StdioServerParameters:
    """The manifest's command, its folder and its default
    settings filled in, as a host does on install."""
    config = manifest["server"]["mcp_config"]
    values = {"${__dirname}": folder} | {
        "${user_config.%s}" % name: str(option["default"])
        for name, option in manifest["user_config"].items()
        if "default" in option}

    def fill(text: str) -> str:
        for name, value in values.items():
            text = text.replace(name, value)
        return text

    return StdioServerParameters(
        command=config["command"],
        args=[fill(a) for a in config["args"]],
        env={k: fill(v) for k, v in config["env"].items()})


async def look(bundle: Path) -> None:
    with tempfile.TemporaryDirectory() as folder:
        with zipfile.ZipFile(bundle) as packed:
            packed.extractall(folder)
            files = len(packed.namelist())
        manifest = json.loads(
            (Path(folder) / "manifest.json").read_text())
        server = command(manifest, folder)
        with open(Path(folder) / "server.log", "w") as log:
            async with Client(stdio_client(server, log)) as desk:
                tools = (await desk.list_tools()).tools
                index = await desk.read_resource("docs://index")
        runbooks = index.contents[0].text.splitlines()
        print(f"{manifest['display_name']} "
              f"{manifest['version']}: {files} files")
        print(f"tools     {len(tools)}")
        print(f"runbooks  {len(runbooks)}")


anyio.run(look, Path(sys.argv[1]))
