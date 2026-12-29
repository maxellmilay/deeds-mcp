"""The FastMCP application object that every tool module registers on."""
import base64
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.types import Icon, ToolAnnotations

from . import __version__

# Hints for clients: no tool overwrites or deletes a file, and none uses the network.
READS = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
WRITES_NEW_FILE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)
RUNS_DEEDS = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)

ICON = "data:image/png;base64," + base64.b64encode((Path(__file__).parent / "icon.png").read_bytes()).decode()

mcp = FastMCP(
    "deeds",
    instructions=(
        "Reads, checks, simulates, draws and creates DEEDS (Deeds-DcS) .pbs digital circuit files. Use read_circuit first "
        "to get the input, output and gate names the other tools expect. Tools that write files always need a new path; "
        "they never overwrite. Before giving the user a file you wrote, look at the result: opens_in_deeds must not be false and wiring_problems "
        "should be empty or intended. Check the design with truth_table, simulate or compare_circuits, and run "
        "verify_in_deeds, which tests the file in the real DEEDS program; do not hand over a file whose verdict is 'fail'. "
        "If DEEDS is not installed (it needs Windows), tell the user that the file was not tested in DEEDS."
    ),
    website_url="https://github.com/maxellmilay/deeds-mcp",
    icons=[Icon(src=ICON, mimeType="image/png", sizes=["128x128"])],
)
mcp._mcp_server.version = __version__  # FastMCP has no version argument and would report the mcp library's version
