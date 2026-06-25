"""A2A orchestrator client: discovers the Deep Research Agent and delegates.

This is the "other agent" in agent-to-agent collaboration. It does NOT contain
any research logic of its own — it simply:
  1. resolves the remote Agent Card (discovery),
  2. sends the research question as an A2A message,
  3. follows the streamed status updates (working...), and
  4. prints / saves the final report artifact.

Usage:
    .venv/bin/python a2a_service/client.py "your research question"

Point it elsewhere with A2A_PUBLIC_URL or the --url style env A2A_SERVER_URL.
"""

import asyncio
import os
import sys

import httpx
from a2a.client import ClientConfig, create_client
from a2a.helpers import get_artifact_text, get_message_text, new_text_message
from a2a.types import Role, SendMessageRequest, StreamResponse, TaskState

SERVER_URL = os.getenv("A2A_SERVER_URL", "http://127.0.0.1:9999/")


async def run_research(query: str, server_url: str = SERVER_URL) -> str | None:
    """Send `query` to the remote Deep Research Agent and return its report."""
    async with httpx.AsyncClient(timeout=httpx.Timeout(600.0)) as http:
        config = ClientConfig(
            httpx_client=http,
            streaming=True,
            accepted_output_modes=["text/markdown", "text/plain"],
        )
        # Discovery: create_client fetches the Agent Card from the server.
        client = await create_client(server_url, config)
        print(f"[client] connected to {server_url}")

        request = SendMessageRequest(
            message=new_text_message(query, role=Role.ROLE_USER)
        )

        report: str | None = None
        async for resp in client.send_message(request):
            report = _handle(resp) or report
        return report


def _handle(resp: StreamResponse) -> str | None:
    """Print a streamed event; return artifact text when one arrives."""
    field = resp.WhichOneof("payload")

    if field == "status_update":
        status = resp.status_update.status
        state = TaskState.Name(status.state)
        note = (
            get_message_text(status.message)
            if status.HasField("message")
            else ""
        )
        print(f"[client] {state}: {note}".rstrip())

    elif field == "artifact_update":
        text = get_artifact_text(resp.artifact_update.artifact)
        if text:
            print("[client] received report artifact")
            return text

    elif field == "message":
        print(f"[client] message: {get_message_text(resp.message)}")

    elif field == "task":
        # Terminal Task snapshot — pick up the report if it's carried here.
        for artifact in resp.task.artifacts:
            text = get_artifact_text(artifact)
            if text:
                return text
    return None


async def _main() -> None:
    query = (
        " ".join(sys.argv[1:])
        or "What are the trade-offs between the MCP and A2A protocols?"
    )
    print(f"[client] delegating research task: {query!r}\n")
    report = await run_research(query)
    print("\n" + "=" * 70)
    if report:
        print(report)
    else:
        print("[client] no report was returned.")


if __name__ == "__main__":
    asyncio.run(_main())
