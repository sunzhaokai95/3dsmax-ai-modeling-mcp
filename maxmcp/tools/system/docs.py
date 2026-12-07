"""Zero-IPC documentation and reference lookup tool (runs entirely in the MCP server).

Answers tool manual queries, batch tool signature/manual lookups, bilingual intent
searches, SDK reference sections, and bundled workflow guides (tyFlow, RailClone,
curve construction, procedural graphs, MAXScript pitfalls) in <1ms without touching
the 3ds Max named pipe — so it works even while 3ds Max is rendering, busy, or closed.
"""

from __future__ import annotations

import re
from difflib import get_close_matches
from functools import lru_cache
from pathlib import Path
from typing import Any

from ...core.coerce import StrList
from ...server import mcp, registry

_PKG_DIR = Path(__file__).resolve().parents[2]
_REPO_DIR = _PKG_DIR.parent


def _candidate_dirs(rel: Path) -> Path | None:
    for base in (_REPO_DIR, _PKG_DIR, Path.home() / ".agents"):
        candidate = base / rel
        if candidate.exists():
            return candidate
    return None


@lru_cache(maxsize=1)
def _sdk_sections() -> tuple[str, dict[str, str]]:
    """Parse docs/mx-sdk-reference.md into (overview_index, {section_key_lower: markdown})."""
    sdk_doc = _candidate_dirs(Path("docs") / "mx-sdk-reference.md")
    if sdk_doc is None or not sdk_doc.is_file():
        return "", {}
    text = sdk_doc.read_text(encoding="utf-8")
    sections: dict[str, str] = {}
    index_lines: list[str] = ["sdk (_mx) offline reference sections (pass topic='sdk.<name>'):"]
    current_group = ""
    parts = re.split(r"(?m)^(?=## |### )", text)
    for chunk in parts:
        chunk = chunk.strip()
        if not chunk:
            continue
        first_line = chunk.splitlines()[0]
        if first_line.startswith("## "):
            current_group = first_line[3:].strip()
            sections[current_group.lower()] = chunk
            index_lines.append(f"\n[{current_group}]")
        elif first_line.startswith("### "):
            sec_name = first_line[4:].strip()
            key = sec_name.lower()
            sections[key] = chunk
            sections[f"sdk.{key}"] = chunk
            summary = ""
            for line in chunk.splitlines()[1:]:
                if line.strip():
                    summary = line.strip()[:120]
                    break
            index_lines.append(f"  - sdk.{sec_name}: {summary}")
    return "\n".join(index_lines), sections


@lru_cache(maxsize=1)
def _guide_files() -> dict[str, Path]:
    """Discover bundled markdown guides under skills/3dsmax-mcp-dev/."""
    skill_dir = _candidate_dirs(Path("skills") / "3dsmax-mcp-dev")
    if skill_dir is None or not skill_dir.is_dir():
        return {}
    guides: dict[str, Path] = {}
    for md in sorted(skill_dir.glob("*.md")):
        guides[md.stem.lower()] = md
    return guides


def _format_tool_manual(name: str) -> dict[str, Any] | None:
    described = registry.describe(name)
    if described is None:
        return None
    sig, doc, _ = described
    group = registry.index.get(name, "").partition(".")[0]
    return {
        "name": name,
        "group": group,
        "signature": f"{name}{sig}",
        "manual": doc,
    }


@mcp.tool()
def lookup_docs(
    query: str = "",
    names: StrList | None = None,
    topic: str = "",
    limit: int = 4,
) -> dict[str, Any]:
    """Instant, zero-IPC documentation & reference lookup (never blocks or touches 3ds Max).

    Use this instead of a preliminary `run_python("print(mx.help(...))")` round-trip whenever
    you need tool signatures, parameter details, SDK class docs, or workflow guides:
      - `names=["boolean_operation", "loft_mesh"]`: exact signatures + manuals of 1-10 tools in one call.
      - `query="布尔挖洞 倒角"` or `"tyflow fracture"`: bilingual + synonym search across all ~180 tools.
      - `topic="list"`: list all tool groups, `sdk.*` sections, and bundled workflow/MAXScript guides.
      - `topic="sdk"` or `topic="sdk.Node"` / `"sdk.nodes"` / `"sdk.materials"`: offline `sdk` (_mx) API reference.
      - `topic="<group>"` (e.g. `"modeling"`, `"tyflow"`, `"materials"`, `"rendering"`): all signatures in that group.
      - `topic="<guide>"` (e.g. `"curve-construction"`, `"tyflow-graphs"`, `"railclone"`, `"procedural-graphs"`,
        `"skill"`, `"maxscript-mesh-poly-ops"`): read a bundled domain guide.
    """
    limit = max(1, min(int(limit), 10))
    out: dict[str, Any] = {}

    if topic:
        key = topic.strip()
        lower = key.lower().removesuffix(".md")
        groups = registry.groups()
        guides = _guide_files()
        sdk_index, sdk_secs = _sdk_sections()

        if lower in {"list", "index", "all", "help"}:
            out["tool_groups"] = {g: {"description": desc, "count": len(t_names), "tools": list(t_names)}
                                  for g, (desc, t_names) in groups.items()}
            out["guides"] = sorted(guides.keys())
            out["sdk_topics"] = sorted(k for k in sdk_secs if k.startswith("sdk."))
            return out

        if lower in groups:
            desc, group_tools = groups[lower]
            out["group"] = {
                "name": lower,
                "description": desc,
                "tools": [
                    {"name": t, "signature": f"{t}{(registry.describe(t) or ('()', '', None))[0]}",
                     "summary": registry.summary(t)}
                    for t in group_tools
                ],
            }
        elif lower == "sdk":
            out["sdk_index"] = sdk_index or "docs/mx-sdk-reference.md not found."
        elif lower in sdk_secs or f"sdk.{lower}" in sdk_secs:
            out["sdk_reference"] = sdk_secs.get(lower) or sdk_secs.get(f"sdk.{lower}")
        elif lower in guides:
            out["guide"] = {"name": lower, "content": guides[lower].read_text(encoding="utf-8")}
        else:
            # Maybe they passed a tool name in topic
            manual = _format_tool_manual(key)
            if manual is not None:
                out["tools"] = [manual]
            else:
                candidates = list(groups) + list(guides) + [k for k in sdk_secs if k.startswith("sdk.")] + registry.names()
                close = get_close_matches(lower, candidates, n=5, cutoff=0.5)
                out["unknown_topic"] = key
                if close:
                    out["suggestions"] = close

    if names:
        found_tools: list[dict[str, Any]] = []
        missing: dict[str, list[str]] = {}
        all_names = registry.names()
        for raw_name in list(dict.fromkeys(names))[:10]:
            clean = raw_name.strip().removeprefix("mx.tools.").removeprefix("mx.")
            manual = _format_tool_manual(clean)
            if manual is not None:
                found_tools.append(manual)
            else:
                missing[raw_name] = get_close_matches(clean, all_names, n=3, cutoff=0.55)
        if found_tools:
            out.setdefault("tools", []).extend(found_tools)
        if missing:
            out["not_found"] = missing

    if query.strip():
        ranked = [t for t in registry.search(query.strip()) if t != "run_python"]
        out["query"] = query.strip()
        out["matches"] = [m for m in (_format_tool_manual(t) for t in ranked[:limit]) if m is not None]
        if len(ranked) > limit:
            out["also_matching"] = ranked[limit:limit + 12]

    if not out:
        groups = registry.groups()
        out["summary"] = (
            "Pass `names=[...]` for exact tool manuals, `query='...'` (Chinese or English) to search "
            "~180 tools, or `topic='list'|'sdk'|'<group>'|'<guide>'`."
        )
        out["groups"] = {g: desc for g, (desc, _) in groups.items()}
        out["guides"] = sorted(_guide_files().keys())
    return out
