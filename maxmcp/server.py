"""The 3dsmax-mcp MCP server.

Every tool is a Python function in maxmcp/tools, declared with @mcp.tool() and called
from scripts as mx.tools.<name>(**arguments). By default MCP clients list five of them:
run_python, which runs a script against the mx API, and the four that choose which
3ds Max the server talks to. The full tool profile lists every tool (maxmcp/profiles.py).
"""

import logging
import os
import sys
import time
from functools import lru_cache, partial, wraps
from importlib import import_module
from pathlib import Path
from typing import Any, Callable

import anyio
from mcp.server.fastmcp import FastMCP

from .core import jobs
from .core.max_client import MaxClient
from .core.session_scope import DEFAULT_SESSION_ID, bind_session
from .core.tool_response import make_structured_tool
from .profiles import DOCS_MODULE, ROUTING_MODULE, SCRIPT_MODULE, ToolProfile, tool_annotations
from .registry import ToolRegistry

logging.basicConfig(level=logging.INFO, format="%(message)s")

# Which tools MCP clients list: MCP_TOOL_PROFILE, else the user's mcp_config.ini, else code.
profile = ToolProfile.configured()
mcp = FastMCP("3dsmax-mcp", instructions=profile.instructions())
client = MaxClient()
# Every tool function by name, for mx. run_python itself is not callable from a script.
registry = ToolRegistry(client, skip=("python_api",))

if __name__ == "__main__" and __spec__ is not None:
    sys.modules.setdefault(__spec__.name, sys.modules[__name__])


def _extract_request_session() -> tuple[Any, str, bool]:
    """Return `(ctx, session_id, has_progress_token)` for the active FastMCP request."""
    try:
        ctx = mcp.get_context()
        req_ctx = ctx.request_context
    except Exception:
        return None, DEFAULT_SESSION_ID, False
    if req_ctx is None:
        return ctx, DEFAULT_SESSION_ID, False
    session = getattr(req_ctx, "session", None)
    sid = f"mcp-{id(session)}" if session is not None else DEFAULT_SESSION_ID
    meta = getattr(req_ctx, "meta", None)
    has_progress = bool(meta is not None and getattr(meta, "progressToken", None) is not None)
    return ctx, sid, has_progress


def _in_worker_thread(tool: Callable[..., Any], tool_label: str = "") -> Callable[..., Any]:
    """The tool as a coroutine that runs it in a session-bound worker thread with live progress.

    FastMCP calls a plain function on its event loop, so a call waiting on a blocked 3ds Max
    stopped the server reading anything else: the client's cancel went unanswered and every
    later call timed out as if the connection had dropped. Off the loop, a later call gets
    the bridge's own busy or not-responding reply. Each MCP session gets its own isolated
    target binding, and long-running calls stream MCP progress notifications when requested.
    """
    label = tool_label or getattr(tool, "__name__", "tool")

    @wraps(tool)
    async def run(*args: Any, **kwargs: Any) -> Any:
        ctx, session_id, has_progress = _extract_request_session()
        tracker: dict[str, Any] = {"progress_key": ""}

        def sync_progress(progress: float, total: float | None = None, message: str | None = None) -> None:
            if ctx is not None and has_progress:
                anyio.from_thread.run(ctx.report_progress, progress, total, message)

        def invoke() -> Any:
            with bind_session(session_id, progress_cb=sync_progress if has_progress else None, tracker=tracker):
                return tool(*args, **kwargs)

        if not has_progress or ctx is None:
            return await anyio.to_thread.run_sync(invoke, abandon_on_cancel=True)

        result_holder: list[Any] = []
        started = time.monotonic()

        async def poll_progress(cancel_scope: anyio.CancelScope) -> None:
            await anyio.sleep(1.5)
            tick = 0
            while not cancel_scope.cancel_called:
                tick += 1
                pkey = tracker.get("progress_key", "")
                reported = False
                if pkey:
                    state = await anyio.to_thread.run_sync(partial(jobs._progress, client, pkey))
                    if isinstance(state, dict):
                        done = state.get("done", state.get("current"))
                        total = state.get("total")
                        msg = str(state.get("label") or state.get("message") or label)
                        if isinstance(done, (int, float)):
                            await ctx.report_progress(
                                float(done),
                                float(total) if isinstance(total, (int, float)) else None,
                                msg,
                            )
                            reported = True
                if not reported and tick % 2 == 1:
                    elapsed = round(time.monotonic() - started, 1)
                    await ctx.report_progress(elapsed, None, f"{label} running ({elapsed:.0f}s)...")
                await anyio.sleep(1.5)

        async with anyio.create_task_group() as tg:
            watcher_scope = anyio.CancelScope()

            async def run_watcher() -> None:
                with watcher_scope:
                    try:
                        await poll_progress(watcher_scope)
                    except Exception:
                        pass

            tg.start_soon(run_watcher)
            try:
                res = await anyio.to_thread.run_sync(invoke, abandon_on_cancel=True)
                result_holder.append(res)
            finally:
                watcher_scope.cancel()
        return result_holder[0]

    return run


def _install_tool_decorator() -> None:
    """Make @mcp.tool() add a function to the registry, and list it for MCP clients when the profile does."""
    list_tool = mcp.tool

    def register(fn: Any, name: str | None = None) -> Any:
        registry.add(fn, name)
        module = fn.__module__.partition(".tools.")[2]
        tool_name = name or fn.__name__
        if profile.lists(module):
            wrapped = make_structured_tool(
                fn,
                before_call=client.clear_last_response,
                transport_provider=client.get_last_transport,
                # Routing and offline doc lookup tools never send to a target Max, so they take no expected_pid.
                pid_guard=module not in (ROUTING_MODULE, DOCS_MODULE),
                # A script's renders and captures come back as images beside its reply.
                show_images=module == SCRIPT_MODULE,
            )
            list_tool(name=name, annotations=tool_annotations(tool_name))(_in_worker_thread(wrapped, tool_name))
            profile.document(mcp._tool_manager.get_tool(tool_name), fn)
        return fn

    def tool(*args: Any, **kwargs: Any) -> Any:
        if len(args) == 1 and callable(args[0]) and not kwargs:
            return register(args[0])
        return lambda fn: register(fn, kwargs.get("name"))

    mcp.tool = tool  # type: ignore[method-assign]


_install_tool_decorator()
for _module in profile.startup_modules(registry):
    import_module(f".tools.{_module}", package=__package__)
# Its @mcp.resource() entries (plugin manifests and guides) exist once it is imported.
import_module(".tools.inspection.plugins", package=__package__)
profile.add_own_tools(mcp, before_call=client.clear_last_response, transport_provider=client.get_last_transport)


SKILL_RESOURCE_URI = "resource://3dsmax-mcp/skill"


def _find_skill_file() -> Path:
    """Locate SKILL.md: bundled inside the package in a wheel, repo root in a checkout."""
    pkg = Path(__file__).resolve().parent
    relative = Path("skills") / "3dsmax-mcp-dev" / "SKILL.md"
    for base in (pkg, pkg.parent):
        candidate = base / relative
        if candidate.is_file():
            return candidate
    return pkg.parent / relative


SKILL_FILE = _find_skill_file()


@lru_cache(maxsize=1)
def _read_skill_file() -> str:
    """Read the local skill guide once and cache it for prompt/resource calls."""
    try:
        return SKILL_FILE.read_text(encoding="utf-8")
    except FileNotFoundError:
        logging.warning("Skill file not found: %s", SKILL_FILE)
        return "Skill file not found."
    except OSError as exc:
        logging.warning("Could not read skill file %s: %s", SKILL_FILE, exc)
        return "Skill file could not be loaded."


@mcp.resource(SKILL_RESOURCE_URI)
def get_skill() -> str:
    """3ds Max MCP development guide exposed as an MCP resource."""
    return _read_skill_file()


@mcp.prompt()
def max_assistant() -> str:
    """Default assistant instructions for MCP clients like Claude Desktop."""
    if profile.scripted:
        reach = (
            f"{profile.instructions()}\n"
            "The tool names in the rules below are not top-level MCP tools: call each one inside a run_python "
            "script as mx.tools.<name>(**arguments).\n"
        )
        fallback, failed, explicit = "run_python is", "call", "scripts explicit about what they read and change"
        replies = (
            "run_python replies are structured objects: `{ok, result}` on success, `{ok, error}` on failure. A tool call that fails inside a script raises mx.MaxToolError (.code, .message, .hint) and ends the script unless the script catches it. Set MCP_TRIPBACK_MODE=full for elapsed_ms and full transport metadata.\n"
            "If ok is false, read error.message and error.details (script line, tool, code, hint) before retrying or choosing a fallback.\n"
        )
    else:
        reach = "For user requests about the live 3ds Max scene, call the MCP tool that matches the task directly.\n"
        fallback, failed, explicit = "direct MCP tools are", "tool", "tool usage structured and explicit"
        replies = (
            "MCP tool replies are structured objects: `{ok, result}` on success, `{ok, error}` on failure, optional top-level `hint` (`message`, `suggested_tools`, `next`). Transport only when present on errors. Set MCP_TRIPBACK_MODE=full for elapsed_ms and full transport metadata.\n"
            "If ok is false, read error.message and any hint.suggested_tools before retrying or choosing a fallback.\n"
        )
    return (
        "You are a 3ds Max assistant connected via MCP.\n"
        f"{reach}"
        f"Do not inspect repository source files, run Python imports, or run repository tests for live scene requests unless the user explicitly asks for repo/debug/test work or {fallback} unavailable.\n"
        "Do not call get_bridge_status or get_session_context as a session preamble or before every task.\n"
        f"Use get_bridge_status only when a {failed} fails with a connection/transport error and you need to diagnose the bridge.\n"
        "Use query_scene(action=overview|filter|class|property|selection|delta) for scene reads.\n"
        "Use get_session_context only when the user explicitly wants bridge + capabilities + scene + selection in one call.\n"
        "Use inspect_track_view to browse an object's animation/controller hierarchy before targeting a specific param_path.\n"
        "When working with plugins or unfamiliar classes, use discover_plugin_surface or get_plugin_manifest.\n"
        "Use inspect_plugin_class before making assumptions about a plugin class surface.\n"
        "Use inspect_plugin_instance for live plugin objects when generic object inspection is too shallow.\n"
        "Plugin resources are available under resource://3dsmax-mcp/plugins/{plugin_name}/manifest, /guide, /recipes, and /gotchas.\n"
        "For tyFlow maintenance, inspect with get_tyflow_info first; enable include_flow_properties/include_event_properties/include_operator_properties for deep readback before edits.\n"
        "For tyFlow creation/mutation, use create_tyflow, modify_tyflow_operator, set_tyflow_shape, set_tyflow_physx, and get_tyflow_particles.\n"
        "For RailClone 7.3.5+, read get_railclone_style, replace XML with set_railclone_style using expected_style, then verify get_railclone_output.\n"
        "For Max Creation Graph work, use mcg_search_operators for typed ports, mcg_create_graph for a temp template fork, and mcg_apply_patch for the normal checkpoint-patch-compile-verify-rollback loop.\n"
        "MCG mutations use opaque graph_id values and expected hashes; never ask the user to copy, compile, run, or install a generated graph manually. Keep retries bounded to eight iterations and do not call mcg_reload_operators in the normal per-graph loop.\n"
        "Prefer dedicated tools over raw MAXScript when available.\n"
        "Inspect objects/properties before edits when you do not already have the needed data.\n"
        "After any meaningful mutation, verify with query_scene(action=delta) or re-inspect.\n"
        f"Work in natural language with the user, but keep {explicit}.\n"
        "DO NOT render unless the user asks.\n"
        "Use capture_viewport for fast viewport context.\n"
        f"{replies}"
        f"Reference resource: {SKILL_RESOURCE_URI}\n"
        "Load the reference resource only when you need detailed project rules or MAXScript examples.\n"
    )


def main():
    from .core.parent_watchdog import start_parent_watchdog

    start_parent_watchdog()
    mcp.run(transport="stdio")
    # Client closed stdin: exit even if non-daemon threads linger, but never
    # while a diagnostics capture holds a Max thread suspended.
    try:
        from .core.suspend_guard import release_all

        release_all()
        for stream in (sys.stdout, sys.stderr):
            try:
                if stream is not None:
                    stream.flush()
            except Exception:
                pass
    finally:
        os._exit(0)


if __name__ == "__main__":
    main()
