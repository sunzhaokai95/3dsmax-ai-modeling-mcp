# 发布任务：把本地 3dsmax-mcp 推送到我的 GitHub（给执行 Agent 的指令）

## 占位符（执行前由用户填写，未填写则先向用户询问，不要猜测）

- `GITHUB_USER` = ______（GitHub 用户名）
- `REPO_NAME` = ______（仓库名，默认 `3dsmax-mcp`）
- `AUTHOR_NAME` = ______（提交与署名用的名字）
- `AUTHOR_EMAIL` = ______（提交邮箱，可用 GitHub noreply 邮箱）

## 项目位置

`E:\折叠尺项目文件夹\3dmax-mcp`（Windows，PowerShell）

## 硬性规则

1. **不得删除或改写 `LICENSE` 中的原作者行**：`Copyright (c) 2025 Oğulcan Sarıca - clone.llc`。这是 MIT 协议的要求。只能在它**下面另起一行**追加用户自己的版权行。
2. 不得在任何文件里声称整个项目是从零原创。README 已有合规的 License 说明，保持原样。
3. 不得提交下列内容：`.backups/`、`scene_assets/`、`*.max`、`__pycache__/`、`.venv/`、`native/bin/` 里的二进制、`maxmcp/inmax/site/cp*/` 目录。`.gitignore` 已配置，提交前用 `git status` 复核。
4. 不得把任何 token、密码写进仓库或命令行历史。认证走浏览器登录或 Git Credential Manager。
5. 没有用户确认，不要强制推送（`--force`），也不要推送到别人的仓库。

## 步骤

### 0. 检查环境

```powershell
$git = 'C:\Program Files\Git\cmd\git.exe'
& $git --version
cd 'E:\折叠尺项目文件夹\3dmax-mcp'
```

### 1. 补充署名

编辑 `LICENSE`，在原版权行下面追加：

```
Copyright (c) 2026 <AUTHOR_NAME>
```

编辑 `pyproject.toml`：

- `authors` 改为 `[{ name = "<AUTHOR_NAME>", email = "<AUTHOR_EMAIL>" }]`
- `[project.urls]` 中的 Homepage / Repository / Issues / Changelog 都改为 `https://github.com/<GITHUB_USER>/<REPO_NAME>` 对应路径

### 2. 设置 Git 身份并初始化

```powershell
& $git config user.name  "<AUTHOR_NAME>"
& $git config user.email "<AUTHOR_EMAIL>"
& $git init -b main
```

### 3. 分批提交

每次提交前先 `git add` 指定文件，再 `git status` 核对。

| 序号 | 提交信息 | 包含文件 |
|---|---|---|
| 1 | `chore: baseline project layout` | 除下列各步骤之外的所有被 `.gitignore` 放行的文件 |
| 2 | `perf: cache source stamp server-side, native UTF-8 transport` | `maxmcp/tools/system/python_api.py`、`maxmcp/inmax/runner.py`、`maxmcp/inmax/client.py`、`maxmcp/core/max_client.py`（UTF-8 发送部分）、`run_server.py` |
| 3 | `feat: bilingual tool search and offline lookup_docs` | `maxmcp/core/search_lexicon.py`、`maxmcp/registry.py`、`maxmcp/tools/system/docs.py`、`maxmcp/profiles.py`、`maxmcp/server.py`（lookup_docs 注册部分） |
| 4 | `feat: Set-of-Mark viewport annotation` | `maxmcp/tools/viewport/_som_overlay.py`、`maxmcp/tools/viewport/viewport.py`、`maxmcp/mx/view.py` |
| 5 | `feat: per-session Max routing and progress notifications` | `maxmcp/core/session_scope.py`、`maxmcp/core/jobs.py`、`maxmcp/tools/system/routing.py`、`maxmcp/mx/_runtime.py`、`maxmcp/mx/__init__.py`、`maxmcp/server.py` |
| 6 | `docs: bilingual README, skill guide, client switcher, tests` | `README.md`、`skills/3dsmax-mcp-dev/SKILL.md`、`switch_clients.py`、`tests/test_local_iterations.py`、`LICENSE`、`pyproject.toml`、`.gitignore` |

若某些文件在多个提交里都被改过，允许把它们并入最先出现的那次提交，不必拆分 hunk。

### 4. 提交前自检

```powershell
& $git status --short
& $git ls-files | Select-String -Pattern '\.backups|scene_assets|\.max$|native/bin/.*\.(gup|pyd)|inmax/site/cp'
```

第二条命令必须**没有任何输出**，否则先 `git rm --cached` 这些文件再提交。

再运行一次测试：

```powershell
& 'C:\Program Files\3dsmax-mcp\runtime\python.exe' tests\test_local_iterations.py
```

必须看到 `ALL 5 VERIFICATION SUITES PASSED SUCCESSFULLY!`。

### 5. 推送

用户需先在 GitHub 网页创建**空仓库** `<GITHUB_USER>/<REPO_NAME>`（不要勾选 README、.gitignore、License）。

```powershell
& $git remote add origin https://github.com/<GITHUB_USER>/<REPO_NAME>.git
& $git push -u origin main
```

推送时会弹出浏览器授权窗口，让用户自己完成登录。

### 6. 回报

向用户汇报：

- 最终提交列表（`git log --oneline`）
- 仓库地址
- 提交前自检的结果
- 哪些步骤需要用户手动处理
