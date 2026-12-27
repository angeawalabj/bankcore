"""
Tests — Day 29: the decisions that can check themselves
"""

import ast
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
ADR  = ROOT / "docs" / "adr"
PAGES = sorted(ADR.glob("ADR-*.md"))


def imported_modules(path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            yield node.module


def test_adr_001_standard_library_only():
    allowed = set(sys.stdlib_module_names) | {"bankcore"}
    files   = [*(ROOT / "src").rglob("*.py"), *(ROOT / "docker").rglob("*.py")]
    assert files
    intruders = {
        (str(path.relative_to(ROOT)), module)
        for path in files for module in imported_modules(path)
        if module.split(".")[0] not in allowed
    }
    assert intruders == set()


def test_adr_004_dependencies_point_inwards():
    """The domain knows nobody; the application does not know the infrastructure."""
    forbidden = {
        "domain":      ("application", "infrastructure", "presentation", "services"),
        "application": ("infrastructure", "presentation"),
    }
    for layer, others in forbidden.items():
        for path in (ROOT / "src" / "bankcore" / layer).rglob("*.py"):
            for module in imported_modules(path):
                assert not module.startswith(tuple(f"bankcore.{o}" for o in others)), (path, module)


def test_adr_005_one_place_draws_identifiers():
    shortened = [
        str(path) for path in (ROOT / "src").rglob("*.py")
        if path.name != "tracer.py"   # trace numbers are only read by people
        and re.search(r"uuid4\(\)\)?(\.hex)?\)?\[:", path.read_text(encoding="utf-8"))
    ]
    assert shortened == []


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_every_decision_is_listed_and_has_a_status(page):
    assert f"({page.name})" in (ADR / "README.md").read_text(encoding="utf-8")
    assert "**Statut :**" in page.read_text(encoding="utf-8")


def test_links_between_decisions_lead_somewhere():
    for page in ADR.glob("*.md"):
        for link in re.findall(r"\]\(([^)#:]+)\)", page.read_text(encoding="utf-8")):
            assert (page.parent / link).exists(), (page.name, link)
