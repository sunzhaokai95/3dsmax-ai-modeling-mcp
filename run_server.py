"""Local development launcher for 3dsmax-mcp.

Works seamlessly with the embedded Windows Python runtime (`python313._pth`), which
ignores PYTHONPATH: inserts this checkout at `sys.path[0]` ahead of `Lib/site-packages`
so all local edits in `maxmcp/` take effect immediately while reusing runtime dependencies.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = str(Path(__file__).resolve().parent)
if ROOT in sys.path:
    sys.path.remove(ROOT)
sys.path.insert(0, ROOT)

for _mod in [k for k in list(sys.modules) if k == "maxmcp" or k.startswith("maxmcp.")]:
    del sys.modules[_mod]

from maxmcp.server import main  # noqa: E402

if __name__ == "__main__":
    main()
