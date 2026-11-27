"""docs/ARCHITECTURE.md must stay in sync with the code.

Every module in src/aqp/, platform/ and every test file must be mentioned by its repo-relative path.
If this fails: add the new component to the diagram + table in docs/ARCHITECTURE.md (or remove the stale one).
"""
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
DOC = PROJECT / "docs" / "ARCHITECTURE.md"
NOT_COMPONENTS = {"__init__.py", "__main__.py", "conftest.py"}


def code_files():
    roots = [PROJECT / "src" / "aqp", PROJECT / "platform", PROJECT / "tests"]
    for root in roots:
        if root.exists():
            for p in root.rglob("*.py"):
                if p.name not in NOT_COMPONENTS and "__pycache__" not in p.parts:
                    yield p.relative_to(PROJECT).as_posix()


def test_every_script_is_documented():
    text = DOC.read_text(encoding="utf-8")
    missing = [f for f in code_files() if f not in text]
    assert not missing, f"docs/ARCHITECTURE.md does not mention: {missing}"


def test_no_stale_built_components():
    # rows marked 🟩 in the component table must point to files that exist
    text = DOC.read_text(encoding="utf-8")
    stale = []
    for line in text.splitlines():
        if line.startswith("|") and "🟩" in line.split("|")[-2]:
            path = line.split("|")[2].strip().split("`")[1] if "`" in line.split("|")[2] else ""
            if path.endswith(".py") and not (PROJECT / path).exists():
                stale.append(path)
    assert not stale, f"docs/ARCHITECTURE.md marks as built but file is missing: {stale}"


def test_no_old_layout_paths():
    # 2026-11-26: analysis/ -> src/, then the project was renamed (it serves 4 courses, not only Hanoi).
    # Old names must not come back. HANOI_BBOX / HANOI_CENTER stay: they really mean Hanoi.
    current = DOC.read_text(encoding="utf-8").split("## 6. Nhật ký")[0]  # the change log keeps history
    text = current + (PROJECT / "README.md").read_text(encoding="utf-8")
    old_names = ("analysis/src", "analysis/tests", "analysis/docs", "platform/ingest/openaq_inventory.py",
                 "hanoi" + "_aq", "hanoi" + "-aq", "HANOI" + "_AQ_", "hanoi" + "-air-quality")
    old = [p for p in old_names if p in text]
    assert not old, f"old paths or names still referenced: {old}"


def test_no_old_package_name_in_code():
    old = ("hanoi" + "_aq", "HANOI" + "_AQ_")
    files = [*(PROJECT / "src").rglob("*.py"), *(PROJECT / "tests").rglob("*.py"),
             PROJECT / "Dockerfile", PROJECT / "compose.yaml", PROJECT / "pyproject.toml"]
    bad = [p.relative_to(PROJECT).as_posix() for p in files  # Dockerfile/compose are not inside the test image
           if p.exists() and any(o in p.read_text(encoding="utf-8") for o in old)]
    assert not bad, f"old package name in: {bad}"
