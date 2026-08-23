"""Agent 2: Repository Summarizer.

Reads ONLY the structured analysis produced by Agent 1 (never rereads the
repo) and makes exactly ONE LLM call to produce a beginner-friendly
explanation.
"""

from utils.llm import get_llm


def _build_summary_prompt(analysis: dict) -> str:
    files_lines = "\n".join(
        f"- {f['path']}: {f['purpose']}" for f in analysis.get("important_files", [])
    )
    deps = ", ".join(analysis.get("dependencies", [])) or "none listed"
    techs = ", ".join(analysis.get("technologies", [])) or "not clearly identified"

    return f"""You are explaining a codebase to a complete beginner who has not read any of the code.
Use simple, friendly language. Briefly explain any technical term you must use.
Do not invent details that aren't given below -- only use this information.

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

Setup/run instructions found in the repo:
{analysis.get('setup_instructions')}

Write a clear, well-organized explanation covering (in this order):
1. What this project is
2. Why it exists
3. Technologies used
4. Project structure
5. Important files and what each does
6. How the application works
7. Important functions/classes
8. How the components communicate
9. How to run the project
10. A simple one-paragraph recap of the overall workflow

Use short headings and short paragraphs or bullet points. Keep it beginner-friendly.
"""


def generate_summary(analysis: dict) -> str:
    """Generate a beginner-friendly summary from an existing RepositoryAnalysis dict."""
    llm = get_llm(temperature=0.3)
    prompt = _build_summary_prompt(analysis)
    try:
        response = llm.invoke(prompt)
    except Exception as exc:
        raise RuntimeError(f"Failed to generate summary with the LLM: {exc}") from exc
    return response.content
