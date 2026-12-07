# 3dsmax-mcp

<p align="left">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./docs/images/logo-white.png">
    <img src="./docs/images/logo.png" alt="3dsmax-mcp logo" width="600">
  </picture>
</p>

<p align="left">
  <a href="#-english"><strong>English</strong></a> ·
  <a href="#-中文说明"><strong>中文说明</strong></a> ·
  <a href="docs/mx-sdk-reference.md">MX SDK Reference</a> ·
  <a href="docs/ADVANCED.md">Architecture & Build</a> ·
  <a href="LICENSE">MIT License</a>
</p>

---

## 🌐 English

A high-performance **Model Context Protocol (MCP)** server and native C++ bridge for controlling **Autodesk 3ds Max (2023–2027)** from AI agents (Claude, Cursor, Antigravity, Codex, OpenCode).

### Key Capabilities & Enhancements

- **Code Mode (~2k tokens vs ~103k):** Exposes a compact operational surface (`run_python`, `lookup_docs`, and 4 instance-routing tools) instead of flooding the context window with ~180 tool schemas.
- **Zero-IPC Offline Documentation (`lookup_docs`) & Bilingual Discovery:** Instant (<1 ms) batch manual lookup, offline `sdk.*` reference, bundled workflow guides, and **Chinese + English synonym/intent search** across all ~180 tools—works even while 3ds Max is rendering, busy, or closed.
- **O(1) In-Max Execution & Native UTF-8 Transport:** Server-side TTL-cached source stamps (`os.scandir`) eliminate per-call disk walks on 3ds Max's UI thread (~15 ms warm round-trip), with native UTF-8 serialization over the Named Pipe and in-process `mcp_bridge_call` (no 6× `\uXXXX` expansion on CJK names/paths).
- **Set-of-Mark (SoM) Spatial Viewport Annotation:** Pass `annotate=True` to `capture_viewport` / `mx.capture_viewport` to project 3D scene bounds into 2D image coordinates, overlaying numbered `[#id Name]` badges, 2D bounding boxes, `0.0..1.0` normalized border rulers (matching `pick_component` / `mx.pick`), and a World XYZ orientation triad, returning structured `marks` metadata alongside `raw_file`.
- **Session-Isolated Multi-Instance Routing & Live Progress:** Each MCP client session maintains an independent 3ds Max target binding and pipe channel (`select_max_instance` in one chat never hijacks another). Long-running operations stream live `notifications/progress` updates via `native:job_progress` and `mx.progress(...)`.
- **Atomic Undo & Direct SDK (`_mx`):** Everything a `run_python` script mutates (`mx.tools.*`, `sdk`, `rt`/`pymxs`) is wrapped in a single undo transaction (`script_hold`) and rolled back automatically on error.
- **Viewport Resilience:** Automatic in-process Nitrous paint flush before captures, auto-recovery when a closed `AGENT VIEWPORT` is reopened, and Python AABB framing fallback for procedural/boolean meshes.

### Quick Start

**Requirements:** Windows · Autodesk 3ds Max 2023–2027 · Python 3.13+

```powershell
# 1. Install dependencies (or use the bundled Python 3.13 runtime)
uv sync

# 2. Point local MCP clients (Antigravity / Claude / Cursor) to this checkout
python switch_clients.py --local

# 3. Verify all modules and live stdio MCP handshake
python tests/test_local_iterations.py
```

Manual MCP client entry (works cleanly with embedded Windows Python `._pth` runtimes):

```json
{
  "mcpServers": {
    "3dsmax-mcp": {
      "command": "C:\\Program Files\\3dsmax-mcp\\runtime\\python.exe",
      "args": ["C:\\path\\to\\3dsmax-mcp\\run_server.py"]
    }
  }
}
```

### Example: Parametric Modeling + SoM Visual Grounding

```python
arm = mx.box("折叠尺左臂", width=120, length=24, height=6, pos=(-50, 0, 0), pos_mode="ground")
mx.boolean(arm, operation="subtract", cutters=[
    {"name": "PivotHole", "shape": "cylinder", "size": [10, 10, 20], "pos": [0, 0, 3]}
])
cap = mx.capture_viewport(annotate=True, max_marks=12)
mx.show(cap)
result = {"marks": cap["marks"]}
```

---

## 🇨🇳 中文说明

面向 **Autodesk 3ds Max（2023–2027）** 的高性能 **Model Context Protocol (MCP)** 服务端与 C++ 原生桥接插件，支持 Claude、Cursor、Antigravity、Codex、OpenCode 等主流 AI 客户端。

### 核心架构与功能迭代亮点

- **Code Mode 极简上下文（~2k tokens）**：默认仅向模型暴露 `run_python`、`lookup_docs` 与 4 个多实例路由工具，避免 180+ 个工具 JSON Schema 挤占上下文窗口。
- **零 IPC 离线文档速查（`lookup_docs`）与中英文同义词检索**：无需占用 3ds Max 命名管道（渲染中或未启动 Max 也能毫秒级响应），支持批量查询多个工具完整签名、离线查阅 `sdk.*` 与内置工作流指南；`mx.find_tools` 内置中英文领域词库与同义词扩展（如直接搜索 `"布尔挖洞"`、`"穿模碰撞检测"`、`"视口空间标注"`）。
- **O(1) 主线程零扫盘热启动与原生 UTF-8 传输**：将模块热更新扫描移至外部服务端做 `os.scandir` + 2 秒 TTL 缓存，3ds Max 主线程热态调用零磁盘 I/O（完整往返 ~15 ms）；命名管道与进程内桥接全面启用原生 UTF-8，彻底消除中文路径与节点名的 `\uXXXX` 体积膨胀。
- **视口 Set-of-Mark（SoM）空间视觉标注**：调用 `capture_viewport(annotate=True)` 或 `mx.capture_viewport(annotate=True)` 时，自动将 3D 场景包围盒精准投影至图像平面，叠加防重叠 `[#序号 名称]` 标签、2D 像素框、边缘 `0.0..1.0` 归一化坐标刻度尺（直接对应 `pick_component` / `mx.pick` 坐标）与左下角世界 `XYZ` 三色轴向罗盘，并返回结构化 `marks` 坐标映射表。
- **多会话实例隔离与实时进度通知**：不同 MCP 会话拥有独立的目标 3ds Max 绑定槽位与管道通道，多开对话并发控制不同 Max 窗口互不抢占；长耗时任务自动对接 `native:job_progress` 与 `mx.progress(...)` 推送实时进度条。
- **跨 API 原子级 Undo 与微秒级 `_mx` SDK**：单次 `run_python` 脚本中混用的 `mx.tools.*`、`sdk`（nanobind C++ 绑定）与 `rt`/`pymxs` 修改统一包裹在一个撤销事务内，异常自动完整回滚。
- **视口稳定性加固**：进程内截图前自动刷新 Nitrous 缓冲，支持 `AGENT VIEWPORT` 异常关闭自动恢复以及布尔/程序化几何体框选兜底。

### 快速开始

**运行环境：** Windows · Autodesk 3ds Max 2023–2027 · Python 3.13+

```powershell
# 1. 同步 Python 依赖（或直接复用独立 Python 3.13 运行时）
uv sync

# 2. 一键将本机 AI 客户端（Antigravity / Claude / Cursor）接入本仓库
python switch_clients.py --local

# 3. 运行自动化验证套件（语法跨版本检查、双语检索、SoM 标注、多会话隔离与 stdio 握手）
python tests/test_local_iterations.py
```

如需恢复原版安装配置，执行：

```powershell
python switch_clients.py --restore
```

---

## License

Released under the [MIT License](LICENSE). Based on the open-source `3dsmax-mcp` architecture (`Copyright (c) 2025 Oğulcan Sarıca - clone.llc`) with independent feature extensions and engineering enhancements.
