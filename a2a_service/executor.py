"""A2A AgentExecutor that drives the existing Deep Research LangGraph graph.

The executor is the only adapter between the A2A protocol and our agent. It:
  1. reads the user's question from the incoming A2A Task,
  2. runs the compiled graph from ``graph.py`` (UNCHANGED),
  3. streams ``working`` status updates as the graph moves through its nodes,
  4. returns the final cited report as an A2A artifact, then marks the task
     ``completed`` (or ``failed`` on error).

Task lifecycle emitted:  submitted -> working (x N) -> completed | failed
"""

import os
import sys

from a2a.helpers import new_task_from_user_message, new_text_part
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.tasks import TaskUpdater
from a2a.types import TaskState

# graph.py / prompts.py / state.py live one level up and import each other by
# top-level module name, so put the project root on the path before importing.
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

# graph.py instantiates TavilySearch at import time, which needs TAVILY_API_KEY,
# so the .env must be loaded BEFORE importing graph (not after).
from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(_PROJECT_ROOT, ".env"))

from graph import build_app  # noqa: E402 — must follow the sys.path tweak above

# Human-readable progress text per graph node (sent as `working` updates so an
# A2A client can show live progress instead of a silent wait).
_NODE_PROGRESS = {
    "plan": "Planning sub-questions…",
    "search": "Searching the web and summarizing sources…",
    "reflect": "Reflecting on the evidence (loop or finish?)…",
    "synthesize": "Writing the cited report…",
}


class DeepResearchExecutor(AgentExecutor):
    """Wraps the Deep Research graph as an A2A agent."""

    def __init__(self) -> None:
        # Compile the graph once and reuse it across requests.
        self._app = build_app()

    async def execute(
        self, context: RequestContext, event_queue: EventQueue
    ) -> None:
        query = context.get_user_input().strip()

        # The A2A protocol requires a Task object to be enqueued before any
        # status-update events. On a fresh message there is no current task, so
        # we create one from the incoming user message and publish it first.
        task = context.current_task
        if task is None:
            task = new_task_from_user_message(context.message)
            await event_queue.enqueue_event(task)

        updater = TaskUpdater(event_queue, task.id, task.context_id)

        # submitted -> working
        await updater.start_work()

        if not query:
            await updater.failed(
                message=updater.new_agent_message(
                    [new_text_part("No research question was provided.")]
                )
            )
            return

        final_report: str | None = None
        try:
            # stream_mode="updates" yields {node_name: state_delta} per node,
            # which is exactly the progress signal we want to surface.
            async for chunk in self._app.astream(
                {"query": query}, stream_mode="updates"
            ):
                for node, delta in chunk.items():
                    progress = _NODE_PROGRESS.get(node, f"Running {node}…")
                    await updater.update_status(
                        TaskState.TASK_STATE_WORKING,
                        message=updater.new_agent_message(
                            [new_text_part(progress)]
                        ),
                    )
                    if isinstance(delta, dict) and delta.get("final_report"):
                        final_report = delta["final_report"]
        except Exception as e:  # noqa: BLE001 — surface any failure as A2A failed
            await updater.failed(
                message=updater.new_agent_message(
                    [new_text_part(f"Research failed: {e}")]
                )
            )
            return

        if not final_report:
            await updater.failed(
                message=updater.new_agent_message(
                    [new_text_part("The graph finished without a report.")]
                )
            )
            return

        # Deliver the report as a markdown artifact, then complete the task.
        await updater.add_artifact(
            [new_text_part(final_report, media_type="text/markdown")],
            name="research_report",
        )
        await updater.complete()

    async def cancel(
        self, context: RequestContext, event_queue: EventQueue
    ) -> None:
        # The research run is a single bounded graph invocation; we don't
        # support interrupting it mid-flight, so report it as not cancelable.
        updater = TaskUpdater(
            event_queue, context.task_id, context.context_id
        )
        await updater.failed(
            message=updater.new_agent_message(
                [new_text_part("This agent does not support cancellation.")]
            )
        )
