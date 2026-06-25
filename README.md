# A2A Deep Research Agent

An autonomous research agent built with **plain LangGraph**, exposed over the
**A2A (Agent2Agent) protocol** so other agents can discover it and delegate
research tasks over the network.

Give it a question; it plans, searches the web, **reflects on what's missing,
loops back to search again**, and finally writes a cited markdown report.

Two things this project demonstrates:

1. The **reflection loop** — a *cyclic* graph with a bounded conditional edge —
   which is what separates a "deep" research agent from a one-shot RAG pipeline.
2. **Agent-as-a-service over A2A** — the *same* graph, wrapped (without changing
   its logic) as an A2A server with an Agent Card, Task lifecycle and streaming,
   plus a small orchestrator client that delegates to it. See
   [A2A interface](#a2a-interface) and [`a2a_service/`](a2a_service/README.md).

Where MCP standardises agent → *tool*, A2A standardises agent → *agent*.

## Graph

![graph](graph.png)

```
plan -> search -> reflect --(gaps & iter < MAX)--> search   (loop back)
                     \
                      --(sufficient OR iter == MAX)--> synthesize -> END
```

| Node | Model | Role |
|------|-------|------|
| `plan` | Opus | Decompose the question into 3-5 searchable sub-questions |
| `search` | Haiku | One web search per open question; summarize each result |
| `reflect` | Opus | Gap analysis — decide whether to loop or finish |
| `synthesize` | Opus | Write a cited report from the gathered sources |

The loop is bounded by `MAX_ITERATIONS` (default 3) so it can never run forever.

## Key LangGraph concepts demonstrated

- **Cyclic graph** via `add_conditional_edges` routing back to an earlier node.
- **Loop control** with an iteration counter + a hard `MAX_ITERATIONS` guard.
- **State reducer** (`Annotated[list, add]`) so each search round *accumulates*
  sources instead of overwriting them.
- **Structured output** (`with_structured_output`) for clean plan / reflection
  data instead of fragile text parsing.
- **Model tiering** — expensive reasoning (Opus) vs cheap high-volume work
  (Haiku summaries).

## Setup

```bash
uv venv .venv
uv pip install --python .venv/bin/python -r requirements.txt
cp .env.example .env   # then fill in ANTHROPIC_API_KEY and TAVILY_API_KEY
```

## Usage

```bash
.venv/bin/python main.py "What are the tradeoffs of MCP vs A2A for agents?"
```

The report is printed and saved to `reports/` (gitignored).

## Observability

Set the LangSmith variables in `.env` to trace every run — especially useful
here to *see how many times the reflection loop fired*.

## Files

| File | Purpose |
|------|---------|
| `state.py` | The shared `ResearchState` (with the `sources` reducer) |
| `prompts.py` | System prompts for each node |
| `graph.py` | Nodes + `build_app()` (the graph wiring) |
| `main.py` | CLI entry point |
| `make_graph.py` | Renders `graph.png` |
| `a2a_service/` | **A2A extension** — expose this agent over the Agent2Agent protocol |

## A2A interface

The same graph is wrapped as an **A2A (Agent2Agent) agent-as-a-service**, so
another agent can discover it and delegate a research task over the network.
The graph logic is untouched — see [`a2a_service/`](a2a_service/README.md).

```bash
# terminal 1 — serve the agent (Agent Card + JSON-RPC)
.venv/bin/python -m a2a_service.server
# terminal 2 — an orchestrator agent delegates the task
.venv/bin/python a2a_service/client.py "What are the trade-offs between MCP and A2A?"
```

The server publishes its Agent Card at
`http://127.0.0.1:9999/.well-known/agent-card.json` (discovery), and streams
live `working` status per graph node before returning the report as a
`text/markdown` artifact.
