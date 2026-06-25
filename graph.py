"""
The Deep Research Agent graph.

Flow (a CYCLIC graph — the key difference from a linear/DAG pipeline):

    plan -> search -> reflect --(gaps & iter < MAX)--> search   (loop back)
                         \\
                          --(sufficient OR iter == MAX)--> synthesize -> END

- plan       : decompose the question into sub-questions (Opus, structured out)
- search     : one web search per open question, each result summarized (Haiku)
- reflect    : gap analysis -> decide loop or finish (Opus, structured out)
- synthesize : write a cited markdown report from the gathered sources (Opus)

The reflection LOOP is bounded by MAX_ITERATIONS so it can never run forever.
"""

import os

from langchain_anthropic import ChatAnthropic
from langchain_tavily import TavilySearch
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from prompts import (
    PLAN_SYSTEM,
    REFLECT_SYSTEM,
    SUMMARY_SYSTEM,
    SYNTHESIZE_SYSTEM,
)
from state import ResearchState, Source

# --- configuration (overridable via .env) ---
REASONING_MODEL = os.getenv("REASONING_MODEL", "claude-opus-4-8")
SUMMARY_MODEL = os.getenv("SUMMARY_MODEL", "claude-haiku-4-5")
MAX_ITERATIONS = int(os.getenv("MAX_ITERATIONS", "3"))
RESULTS_PER_QUERY = 3

# Lazily-built model handles (created once, reused across nodes).
# NOTE: no temperature= — it's deprecated on the Claude 4.x models (Opus 4.8 /
# Haiku 4.5 reject it with a 400). They run at a fixed default instead.
_reasoner = ChatAnthropic(model=REASONING_MODEL)
_summarizer = ChatAnthropic(model=SUMMARY_MODEL)
_search_tool = TavilySearch(max_results=RESULTS_PER_QUERY)


# --- structured-output schemas (force the LLM to return clean data) ---
class Plan(BaseModel):
    sub_questions: list[str] = Field(
        description="3-5 focused, non-overlapping, web-searchable sub-questions."
    )


class Reflection(BaseModel):
    is_sufficient: bool = Field(
        description="True if gathered evidence can support a solid answer."
    )
    gaps: list[str] = Field(
        default_factory=list,
        description="1-3 follow-up search questions if not sufficient; else empty.",
    )


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------
def plan_node(state: ResearchState) -> dict:
    """Decompose the user's question into searchable sub-questions."""
    query = state["query"]
    planner = _reasoner.with_structured_output(Plan)
    plan: Plan = planner.invoke(
        [
            ("system", PLAN_SYSTEM),
            ("human", f"Research question:\n{query}"),
        ]
    )
    print(f"[plan] {len(plan.sub_questions)} sub-questions:")
    for q in plan.sub_questions:
        print(f"   - {q}")
    return {"sub_questions": plan.sub_questions, "iteration": 0}


def _summarize(content: str, sub_question: str) -> str:
    """Condense one raw result against its sub-question (cheap Haiku call)."""
    msg = _summarizer.invoke(
        [
            ("system", SUMMARY_SYSTEM),
            ("human", f"Sub-question: {sub_question}\n\nResult:\n{content[:4000]}"),
        ]
    )
    return msg.content.strip()


def search_node(state: ResearchState) -> dict:
    """Run a web search for each open question and summarize the results.

    First pass searches the plan's sub_questions; later passes search the
    `gaps` the reflector asked for. New sources are appended via the reducer.
    """
    iteration = state.get("iteration", 0)
    questions = state.get("gaps") or state.get("sub_questions", [])
    print(f"[search] round {iteration + 1}: {len(questions)} queries")

    new_sources: list[Source] = []
    for q in questions:
        try:
            raw = _search_tool.invoke({"query": q})
        except Exception as e:  # noqa: BLE001 — external API, degrade gracefully
            print(f"   ! search failed for '{q}': {e}")
            continue
        for r in raw.get("results", []):
            content = r.get("content", "")
            if not content:
                continue
            summary = _summarize(content, q)
            if summary.upper().startswith("NOT RELEVANT"):
                continue
            new_sources.append(
                Source(
                    url=r.get("url", ""),
                    title=r.get("title", ""),
                    content=content,
                    summary=summary,
                    sub_question=q,
                )
            )
    print(f"   + kept {len(new_sources)} relevant sources")
    return {"sources": new_sources, "iteration": iteration + 1}


def reflect_node(state: ResearchState) -> dict:
    """Gap analysis: is the evidence enough, or do we loop for more?"""
    query = state["query"]
    sources = state.get("sources", [])
    evidence = "\n\n".join(
        f"- ({s['sub_question']}) {s['summary']}" for s in sources
    )
    critic = _reasoner.with_structured_output(Reflection)
    verdict: Reflection = critic.invoke(
        [
            ("system", REFLECT_SYSTEM),
            (
                "human",
                f"Original question:\n{query}\n\n"
                f"Evidence gathered so far ({len(sources)} sources):\n{evidence}",
            ),
        ]
    )
    print(
        f"[reflect] sufficient={verdict.is_sufficient}"
        + (f", gaps={verdict.gaps}" if not verdict.is_sufficient else "")
    )
    return {"is_sufficient": verdict.is_sufficient, "gaps": verdict.gaps}


def synthesize_node(state: ResearchState) -> dict:
    """Write the final cited report from the gathered sources."""
    query = state["query"]
    sources = state.get("sources", [])
    numbered = "\n\n".join(
        f"[{i}] {s['title']} — {s['url']}\n{s['summary']}"
        for i, s in enumerate(sources, 1)
    )
    report = _reasoner.invoke(
        [
            ("system", SYNTHESIZE_SYSTEM),
            (
                "human",
                f"Question:\n{query}\n\nNumbered sources:\n{numbered}",
            ),
        ]
    )
    print(f"[synthesize] report written from {len(sources)} sources")
    return {"final_report": report.content}


# ---------------------------------------------------------------------------
# Routing (the conditional edge that creates the loop)
# ---------------------------------------------------------------------------
def route_after_reflect(state: ResearchState) -> str:
    """Decide: loop back to search for more, or move on to synthesis."""
    iteration = state.get("iteration", 0)
    if state.get("is_sufficient"):
        print(f"[route] evidence sufficient after round {iteration} -> synthesize")
        return "synthesize"
    if iteration >= MAX_ITERATIONS:
        print(f"[route] hit MAX_ITERATIONS={MAX_ITERATIONS} -> synthesize anyway")
        return "synthesize"
    print(f"[route] gaps remain after round {iteration} -> LOOP back to search")
    return "search"


def build_app():
    """Wire the nodes and edges into a compiled LangGraph app."""
    g = StateGraph(ResearchState)
    g.add_node("plan", plan_node)
    g.add_node("search", search_node)
    g.add_node("reflect", reflect_node)
    g.add_node("synthesize", synthesize_node)

    g.add_edge(START, "plan")
    g.add_edge("plan", "search")
    g.add_edge("search", "reflect")
    g.add_conditional_edges(
        "reflect",
        route_after_reflect,
        {"search": "search", "synthesize": "synthesize"},
    )
    g.add_edge("synthesize", END)
    return g.compile()
