"""Architecture boundary: formal request path must not depend on lab assets.

The repo keeps synthetic/readonly/decision-card harnesses for evaluation. They
must not leak into the public consultation/research request path, and the
experiment API must stay operator-gated (never a second default chat engine).
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PUBLIC_ROUTES = [
    ROOT / "server/routes/chat.py",
    ROOT / "server/routes/chat_research_runs.py",
    ROOT / "server/routes/chat_review.py",
    ROOT / "server/routes/admissions_research_runs.py",
]

LAB_PREFIXES = (
    "server.agent.synthetic_",
    "server.agent.readonly_",
    "server.agent.decision_card_",
    "server.agent.native_taskrun_harness",
)


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
        elif isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
    return modules


def test_public_routes_do_not_import_lab_assets():
    for route in PUBLIC_ROUTES:
        assert route.exists(), route
        for module in _imported_modules(route):
            assert not module.startswith(LAB_PREFIXES), (route.name, module)
            assert module != "server.routes.agent_experiments", route.name


def test_agent_experiments_api_is_operator_gated_and_feature_gated():
    source = (ROOT / "server/routes/agent_experiments.py").read_text(encoding="utf-8")
    assert 'require_role("operator")' in source
    assert "ENABLE_SYNTHETIC_AGENT_EXPERIMENT" in source
    # It must be namespaced away from the public chat surface.
    assert "/api/v1/admin/agent-experiments" in source


def test_chat_route_delegates_gates_to_answer_gate_module():
    source = (ROOT / "server/routes/chat.py").read_text(encoding="utf-8")
    assert "from server.routes.answer_gate import" in source
    # The implementations now live in the dedicated module.
    assert "def _deterministic_gate_issues(" not in source
    assert "def _unsupported_numbers(" not in source


def test_formal_research_entrypoints_exist():
    for name in (
        "server/agent/research_supervisor.py",
        "server/agent/admissions_research_taskrun.py",
        "server/agent/admissions_deepagents.py",
    ):
        assert (ROOT / name).is_file(), name


FORMAL_RESEARCH_MODULES = [
    ROOT / "server/agent/research_supervisor.py",
    ROOT / "server/agent/admissions_research_taskrun.py",
    ROOT / "server/agent/admissions_deepagents.py",
]


def test_formal_research_engine_does_not_import_lab_assets():
    """The real Deep Agents research chain must never depend on synthetic labs."""
    for module_path in FORMAL_RESEARCH_MODULES:
        assert module_path.exists(), module_path
        for module in _imported_modules(module_path):
            assert not module.startswith(LAB_PREFIXES), (module_path.name, module)
            assert module != "scripts.seed_demo_data", module_path.name
            assert module != "server.routes.agent_experiments", module_path.name


def _module_level_imports(tree: ast.Module) -> set[str]:
    parents: dict[ast.AST, ast.AST] = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[child] = node
    modules: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Import | ast.ImportFrom):
            continue
        ancestor = parents.get(node)
        while ancestor is not None and not isinstance(ancestor, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
            ancestor = parents.get(ancestor)
        if ancestor is not None:
            # Import lives inside a function/lambda; allowed.
            continue
        if isinstance(node, ast.ImportFrom):
            if node.module:
                modules.add(node.module)
        else:
            modules.update(alias.name for alias in node.names)
    return modules


def test_server_runtime_has_no_import_time_eval_or_fixture_coupling():
    """Importing the server must not pull in eval benchmarks or the fixture script."""
    offenders: dict[str, list[str]] = {}
    for path in sorted((ROOT / "server").rglob("*.py")):
        modules = _module_level_imports(ast.parse(path.read_text(encoding="utf-8")))
        bad = sorted(
            module
            for module in modules
            if module == "scripts.seed_demo_data" or module == "benchmarks" or module.startswith("benchmarks.")
        )
        if bad:
            offenders[str(path.relative_to(ROOT))] = bad
    assert not offenders, offenders
