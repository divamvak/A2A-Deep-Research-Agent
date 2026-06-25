"""
Shared state for the Deep Research Agent.

In LangGraph the State is the single object every node reads from and writes
to. A node returns a *partial* dict; LangGraph merges it into the state. For
most keys "merge" means "overwrite", but for keys annotated with a reducer it
means "combine". We use a reducer for `sources` because the search node runs
repeatedly (once per reflection loop) and each pass must ADD to what we already
collected, not replace it.
"""

from operator import add
from typing import Annotated, TypedDict


class Source(TypedDict):
    """One piece of evidence gathered from the web."""

    url: str
    title: str
    content: str          # raw snippet returned by the search tool
    summary: str          # Haiku-condensed, query-relevant summary
    sub_question: str     # which sub-question this source was found for


class ResearchState(TypedDict, total=False):
    """The graph's working memory for a single research run.

    total=False so nodes may return only the keys they touch.
    """

    # --- inputs ---
    query: str                              # the user's research question

    # --- planning ---
    sub_questions: list[str]                # decomposed angles to investigate

    # --- evidence (accumulated across loop iterations via the `add` reducer) ---
    sources: Annotated[list[Source], add]   # every source ever gathered

    # --- reflection / loop control ---
    iteration: int                          # how many search rounds we've done
    gaps: list[str]                         # follow-up questions the reflector wants
    is_sufficient: bool                     # reflector's verdict: stop or loop?

    # --- output ---
    final_report: str                       # the cited markdown report
