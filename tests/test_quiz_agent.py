from agents.quiz_agent import compute_quiz_report


def _q(topic):
    return {"topic": topic, "difficulty": "easy", "question": "q", "correct_answer": "a", "explanation": "e"}


def test_compute_quiz_report_basic_score():
    results = [
        {"question": _q("structure"), "is_correct": True},
        {"question": _q("structure"), "is_correct": True},
        {"question": _q("dependencies"), "is_correct": False},
        {"question": _q("workflow"), "is_correct": False},
    ]
    report = compute_quiz_report(results)
    assert report["score"] == 2
    assert report["total"] == 4
    assert report["percentage"] == 50


def test_compute_quiz_report_strong_and_weak_areas():
    results = [
        {"question": _q("structure"), "is_correct": True},
        {"question": _q("structure"), "is_correct": True},
        {"question": _q("workflow"), "is_correct": False},
        {"question": _q("workflow"), "is_correct": False},
    ]
    report = compute_quiz_report(results)
    assert "structure" in report["strong_areas"]
    assert "workflow" in report["weak_areas"]


def test_compute_quiz_report_empty_results():
    report = compute_quiz_report([])
    assert report["total"] == 0
    assert report["percentage"] == 0
    assert report["strong_areas"] == []
    assert report["weak_areas"] == []
