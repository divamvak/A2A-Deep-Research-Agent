"""
Command-line entry point for the Deep Research Agent.

Usage:
    .venv/bin/python main.py "your research question"
    .venv/bin/python main.py            # prompts for the question

The report is printed and also saved to reports/ (gitignored).
"""

import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()  # ANTHROPIC_API_KEY, TAVILY_API_KEY, LangSmith vars

from graph import build_app  # noqa: E402 — must load env before model init

ROOT = Path(__file__).parent
REPORTS_DIR = ROOT / "reports"


def main() -> None:
    query = " ".join(sys.argv[1:]).strip() or input("Research question: ").strip()
    if not query:
        print("No question given. Exiting.")
        return

    app = build_app()
    print(f"\n=== Researching: {query} ===\n")
    result = app.invoke({"query": query})

    report = result.get("final_report", "(no report produced)")
    print("\n" + "=" * 70 + "\n")
    print(report)

    REPORTS_DIR.mkdir(exist_ok=True)
    slug = "".join(c if c.isalnum() else "-" for c in query.lower())[:50].strip("-")
    out = REPORTS_DIR / f"{datetime.now():%Y%m%d-%H%M%S}-{slug}.md"
    out.write_text(f"# {query}\n\n{report}\n", encoding="utf-8")
    print(f"\n[saved] {out}")


if __name__ == "__main__":
    main()
