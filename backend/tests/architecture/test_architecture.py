"""Architecture guard-rails: the import direction between the layers.

::

    domain      <- application <- infrastructure
                                 <- interfaces
                        ^
                        |
                   composition

The tests parse the source with ``ast``; no application module is imported,
so nothing is executed and an illegal import fails even if it would crash at
runtime. Each failure names the offending file and import.
"""

from __future__ import annotations

import ast
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from backend.application import ports

BACKEND_ROOT = Path(__file__).resolve().parents[2]
IMPORT_ROOT = "backend"
LAYERS: tuple[str, ...] = (
    "domain",
    "application",
    "infrastructure",
    "interfaces",
    "composition",
    "core",
)
BANNED_IN_APPLICATION: tuple[str, ...] = (
    "fastapi",
    "starlette",
    "sqlalchemy",
    "redis",
    "celery",
    "kafka",
    "aiokafka",
    "openai",
    "httpx",
    "boto3",
    "botocore",
    "subprocess",
    "prometheus_client",
)
PORT_NAMES: tuple[str, ...] = (
    "EventRepositoryPort",
    "FindingRepositoryPort",
    "EnrichmentRepositoryPort",
    "TriageRepositoryPort",
    "EscalationRepositoryPort",
    "AuditRepositoryPort",
    "UserRepositoryPort",
    "OutboxRepositoryPort",
    "ProvisioningRepositoryPort",
    "UnitOfWork",
    "UnitOfWorkFactory",
    "MetricsPort",
    "CachePort",
    "HealthPort",
    "ContainerPort",
)
FORBIDDEN_CONSTRUCTOR_CALLS: tuple[str, ...] = (
    "commit",
    "rollback",
    "AsyncSession",
    "async_sessionmaker",
    "create_async_engine",
)


def layer_files(layer: str) -> list[Path]:
    return sorted((BACKEND_ROOT / layer).rglob("*.py"))


def _is_under(module: str, prefix: str) -> bool:
    return module == prefix or module.startswith(f"{prefix}.")


def _is_stdlib(module: str) -> bool:
    return module.split(".")[0] in sys.stdlib_module_names


def _module_name(path: Path) -> str:
    parts = [*path.relative_to(BACKEND_ROOT.parent).parts]
    parts[-1] = parts[-1].removesuffix(".py")
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def resolve_imports(tree: ast.Module, package: str) -> set[str]:
    """Absolute module names imported by ``tree``. Relative imports are resolved against ``package``."""
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package.split(".") if node.level else []
            if node.level > 1:
                base = base[: -(node.level - 1)]
            if node.module:
                base = [*base, *node.module.split(".")]
            prefix = ".".join(base)
            imported.add(prefix)
            imported.update(f"{prefix}.{alias.name}" for alias in node.names)
    return imported


def imports_of(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    package = (
        _module_name(path) if path.name == "__init__.py" else _module_name(path).rpartition(".")[0]
    )
    return resolve_imports(tree, package)


def _offending(layer: str, is_forbidden: Callable[[str], bool]) -> list[tuple[str, str]]:
    return [
        (str(path.relative_to(BACKEND_ROOT)), module)
        for path in layer_files(layer)
        for module in imports_of(path)
        if is_forbidden(module)
    ]


@pytest.mark.parametrize("layer", LAYERS)
def test_every_layer_is_a_package(layer: str) -> None:
    assert (BACKEND_ROOT / layer / "__init__.py").is_file()


@pytest.mark.parametrize(
    ("layer", "allowed"),
    [
        pytest.param("domain", ("backend.domain",), id="domain"),
        pytest.param("application", ("backend.application", "backend.domain"), id="application"),
    ],
)
def test_inner_layers_import_only_stdlib_and_their_own_layers(
    layer: str, allowed: tuple[str, ...]
) -> None:
    violations = _offending(
        layer,
        lambda module: not _is_stdlib(module)
        and not any(_is_under(module, prefix) for prefix in allowed),
    )

    assert violations == []


@pytest.mark.parametrize("module", BANNED_IN_APPLICATION)
def test_application_imports_no_framework_or_vendor_sdk(module: str) -> None:
    assert _offending("application", lambda imported: imported.split(".")[0] == module) == []


@pytest.mark.parametrize(
    ("layer", "forbidden"),
    [
        pytest.param(
            "infrastructure", ("backend.interfaces", "backend.composition"), id="infrastructure"
        ),
        pytest.param(
            "interfaces", ("backend.infrastructure", "backend.composition"), id="interfaces"
        ),
    ],
)
def test_adapters_and_interfaces_never_import_each_other_or_composition(
    layer: str, forbidden: tuple[str, ...]
) -> None:
    assert _offending(layer, lambda module: any(_is_under(module, f) for f in forbidden)) == []


def test_core_imports_no_layer() -> None:
    prefixes = tuple(f"{IMPORT_ROOT}.{layer}" for layer in LAYERS if layer != "core")

    assert _offending("core", lambda module: any(_is_under(module, p) for p in prefixes)) == []


def test_only_composition_imports_infrastructure() -> None:
    for layer in LAYERS:
        if layer in ("composition", "infrastructure"):
            continue
        assert (
            _offending(layer, lambda module: _is_under(module, f"{IMPORT_ROOT}.infrastructure"))
            == []
        )


def test_only_composition_imports_interfaces() -> None:
    for layer in LAYERS:
        if layer in ("composition", "interfaces"):
            continue
        assert (
            _offending(layer, lambda module: _is_under(module, f"{IMPORT_ROOT}.interfaces")) == []
        )


def test_use_cases_take_the_unit_of_work_from_application_ports() -> None:
    use_cases = BACKEND_ROOT / "application" / "use_cases"

    for path in sorted(use_cases.rglob("*.py")):
        if "UnitOfWork" not in path.read_text(encoding="utf-8"):
            continue
        imported = imports_of(path)
        assert any(
            _is_under(module, "backend.application.ports") for module in imported
        ), f"{path} must import UnitOfWork / UnitOfWorkFactory from backend.application.ports"


def test_the_concrete_unit_of_work_stays_inside_infrastructure() -> None:
    for layer in ("domain", "application", "interfaces", "core"):
        for path in layer_files(layer):
            assert "SqlAlchemyUnitOfWork" not in path.read_text(encoding="utf-8"), path


@pytest.mark.parametrize("name", PORT_NAMES)
def test_ports_are_typing_protocols(name: str) -> None:
    from typing import Protocol

    assert Protocol in getattr(ports, name).__mro__


def test_repository_ports_never_commit_or_open_sessions() -> None:
    """Static guard: a repository may receive a session, nothing more."""
    for path in sorted((BACKEND_ROOT / "infrastructure" / "repositories").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        called = {
            node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute | ast.Name)
        }
        assert not called & set(FORBIDDEN_CONSTRUCTOR_CALLS), path


def test_detector_resolves_relative_and_absolute_imports() -> None:
    tree = ast.parse(
        "import os\n"
        "from ...infrastructure import x\n"
        "from . import y\n"
        "from backend.application import ports\n"
        "from typing import Protocol\n"
    )

    imported = resolve_imports(tree, "backend.interfaces.api")

    assert imported == {
        "os",
        "backend.infrastructure",
        "backend.infrastructure.x",
        "backend.interfaces.api",
        "backend.interfaces.api.y",
        "backend.application",
        "backend.application.ports",
        "typing",
        "typing.Protocol",
    }


def test_detector_flags_an_illegal_import() -> None:
    tree = ast.parse("from backend.infrastructure.unit_of_work import SqlAlchemyUnitOfWork")
    imported = resolve_imports(tree, "backend.application.use_cases")

    assert any(_is_under(module, "backend.infrastructure") for module in imported)
