"""CLI entry point for the 3-agent GitHub Repository Learning System.

Flow:
  1. Ask for a GitHub URL, run the graph once with action="analyze"
     (Agent 1 only).
  2. Show a menu: understand the repo (Agent 2) / take a quiz (Agent 3) / exit.
  3. Each menu choice re-invokes the SAME graph with the SAME state, so
     Agent 1's analysis already sitting in state is reused rather than
     regenerated.
"""

from dotenv import load_dotenv

load_dotenv(override=True)

from agents.quiz_agent import compute_quiz_report, evaluate_answer
from graph.workflow import compiled_graph

DIFFICULTY_CHOICES = {"1": "easy", "2": "medium", "3": "hard", "4": "mixed"}


def print_header(text: str) -> None:
    print("\n" + "=" * 60)
    print(text)
    print("=" * 60)


def ask_repo_url() -> str:
    return input("\nEnter GitHub Repository URL:\n> ").strip()


def analyze_repo(repo_url: str) -> dict:
    print("\nAnalyzing repository... (this makes one LLM call and may take a moment)")
    state = {"repo_url": repo_url, "action": "analyze", "analysis": None}
    result = compiled_graph.invoke(state)
    return result


def run_summary(state: dict) -> dict:
    print("\n[Agent 2] Generating repository explanation...\n")
    state = dict(state)
    state["action"] = "summarize"
    result = compiled_graph.invoke(state)
    if result.get("error"):
        print(f"\nSomething went wrong: {result['error']}")
        return result
    print(result["summary"])
    return result


def ask_quiz_config() -> dict:
    print("\n[Agent 3] Choose difficulty:")
    print("1. Easy\n2. Medium\n3. Hard\n4. Mixed")
    while True:
        choice = input("> ").strip()
        if choice in DIFFICULTY_CHOICES:
            difficulty = DIFFICULTY_CHOICES[choice]
            break
        print("Please enter 1, 2, 3, or 4.")

    while True:
        raw = input("\nNumber of questions:\n> ").strip()
        if raw.isdigit() and 1 <= int(raw) <= 20:
            num_questions = int(raw)
            break
        print("Please enter a whole number between 1 and 20.")

    return {"num_questions": num_questions, "difficulty": difficulty}


def run_quiz(state: dict) -> dict:
    config = ask_quiz_config()
    print("\nGenerating quiz questions...\n")
    state = dict(state)
    state["action"] = "generate_quiz"
    state["quiz_config"] = config
    result = compiled_graph.invoke(state)

    if result.get("error"):
        print(f"\nSomething went wrong: {result['error']}")
        return result

    questions = result["quiz_questions"]
    results = []
    for i, question in enumerate(questions, start=1):
        print(f"\nQuestion {i}/{len(questions)} [{question['difficulty']}] ({question['topic']})")
        print(question["question"])
        answer = input("Your answer: ").strip()

        try:
            eval_result = evaluate_answer(question, answer)
        except RuntimeError as exc:
            print(f"Could not grade this answer: {exc}")
            eval_result = {"is_correct": False, "feedback": "Grading failed due to an error."}

        if eval_result["is_correct"]:
            print("Correct! " + eval_result["feedback"])
        else:
            print("Not quite. " + eval_result["feedback"])
            print(f"(Expected answer: {question['correct_answer']})")

        results.append({"question": question, "is_correct": eval_result["is_correct"]})

    report = compute_quiz_report(results)
    print_header("Quiz Complete!")
    print(f"Score: {report['score']}/{report['total']}")
    print(f"Percentage: {report['percentage']}%")
    print("\nStrong areas:")
    for area in report["strong_areas"] or ["(none yet)"]:
        print(f"- {area}")
    print("\nNeeds improvement:")
    for area in report["weak_areas"] or ["(none)"]:
        print(f"- {area}")

    return result


def main() -> None:
    print_header("3-Agent GitHub Repository Learning System")

    repo_url = ask_repo_url()
    state = analyze_repo(repo_url)

    if state.get("error"):
        print(f"\nCould not analyze this repository: {state['error']}")
        return

    print("\n[Agent 1] Repository analyzed successfully.")
    print(f"Project: {state['analysis'].get('project_name')}")

    while True:
        print("\nWhat would you like to do?")
        print("1. Understand the repository")
        print("2. Take a quiz")
        print("3. Exit")
        choice = input("> ").strip()

        if choice == "1":
            state = run_summary(state)
        elif choice == "2":
            state = run_quiz(state)
        elif choice == "3":
            print("\nGoodbye!")
            break
        else:
            print("Please enter 1, 2, or 3.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nInterrupted. Goodbye!")
    except RuntimeError as exc:
        # Friendly message for expected failures (e.g. missing API key).
        print(f"\nError: {exc}")
