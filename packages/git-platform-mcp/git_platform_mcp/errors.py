from mcp.server.mcpserver.exceptions import ToolError


class GitPlatformError(ToolError):
    """Expected failure; the message is shown to the user as-is."""
