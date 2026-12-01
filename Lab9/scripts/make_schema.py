# -*- coding: utf-8 -*-
"""Будує PNG-схему графа з docs/graph_schema.dot (graphviz)."""
import subprocess
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"


def main() -> None:
    dot = DOCS / "graph_schema.dot"
    png = DOCS / "graph_schema.png"
    subprocess.run(["dot", "-Tpng", "-o", str(png), str(dot)], check=True)
    print(png)


if __name__ == "__main__":
    main()
