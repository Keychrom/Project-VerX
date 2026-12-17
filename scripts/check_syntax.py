import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXCLUDED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    "build",
    "dist",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
}


def iter_python_files():
    for path in sorted(ROOT.rglob("*.py")):
        rel_parts = path.relative_to(ROOT).parts
        if any(part in EXCLUDED_DIRS for part in rel_parts):
            continue
        yield path


def main():
    failed = 0
    for path in iter_python_files():
        try:
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            print(f"OK {path.relative_to(ROOT)}")
        except SyntaxError as e:
            failed += 1
            print(f"NG {path.relative_to(ROOT)}: {e}")
    if failed:
        print(f"\n{failed} file(s) failed")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
