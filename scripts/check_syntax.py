import ast
from pathlib import Path


FILES = [
    Path("verx.py"),
    Path("VERX/extensions/sample_extension.py"),
]


for path in FILES:
    source = path.read_text(encoding="utf-8")
    ast.parse(source, filename=str(path))
    print(f"OK {path}")
