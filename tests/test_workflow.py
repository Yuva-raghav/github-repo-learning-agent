"""Tests for LangGraph routing. Agent functions are mocked so these run
without any API key or network access, and specifically assert that
`analyze_repository` (Agent 1) is only ever called once per session."""

from unittest.mock import patch

import graph.workflow as wf

FAKE_ANALYSIS = {
    "project_name": "Demo",
    "project_purpose": "A demo project",
    "technologies": ["Python"],
    "important_files": [{"path": "main.py", "purpose": "entry point"}],
    "components": "one module",
    "dependencies": [],
    "workflow": "runs main.py",
    "setup_instructions": "python main.py",
    "code_explanations": "main() does the work",
    "directory_tree": "main.py",
}


def test_first_invoke_routes_to_read_repo_regardless_of_action():
    with patch("graph.workflow.analyze_repository", return_value=FAKE_ANALYSIS) as m_analyze:
        graph = wf.build_graph()
        state = {"repo_url": "https://github.com/x/y", "action": "analyze", "analysis": None}
        result = graph.invoke(state)
        assert result["analysis"] == FAKE_ANALYSIS
        assert m_analyze.call_count == 1


def test_analysis_reused_across_summarize_and_quiz():
    with patch("graph.workflow.analyze_repository", return_value=FAKE_ANALYSIS) as m_analyze, \
         patch("graph.workflow.generate_summary", return_value="a summary") as m_sum, \
         patch("graph.workflow.generate_quiz_questions", return_value=[]) as m_quiz:
        graph = wf.build_graph()

        state = graph.invoke({"repo_url": "u", "action": "analyze", "analysis": None})
        state["action"] = "summarize"
        state = graph.invoke(state)
        state["action"] = "generate_quiz"
        state["quiz_config"] = {"num_questions": 1, "difficulty": "easy"}
        state = graph.invoke(state)

        assert m_analyze.call_count == 1, "repo should only be analyzed once"
        assert m_sum.call_count == 1
        assert m_quiz.call_count == 1


def test_error_from_read_repo_short_circuits_summarize():
    with patch("graph.workflow.analyze_repository", side_effect=ValueError("bad repo")), \
         patch("graph.workflow.generate_summary") as m_sum:
        graph = wf.build_graph()
        state = graph.invoke({"repo_url": "u", "action": "analyze", "analysis": None})
        assert state["error"] == "bad repo"
        assert m_sum.call_count == 0
