"""A2A (Agent2Agent) wrapper around the Deep Research Agent.

This package exposes the existing LangGraph research graph as an A2A *server*
(agent-as-a-service) and ships a small *orchestrator* client that discovers and
delegates a research task to it over the network — without touching the graph
logic in ``graph.py``.
"""
