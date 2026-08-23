"""Agent 3: Quiz Agent.

Generates quiz questions from the Agent-1 analysis in ONE batched LLM call
(cheaper than one call per question), then grades each user answer with a
small per-answer LLM call. The interactive ask-one-wait-grade loop itself
lives in main.py as plain Python, since a single LangGraph node isn't a
natural place to pause for terminal input between questions.
"""

from collections import defaultdict

from graph.state import QuizAnswerEval, QuizQuestionList
from utils.llm import get_llm


def _build_quiz_prompt(analysis: dict, num_questions: int, difficulty: str) -> str:
    files_lines = "\n".join(
        f"- {f['path']}: {f['purpose']}" for f in analysis.get("important_files", [])
    )
    deps = ", ".join(analysis.get("dependencies", [])) or "none listed"
    techs = ", ".join(analysis.get("technologies", [])) or "not clearly identified"

    if difficulty == "mixed":
        difficulty_instruction = (
            "Mix difficulties roughly evenly across easy, medium, and hard."
        )
    else:
        difficulty_instruction = f"All questions should be '{difficulty}' difficulty."

    return f"""Create a {num_questions}-question quiz to test understanding of the repository
described below. Base every question and answer ONLY on the information given here --
never invent facts that aren't supported by it.

Project name: {analysis.get('project_name')}
Purpose: {analysis.get('project_purpose')}
Technologies: {techs}
Dependencies: {deps}

Important files:
{files_lines}

How components interact:
{analysis.get('components')}

How it works end to end:
{analysis.get('workflow')}

Key functions/classes/modules:
{analysis.get('code_explanations')}

Difficulty guide:
- easy: basic facts (framework used, purpose, entry point file)
- medium: structure/functionality (what a module does, how two components interact, why a dependency is used)
- hard: deeper reasoning (explain a feature's workflow end-to-end, what changing a component would affect,
  how multiple modules work together)

{difficulty_instruction}
Give each question a short `topic` tag (e.g. "project structure", "dependencies", "workflow", "components").
Generate exactly {num_questions} questions.
"""


def generate_quiz_questions(analysis: dict, num_questions: int, difficulty: str) -> list:
    """Batch-generate all quiz questions in a single LLM call. Returns a list of dicts."""
    llm = get_llm(temperature=0.4)
    structured_llm = llm.with_structured_output(QuizQuestionList)
    prompt = _build_quiz_prompt(analysis, num_questions, difficulty)
    try:
        result = structured_llm.invoke(prompt)
    except Exception as exc:
        raise RuntimeError(f"Failed to generate quiz questions with the LLM: {exc}") from exc
    return [q.model_dump() for q in result.questions]


def evaluate_answer(question: dict, user_answer: str) -> dict:
    """Grade a single free-text answer against the question's correct answer/explanation."""
    llm = get_llm(temperature=0.0)
    structured_llm = llm.with_structured_output(QuizAnswerEval)
    prompt = f"""Question: {question['question']}
Expected correct answer: {question['correct_answer']}
Why that's correct: {question['explanation']}

User's answer: {user_answer}

Judge whether the user's answer is substantively correct -- it does not need to match
the expected answer's exact wording, only its meaning. Respond with is_correct and a
short (1-2 sentence) feedback explaining why the answer is correct or incorrect.
"""
    try:
        result = structured_llm.invoke(prompt)
    except Exception as exc:
        raise RuntimeError(f"Failed to evaluate answer with the LLM: {exc}") from exc
    return result.model_dump()


def compute_quiz_report(results: list) -> dict:
    """Build the final score/percentage/strong-and-weak-areas report.

    `results` is a list of dicts: {"question": {...}, "is_correct": bool}
    """
    total = len(results)
    correct = sum(1 for r in results if r["is_correct"])
    percentage = round((correct / total) * 100) if total else 0

    topic_stats = defaultdict(lambda: {"correct": 0, "total": 0})
    for r in results:
        topic = r["question"].get("topic", "general")
        topic_stats[topic]["total"] += 1
        if r["is_correct"]:
            topic_stats[topic]["correct"] += 1

    strong_areas = []
    weak_areas = []
    for topic, stats in topic_stats.items():
        rate = stats["correct"] / stats["total"]
        if rate >= 0.66:
            strong_areas.append(topic)
        else:
            weak_areas.append(topic)

    return {
        "score": correct,
        "total": total,
        "percentage": percentage,
        "strong_areas": strong_areas,
        "weak_areas": weak_areas,
    }
