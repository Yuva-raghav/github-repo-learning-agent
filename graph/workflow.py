"""LangGraph orchestration.

Entry routing sends the state straight to Agent 1 (`read_repo`) whenever
`analysis` is still empty -- guaranteeing the repo is only ever analyzed
once, no matter how many times the graph is invoked afterwards. Once
`analysis` exists, later invocations route directly to `summarize` or
`generate_quiz`, reusing that analysis instead of rereading the repo.
"""

from langgraph.graph import END, START, StateGraph

from agents.quiz_agent import generate_quiz_questions
from agents.repo_reader import analyze_repository
from agents.summarizer import generate_summary
from graph.state import GraphState


def read_repo_node(state: GraphState) -> dict:
    try:
        analysis = analyze_repository(state["repo_url"])
        return {"analysis": analysis, "error": None}
    except Exception as exc:
        return {"error": str(exc)}


def summarize_node(state: GraphState) -> dict:
    if state.get("error"):
        return {}
    try:
        summary = generate_summary(state["analysis"])
        return {"summary": summary}
    except Exception as exc:
        return {"error": str(exc)}


def generate_quiz_node(state: GraphState) -> dict:
    if state.get("error"):
        return {}
    try:
        config = state.get("quiz_config") or {"num_questions": 5, "difficulty": "mixed"}
        questions = generate_quiz_questions(
            state["analysis"], config["num_questions"], config["difficulty"]
        )
        return {"quiz_questions": questions}
    except Exception as exc:
        return {"error": str(exc)}


def _route_entry(state: GraphState) -> str:
    if not state.get("analysis"):
        return "read_repo"
    return state["action"]


def _route_after_read(state: GraphState) -> str:
    if state.get("error") or state.get("action") == "analyze":
        return "end"
    return state["action"]


def build_graph():
    graph = StateGraph(GraphState)
    graph.add_node("read_repo", read_repo_node)
    graph.add_node("summarize", summarize_node)
    graph.add_node("generate_quiz", generate_quiz_node)

    graph.add_conditional_edges(
        START,
        _route_entry,
        {"read_repo": "read_repo", "summarize": "summarize", "generate_quiz": "generate_quiz"},
    )
    graph.add_conditional_edges(
        "read_repo",
        _route_after_read,
        {"end": END, "summarize": "summarize", "generate_quiz": "generate_quiz"},
    )
    graph.add_edge("summarize", END)
    graph.add_edge("generate_quiz", END)

    return graph.compile()


compiled_graph = build_graph()
