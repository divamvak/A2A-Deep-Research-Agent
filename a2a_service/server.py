"""A2A server: exposes the Deep Research Agent as an agent-as-a-service.

Run it:
    .venv/bin/python a2a_service/server.py

It publishes:
  - GET  /.well-known/agent-card.json   -> the Agent Card (discovery)
  - POST /                              -> the JSON-RPC A2A endpoint

The Agent Card is the agent's "digital business card": any A2A client can fetch
it to learn what this agent does, how to reach it, and which transport to use.
"""

import os
import sys

# Make the `a2a_service` package importable whether this file is run as a script
# (`python a2a_service/server.py`) or as a module (`python -m a2a_service.server`).
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

import uvicorn  # noqa: E402
from a2a.server.request_handlers import DefaultRequestHandler  # noqa: E402
from a2a.server.routes import (  # noqa: E402
    create_agent_card_routes,
    create_jsonrpc_routes,
)
from a2a.server.tasks import InMemoryTaskStore  # noqa: E402
from a2a.types import (  # noqa: E402
    AgentCapabilities,
    AgentCard,
    AgentInterface,
    AgentSkill,
)
from a2a.utils import TransportProtocol  # noqa: E402
from dotenv import load_dotenv  # noqa: E402
from starlette.applications import Starlette  # noqa: E402

from a2a_service.executor import DeepResearchExecutor  # noqa: E402

# Load ANTHROPIC_API_KEY / TAVILY_API_KEY / LANGCHAIN_* from the project .env.
load_dotenv(os.path.join(os.path.dirname(__file__), os.pardir, ".env"))

HOST = os.getenv("A2A_HOST", "127.0.0.1")
PORT = int(os.getenv("A2A_PORT", "9999"))
# URL advertised in the Agent Card (where clients should send requests).
PUBLIC_URL = os.getenv("A2A_PUBLIC_URL", f"http://{HOST}:{PORT}/")


def build_agent_card() -> AgentCard:
    """Describe this agent for discovery by A2A clients."""
    skill = AgentSkill(
        id="deep_research",
        name="Deep Research",
        description=(
            "Plan a question into sub-questions, search the web, reflect on "
            "gaps in a bounded loop, and return a cited markdown report."
        ),
        tags=["research", "web-search", "report", "citations"],
        examples=[
            "What are the trade-offs between the MCP and A2A protocols?",
            "How does retrieval-augmented generation reduce hallucination?",
        ],
    )
    return AgentCard(
        name="Deep Research Agent",
        description=(
            "An autonomous research agent (LangGraph) that produces a "
            "well-structured, source-grounded report for a research question."
        ),
        version="1.0.0",
        capabilities=AgentCapabilities(streaming=True),
        default_input_modes=["text/plain"],
        default_output_modes=["text/markdown", "text/plain"],
        skills=[skill],
        supported_interfaces=[
            AgentInterface(
                protocol_binding=TransportProtocol.JSONRPC,
                url=PUBLIC_URL,
            )
        ],
    )


def build_server() -> Starlette:
    """Wire the executor, task store and Agent Card into a Starlette app."""
    card = build_agent_card()
    handler = DefaultRequestHandler(
        agent_executor=DeepResearchExecutor(),
        task_store=InMemoryTaskStore(),
        agent_card=card,
    )
    routes = [
        *create_agent_card_routes(card),
        *create_jsonrpc_routes(handler, rpc_url="/"),
    ]
    return Starlette(routes=routes)


if __name__ == "__main__":
    print(f"[a2a] Deep Research Agent serving on http://{HOST}:{PORT}")
    print(f"[a2a] Agent Card: http://{HOST}:{PORT}/.well-known/agent-card.json")
    uvicorn.run(build_server(), host=HOST, port=PORT)
