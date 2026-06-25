"""
Render the agent's graph to graph.png so the cyclic structure is visible.

Run:  .venv/bin/python make_graph.py
"""

from pathlib import Path

from graph import build_app

OUT = Path(__file__).parent / "graph.png"


def main() -> None:
    app = build_app()
    png = app.get_graph().draw_mermaid_png()
    OUT.write_bytes(png)
    print(f"[saved] {OUT}")


if __name__ == "__main__":
    main()
