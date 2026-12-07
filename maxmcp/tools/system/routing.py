"""Session-isolated Max instance selection, available in every tool profile.

Each connected MCP client session gets its own independent target binding and pipe channel,
so switching targets in one chat session never hijacks another session sharing the server.
"""
from ...server import client, mcp


@mcp.tool()
def list_max_instances() -> dict:
    """List live Max instances in default order without selecting one.

    `window` gives each instance's title (it names the open scene), `minimized` and
    `foreground`. The default is the Max the user can see: a shown window before a
    minimized one, then the one nearer the front. With several instances, check that the
    default is the one the user is working in, or select_max_instance the right one.
    """
    return client.list_max_instances()


@mcp.tool()
def select_max_instance(pid: int) -> dict:
    """Bind the current MCP session to a live Max PID until explicitly changed or released.

    Isolated per MCP session (`session_id` in the reply), so concurrent sessions can drive
    different 3ds Max windows simultaneously without interfering.
    """
    return client.select_max_instance(pid)


@mcp.tool()
def get_selected_max_instance() -> dict:
    """Read this MCP session's selected target and availability without switching it."""
    return client.get_selected_max_instance()


@mcp.tool()
def release_max_instance() -> dict:
    """Release this MCP session's target, including startup pinning; next call uses the default."""
    return client.release_max_instance()
