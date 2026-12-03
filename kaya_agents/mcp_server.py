"""MCP server so Amber (or any MCP client) can call each specialist."""
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from .schemas import BidLevelingResult, ComplianceResult
from .service import run_compliance, run_level_bids

mcp = MCPServer("amber-procurement")


def _call(fn, *args):
    """Pass expected errors (bad path, missing key) back to the calling agent."""
    try:
        return fn(*args)
    except (ValueError, RuntimeError) as exc:
        raise ToolError(str(exc)) from exc


@mcp.tool()
def level_bids(scope_file: str, bid_files: list[str],
               plugs_file: str | None = None) -> BidLevelingResult:
    """Compare vendor bids on a common scope. Paths are relative to DATA_ROOT.
    plugs_file (optional) holds buyer-supplied allowances: {bid file: {scope id: amount}}.
    Act on the result only after checking status and review_reasons."""
    return _call(run_level_bids, scope_file, bid_files, plugs_file)


@mcp.tool()
def check_compliance(spec_file: str, submittal_file: str) -> ComplianceResult:
    """Check a submittal against a spec, citing both. Paths are relative to DATA_ROOT."""
    return _call(run_compliance, spec_file, submittal_file)


if __name__ == "__main__":
    mcp.run()
