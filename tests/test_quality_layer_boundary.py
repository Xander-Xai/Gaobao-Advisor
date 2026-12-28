"""Architecture boundary: the shared ``quality/`` library must not import ``server/``.

``quality/`` is standalone. Server callers inject provider governance and usage
observation, so the shared quality package never depends on the server layer.
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _module_level_imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
        elif isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
    return modules


def _all_imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
        elif isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
    return modules


def _is_server_module(module: str) -> bool:
    return module == "server" or module.startswith("server.")


def test_quality_judge_router_has_no_top_level_server_import() -> None:
    path = ROOT / "quality/judge/judge_router.py"
    assert path.exists(), path
    offenders = sorted(module for module in _module_level_imports(path) if _is_server_module(module))
    assert not offenders, offenders


def test_quality_package_does_not_import_server() -> None:
    offenders: dict[str, list[str]] = {}
    for path in sorted((ROOT / "quality").rglob("*.py")):
        bad = sorted(module for module in _all_imports(path) if _is_server_module(module))
        if bad:
            offenders[str(path.relative_to(ROOT))] = bad
    assert not offenders, offenders
