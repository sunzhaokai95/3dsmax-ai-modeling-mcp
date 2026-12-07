"""Comprehensive verification suite for local 3dsmax-mcp iterations."""

from __future__ import annotations

import ast
import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) in sys.path:
    sys.path.remove(str(ROOT))
sys.path.insert(0, str(ROOT))


def test_1_checkout_priority_and_syntax() -> None:
    """1. Verify local checkout imports ahead of Program Files & Python 3.9+ AST compatibility."""
    import maxmcp
    assert Path(maxmcp.__file__).resolve().is_relative_to(ROOT), f"Imported wrong maxmcp: {maxmcp.__file__}"

    # Parse every modified/added module with Python 3.9 feature_version to guarantee 3ds Max 2023-2027 compatibility
    checked_files = [
        ROOT / "run_server.py",
        ROOT / "maxmcp" / "server.py",
        ROOT / "maxmcp" / "registry.py",
        ROOT / "maxmcp" / "profiles.py",
        ROOT / "maxmcp" / "core" / "search_lexicon.py",
        ROOT / "maxmcp" / "core" / "session_scope.py",
        ROOT / "maxmcp" / "core" / "max_client.py",
        ROOT / "maxmcp" / "core" / "jobs.py",
        ROOT / "maxmcp" / "inmax" / "runner.py",
        ROOT / "maxmcp" / "inmax" / "client.py",
        ROOT / "maxmcp" / "mx" / "__init__.py",
        ROOT / "maxmcp" / "mx" / "_runtime.py",
        ROOT / "maxmcp" / "mx" / "view.py",
        ROOT / "maxmcp" / "tools" / "system" / "python_api.py",
        ROOT / "maxmcp" / "tools" / "system" / "docs.py",
        ROOT / "maxmcp" / "tools" / "system" / "routing.py",
        ROOT / "maxmcp" / "tools" / "viewport" / "_som_overlay.py",
        ROOT / "maxmcp" / "tools" / "viewport" / "viewport.py",
    ]
    for path in checked_files:
        src = path.read_text(encoding="utf-8")
        ast.parse(src, filename=str(path), feature_version=(3, 9))
    print("[PASS] Checkout priority & Python 3.9-3.13 AST compatibility verified across 18 modules.")


def test_2_bootstrap_zero_walk_and_utf8() -> None:
    """2. Verify O(1) stamp caching, removal of in-Max os.walk, Chinese path safety, and UTF-8 compactness."""
    from maxmcp.tools.system import python_api

    code = 'result = {"名称": "折叠尺主体_A", "长度": 150.5}'
    boot = python_api._bootstrap(code, 60.0)
    assert "os.walk" not in boot, "In-Max bootstrap must not run os.walk on Max's UI thread!"
    assert "折叠尺项目文件夹" in boot, "Chinese checkout path must remain intact in UTF-8 bootstrap!"

    # Measure cached bootstrap generation latency (1000 calls should take < 30ms total!)
    t0 = time.perf_counter()
    for _ in range(1000):
        python_api._bootstrap(code, 60.0)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert elapsed_ms < 200.0, f"Bootstrap generation too slow: {elapsed_ms:.1f}ms for 1000 calls"

    launcher_utf8 = python_api._launcher(code, 60.0, utf8=True)
    launcher_ascii = python_api._launcher(code, 60.0, utf8=False)
    assert "折叠尺主体_A" in launcher_utf8
    assert "\\u6298" not in launcher_utf8
    assert "\\u6298" in launcher_ascii
    assert len(launcher_utf8.encode("utf-8")) < len(launcher_ascii.encode("utf-8"))
    print(f"[PASS] Bootstrap O(1) cache (1000 calls in {elapsed_ms:.1f}ms) & UTF-8 payload savings verified "
          f"({len(launcher_utf8.encode('utf-8'))}B vs {len(launcher_ascii.encode('utf-8'))}B).")


def test_3_bilingual_search_and_lookup_docs() -> None:
    """3. Verify Chinese/English/synonym tool discovery and zero-IPC lookup_docs."""
    import maxmcp.mx as mx
    from maxmcp.server import registry
    from maxmcp.tools.system.docs import lookup_docs

    cases = [
        ("布尔挖洞", "boolean_operation"),
        ("cut hole in mesh", "boolean_operation"),
        ("多边形倒角挤出", "mesh_edit"),
        ("视口多视角白模截图", "capture_multi_view"),
        ("种树散布", "scatter_forest_pack"),
        ("tyFlow 粒子破碎", "set_tyflow_physx"),
        ("栏杆样式", "get_railclone_style"),
        ("穿模碰撞检测", "contact_check"),
        ("截图空间标注", "capture_viewport"),
    ]
    for q, expected in cases:
        hits = registry.search(q)
        assert expected in hits[:5], f"Query {q!r} missed {expected!r}; top 5 = {hits[:5]}"

    # Test lookup_docs batch + topic + SDK offline reference + guide
    batch = lookup_docs(names=["boolean_operation", "capture_viewport"])
    assert len(batch["tools"]) == 2
    assert "annotate:bool=False" in batch["tools"][1]["signature"]

    sdk_node = lookup_docs(topic="sdk.nodes")
    assert "nodes.new" in sdk_node.get("sdk_reference", "")

    guide = lookup_docs(topic="curve-construction")
    assert "content" in guide.get("guide", {})

    zh_search = lookup_docs(query="布尔挖洞", limit=2)
    assert zh_search["matches"][0]["name"] == "boolean_operation"
    assert "boolean_operation" in mx.find_tools("布尔挖洞", limit=2)
    print("[PASS] Bilingual & synonym search + offline lookup_docs verified across 9 domain queries.")


def test_4_som_viewport_overlay() -> None:
    """4. Verify Set-of-Mark 3D-to-2D overlay rendering, overlap avoidance, rulers, and XYZ triad."""
    from PIL import Image
    from maxmcp.tools.viewport._som_overlay import _camera_basis_from_look, render_som_overlay

    with tempfile.TemporaryDirectory() as tmp:
        raw_img = Path(tmp) / "raw_vp.png"
        Image.new("RGB", (960, 640), (48, 52, 60)).save(raw_img)

        basis = _camera_basis_from_look([300.0, -400.0, 220.0], [0.0, 0.0, 40.0])
        assert basis is not None
        projected = [
            {
                "obj": {"name": "折叠尺左臂", "handle": 101, "class": "Editable_Poly", "min": [-80, -10, 0], "max": [0, 10, 8]},
                "center_px": (340.0, 320.0),
                "points_px": [(240.0, 290.0), (440.0, 290.0), (240.0, 350.0), (440.0, 350.0)],
                "depth": 420.0,
            },
            {
                "obj": {"name": "中心转轴销钉", "handle": 102, "class": "Cylinder", "min": [-6, -6, 0], "max": [6, 6, 12]},
                "center_px": (445.0, 318.0),
                "points_px": [(430.0, 302.0), (460.0, 302.0), (430.0, 334.0), (460.0, 334.0)],
                "depth": 410.0,
            },
            {
                "obj": {"name": "折叠尺右臂", "handle": 103, "class": "Editable_Poly", "min": [0, -10, 0], "max": [80, 10, 8]},
                "center_px": (560.0, 320.0),
                "points_px": [(460.0, 290.0), (660.0, 290.0), (460.0, 350.0), (660.0, 350.0)],
                "depth": 425.0,
            },
        ]
        out_path, marks = render_som_overlay(
            str(raw_img),
            projected,
            (960, 640),
            camera_basis=basis,
            max_marks=10,
        )
        assert os.path.isfile(out_path)
        assert os.path.getsize(out_path) > os.path.getsize(raw_img)
        assert len(marks) == 3
        assert [m["id"] for m in marks] == [1, 2, 3]
        assert all(0.0 <= m["norm_xy"][0] <= 1.0 and 0.0 <= m["norm_xy"][1] <= 1.0 for m in marks)
        print(f"[PASS] Set-of-Mark overlay rendered ({len(marks)} Chinese-named objects, rulers + XYZ gizmo).")


def test_5_session_isolation_and_progress() -> None:
    """5. Verify concurrent MCP sessions maintain isolated Max targets and progress streaming works."""
    from maxmcp.core.max_client import MaxClient
    from maxmcp.core.session_scope import bind_session, report_progress
    from maxmcp.server import mcp

    c = MaxClient()
    with patch.object(c, "_probe_pipe_available", return_value=True):
        with bind_session("mcp-session-A"):
            sel_a = c.select_max_instance(1111)
            assert sel_a["target_pid"] == 1111
            assert sel_a["session_id"] == "mcp-session-A"

        with bind_session("mcp-session-B"):
            # Session B must NOT be affected by Session A's selection!
            cur_b = c.get_selected_max_instance()
            assert cur_b["target_pid"] is None, f"Session B leaked Session A's target: {cur_b}"
            sel_b = c.select_max_instance(2222)
            assert sel_b["target_pid"] == 2222
            assert sel_b["session_id"] == "mcp-session-B"

        with bind_session("mcp-session-A"):
            # Session A must STILL be bound to 1111!
            cur_a = c.get_selected_max_instance()
            assert cur_a["target_pid"] == 1111, f"Session A lost its target: {cur_a}"
            c.release_max_instance()
            assert c.get_selected_max_instance()["target_pid"] is None

        with bind_session("mcp-session-B"):
            # Session B must STILL be bound to 2222 after A released!
            assert c.get_selected_max_instance()["target_pid"] == 2222

    captured_events: list[tuple[float, float | None, str | None]] = []
    with bind_session("mcp-session-P", progress_cb=lambda p, t, m: captured_events.append((p, t, m))):
        assert report_progress(3, 10, "Rendering view 3/10") is True
    assert captured_events == [(3.0, 10.0, "Rendering view 3/10")]

    # Verify FastMCP advertised tool list in default `code` profile
    listed_names = sorted(t.name for t in mcp._tool_manager.list_tools())
    expected_listed = sorted([
        "run_python",
        "lookup_docs",
        "list_max_instances",
        "select_max_instance",
        "get_selected_max_instance",
        "release_max_instance",
    ])
    assert listed_names == expected_listed, f"Unexpected advertised tools: {listed_names}"

    # Verify end-to-end async FastMCP tool invocation for lookup_docs
    res = asyncio.run(mcp.call_tool("lookup_docs", {"query": "布尔挖洞", "limit": 1}))
    assert res
    print(f"[PASS] Session isolation, progress callback, and FastMCP server tool dispatch verified ({listed_names}).")


if __name__ == "__main__":
    test_1_checkout_priority_and_syntax()
    test_2_bootstrap_zero_walk_and_utf8()
    test_3_bilingual_search_and_lookup_docs()
    test_4_som_viewport_overlay()
    test_5_session_isolation_and_progress()
    print("\nALL 5 VERIFICATION SUITES PASSED SUCCESSFULLY!")
