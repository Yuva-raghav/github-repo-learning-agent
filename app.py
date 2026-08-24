"""Flask web frontend for the 3-agent GitHub Repository Learning System.

Wraps the existing LangGraph `compiled_graph` and quiz helpers from main.py's
CLI flow behind a small JSON API, plus a single-page UI, so the whole
analyze -> summarize / quiz flow can be exercised and verified in a browser
instead of the terminal. No agent/graph logic lives here -- this file only
adapts the existing `graph.workflow.compiled_graph`, `agents.quiz_agent`
functions to HTTP.
"""

import os
import uuid

from dotenv import load_dotenv

load_dotenv(override=True)

from flask import Flask, jsonify, render_template, request

from agents.quiz_agent import compute_quiz_report, evaluate_answer
from graph.workflow import compiled_graph

app = Flask(__name__)

# In-memory per-session store. Fine for a single local user testing the app;
# not meant for multi-user/production use.
SESSIONS: dict = {}


def get_session(session_id: str) -> dict:
    session = SESSIONS.get(session_id)
    if session is None:
        raise KeyError("Unknown or expired session. Please analyze a repository again.")
    return session


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/health")
def api_health():
    return jsonify({"status": "ok", "llm_key_configured": bool(os.getenv("OPENAI_API_KEY"))})


@app.route("/api/analyze", methods=["POST"])
def api_analyze():
    data = request.get_json(silent=True) or {}
    repo_url = (data.get("repo_url") or "").strip()
    if not repo_url:
        return jsonify({"error": "Please enter a GitHub repository URL."}), 400

    state = {"repo_url": repo_url, "action": "analyze", "analysis": None}
    result = compiled_graph.invoke(state)

    if result.get("error"):
        return jsonify({"error": result["error"]}), 422

    session_id = str(uuid.uuid4())
    SESSIONS[session_id] = {"graph_state": result, "quiz_index": 0, "quiz_results": []}

    return jsonify({"session_id": session_id, "analysis": result["analysis"]})


@app.route("/api/summary", methods=["POST"])
def api_summary():
    data = request.get_json(silent=True) or {}
    session_id = data.get("session_id")
    try:
        session = get_session(session_id)
    except KeyError as exc:
        return jsonify({"error": str(exc)}), 404

    state = dict(session["graph_state"])
    state["action"] = "summarize"
    result = compiled_graph.invoke(state)

    if result.get("error"):
        return jsonify({"error": result["error"]}), 422

    session["graph_state"] = result
    return jsonify({"summary": result["summary"]})


@app.route("/api/quiz/start", methods=["POST"])
def api_quiz_start():
    data = request.get_json(silent=True) or {}
    session_id = data.get("session_id")
    try:
        session = get_session(session_id)
    except KeyError as exc:
        return jsonify({"error": str(exc)}), 404

    difficulty = data.get("difficulty", "mixed")
    if difficulty not in ("easy", "medium", "hard", "mixed"):
        return jsonify({"error": "Invalid difficulty."}), 400

    try:
        num_questions = int(data.get("num_questions", 5))
    except (TypeError, ValueError):
        return jsonify({"error": "Number of questions must be a whole number."}), 400
    if not (1 <= num_questions <= 20):
        return jsonify({"error": "Number of questions must be between 1 and 20."}), 400

    state = dict(session["graph_state"])
    state["action"] = "generate_quiz"
    state["quiz_config"] = {"num_questions": num_questions, "difficulty": difficulty}
    result = compiled_graph.invoke(state)

    if result.get("error"):
        return jsonify({"error": result["error"]}), 422

    session["graph_state"] = result
    session["quiz_index"] = 0
    session["quiz_results"] = []

    questions = result["quiz_questions"]
    return jsonify({"total": len(questions), "question": _public_question(questions[0], 0, len(questions))})


@app.route("/api/quiz/answer", methods=["POST"])
def api_quiz_answer():
    data = request.get_json(silent=True) or {}
    session_id = data.get("session_id")
    try:
        session = get_session(session_id)
    except KeyError as exc:
        return jsonify({"error": str(exc)}), 404

    questions = session["graph_state"].get("quiz_questions") or []
    index = session["quiz_index"]
    if index >= len(questions):
        return jsonify({"error": "Quiz already complete."}), 400

    answer = (data.get("answer") or "").strip()
    question = questions[index]

    try:
        eval_result = evaluate_answer(question, answer)
    except RuntimeError as exc:
        eval_result = {"is_correct": False, "feedback": f"Grading failed due to an error: {exc}"}

    session["quiz_results"].append({"question": question, "is_correct": eval_result["is_correct"]})
    session["quiz_index"] += 1

    response = {
        "is_correct": eval_result["is_correct"],
        "feedback": eval_result["feedback"],
        "correct_answer": question["correct_answer"] if not eval_result["is_correct"] else None,
        "done": session["quiz_index"] >= len(questions),
    }

    if response["done"]:
        response["report"] = compute_quiz_report(session["quiz_results"])
    else:
        response["question"] = _public_question(questions[session["quiz_index"]], session["quiz_index"], len(questions))

    return jsonify(response)


def _public_question(question: dict, index: int, total: int) -> dict:
    """Strip the answer/explanation so the client never sees it before answering."""
    return {
        "index": index,
        "total": total,
        "topic": question["topic"],
        "difficulty": question["difficulty"],
        "question": question["question"],
    }


if __name__ == "__main__":
    app.run(debug=True, port=5000)
