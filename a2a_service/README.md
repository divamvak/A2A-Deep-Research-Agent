# A2A wrapper — Deep Research Agent as an agent-as-a-service

This folder exposes the existing Deep Research graph over the **A2A
(Agent2Agent) protocol**, *without changing the graph logic* in `../graph.py`.

- **MCP** standardises agent → **tool** communication.
- **A2A** standardises agent → **agent** communication.

So this is the third piece of a trilogy: an MCP **server**, an MCP **client**,
and now an A2A **server + client** — the same research agent, but now another
agent can discover it and delegate work to it over the network.

## What's here

| File | Role |
|------|------|
| `executor.py` | `DeepResearchExecutor` — the adapter between A2A and the graph. Runs the graph, streams `working` status per node, returns the report as an artifact. |
| `server.py` | Publishes the **Agent Card** + JSON-RPC endpoint (the agent-as-a-service). |
| `client.py` | A tiny **orchestrator** agent: discovers the card and delegates a research task. Has no research logic of its own. |

## Run it

The server and client are two separate processes (that's the point —
agent-to-agent across a process/network boundary).

```bash
# terminal 1 — start the agent-as-a-service
.venv/bin/python -m a2a_service.server

# terminal 2 — the orchestrator delegates a research task
.venv/bin/python a2a_service/client.py "What are the trade-offs between MCP and A2A?"
```

The server exposes:

- `GET /.well-known/agent-card.json` — the **Agent Card** (discovery): name,
  description, skills, streaming capability, and the transport URL.
- `POST /` — the **JSON-RPC** A2A endpoint (`message/send`, `message/stream`).

## A2A concepts demonstrated

- **Agent Card / discovery** — a machine-readable "business card" at a
  well-known path that lets any A2A client learn what the agent does.
- **Task lifecycle** — `submitted → working → completed` (or `failed`),
  emitted via `TaskUpdater`.
- **Streaming (SSE)** — the client sees live `working` updates per graph node
  instead of a silent wait.
- **Artifacts** — the final cited report is returned as a typed
  (`text/markdown`) artifact rather than a plain string.
- **Agent-as-a-service** — the research graph runs behind a network boundary;
  the orchestrator never imports it, it only talks A2A.

## Notes

- The folder is named `a2a_service/` (not `a2a/`) on purpose: a local package
  named `a2a` would **shadow** the installed `a2a-sdk` and break
  `from a2a.types import …`.
- `executor.py` loads `../.env` before importing the graph, because `graph.py`
  builds the Tavily tool at import time and needs `TAVILY_API_KEY` set first.
