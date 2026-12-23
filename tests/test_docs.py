"""The commands and links in the user-facing documents stay valid (Stage 8c)."""
from __future__ import annotations

import re
import shlex
from pathlib import Path

import pytest

from f1sim.cli.main import build_parser
from f1sim.data.datasets import DATASETS

ROOT = Path(__file__).resolve().parents[1]
DOCS = ("README.md", "docs/USER_GUIDE.md", "templates/README.md")


def commands(text: str) -> list[str]:
    """Every `uv run f1sim ...` in a code block or in backticks."""
    return re.findall(r"(?:^ *|`)uv run f1sim ([^`\n]+)", text, flags=re.M)


@pytest.mark.parametrize("name", DOCS)
def test_every_documented_command_parses(name):
    found = commands((ROOT / name).read_text(encoding="utf-8"))
    assert found, f"{name} documents no command"
    for line in found:
        if line.split() and "--help" in line:
            continue                                    # argparse prints help and exits
        try:
            args = build_parser().parse_args(shlex.split(line))
        except SystemExit:
            pytest.fail(f"{name}: `f1sim {line}` does not parse")
        assert callable(getattr(args, "func", None)), f"{name}: `f1sim {line}` is not a complete command"


def slug(heading: str) -> str:
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


@pytest.mark.parametrize("name", DOCS)
def test_every_link_leads_somewhere(name):
    path = ROOT / name
    text = path.read_text(encoding="utf-8")
    for target in re.findall(r"\]\(([^)\s]+)\)", text):
        if target.startswith("https://"):
            continue
        file, _, anchor = target.partition("#")
        other = (path.parent / file).resolve() if file else path
        assert other.exists(), f"{name}: {target}"
        if anchor:
            headings = {slug(h) for h in re.findall(r"^#+ (.+)$", other.read_text(encoding="utf-8"), flags=re.M)}
            assert anchor in headings, f"{name}: {target}"


def test_the_guide_says_what_every_import_does():
    guide = (ROOT / "docs/USER_GUIDE.md").read_text(encoding="utf-8")
    assert [d for d in DATASETS if f"`{d}`" not in guide] == []
