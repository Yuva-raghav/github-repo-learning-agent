# GitHub Repository Learning Agent

A small 3-agent AI system, orchestrated with **LangGraph**, that reads a GitHub
repository, explains it in plain language, and quizzes you on it.

```
GitHub URL --> [Agent 1: Repo Reader] --> Repository Analysis --+--> [Agent 2: Summarizer] --> Explanation
                                                                  \-> [Agent 3: Quiz Agent]  --> Interactive quiz
```

The repository is only ever read and analyzed **once**. That analysis is stored
in shared state and reused by both the summarizer and the quiz agent, so you
can generate a summary and take multiple quizzes without any extra repeated
LLM calls against the raw repo content.

## Setup

1. Install dependencies:
   ```
   pip install -r requirements.txt
   ```
2. Make sure [git](https://git-scm.com/) is installed and on your PATH (used to
   clone repositories locally — no GitHub API token needed for public repos).
3. Copy `.env.example` to `.env` and add your OpenAI API key:
   ```
   OPENAI_API_KEY=your_key_here
   OPENAI_MODEL=gpt-4o-mini
   ```

## Run

Two interfaces are available, both driving the exact same LangGraph graph:

**Terminal (CLI):**
```
python main.py
```

**Web UI (Flask):**
```
python app.py
```
Then open `http://127.0.0.1:5000`. It offers the same analyze / understand / quiz
flow as the CLI, with an Overview tab (project purpose, files, directory tree),
an Understand tab (Agent 2's explanation), and a Quiz tab (Agent 3, one question
at a time with inline grading and a final score/strong-weak-areas report).

Example CLI session:

```
============================================================
3-Agent GitHub Repository Learning System
============================================================

Enter GitHub Repository URL:
> https://github.com/karpathy/micrograd

Analyzing repository... (this makes one LLM call and may take a moment)

[Agent 1] Repository analyzed successfully.
Project: micrograd

What would you like to do?
1. Understand the repository
2. Take a quiz
3. Exit
> 1

[Agent 2] Generating repository explanation...

## What this project is
...

What would you like to do?
1. Understand the repository
2. Take a quiz
3. Exit
> 2

[Agent 3] Choose difficulty:
1. Easy
2. Medium
3. Hard
4. Mixed
> 4

Number of questions:
> 5

Question 1/5 [easy] (project purpose)
What does this project let you do?
Your answer: build tiny neural nets and see the autograd engine
Correct! ...

...

============================================================
Quiz Complete!
============================================================
Score: 4/5
Percentage: 80%

Strong areas:
- project structure
- dependencies

Needs improvement:
- workflow
```

## Architecture

### Shared state (`graph/state.py`)

A single `GraphState` dict flows through the LangGraph graph:
`repo_url`, `action`, `analysis`, `summary`, `quiz_config`, `quiz_questions`,
`error`. `analysis` is the structured `RepositoryAnalysis` produced once by
Agent 1 and read (never regenerated) by Agents 2 and 3.

### Agent 1 — Repository Reader (`agents/repo_reader.py`)

1. Shallow-clones the repo with `git clone --depth 1` (no GitHub API rate
   limits, works for any public repo out of the box).
2. **Deterministic Python only** (`utils/file_filter.py`) — no LLM calls —
   walks the tree, ignores `.git`, `node_modules`, build output, binaries,
   etc., ranks files by a priority score (README/manifests/entry points
   first, source files next), builds a directory tree string, parses
   dependency manifests (`requirements.txt`, `package.json`,
   `pyproject.toml`, `go.mod`) directly, and detects languages from file
   extensions.
3. Reads only the top-ranked files, capped at ~12,000 characters total
   (each file individually truncated too), and makes **one** LLM call with
   structured output (`RepositoryAnalysis` — project purpose, technologies,
   important files, components, dependencies, workflow, setup instructions,
   code explanations).

### Agent 2 — Summarizer (`agents/summarizer.py`)

Takes the `RepositoryAnalysis` dict and makes **one** LLM call to produce a
beginner-friendly explanation. It never touches the cloned repo or raw code
— only the structured analysis Agent 1 already produced.

### Agent 3 — Quiz Agent (`agents/quiz_agent.py`)

* Generates *all* quiz questions in **one** batched structured-output LLM
  call (cheaper than one call per question), grounded only in the analysis
  — it's instructed not to invent facts.
* Grades each answer with a small per-answer LLM call (free-text answers
  need semantic judging, not exact string matching).
* The ask-one-question/wait-for-answer/grade loop itself is plain Python in
  `main.py` — a LangGraph node isn't a natural place to pause mid-execution
  for terminal input, so the graph generates the question set and Python
  drives the interactive loop around it.
* `compute_quiz_report` (pure Python, no LLM) tallies the score and groups
  right/wrong answers by topic into strong/weak areas.

### LangGraph workflow (`graph/workflow.py`)

```
START --route--> read_repo (Agent 1)  [only if analysis is empty]
              \-> summarize (Agent 2) [if analysis already exists]
               -> generate_quiz (Agent 3) [if analysis already exists]

read_repo --route--> summarize / generate_quiz / END
summarize --> END
generate_quiz --> END
```

The entry router checks `state["analysis"]`: empty means Agent 1 must run
first; already populated means it's skipped entirely and the state routes
straight to whichever agent the menu choice requested. This is what
guarantees the repo is only ever cloned and analyzed once per session.

## Cost-efficiency choices

* Directory walking, ignore-listing, file ranking, dependency parsing, and
  language detection are all plain Python — zero LLM calls.
* Only the ~15 highest-priority files are read, and total file content sent
  to the LLM is capped (~12,000 characters) regardless of repo size.
* Agent 1 makes exactly one LLM call per repository, ever.
* Agent 2 makes exactly one LLM call per summary request, using only the
  already-structured analysis (never raw code).
* Agent 3 makes one call to generate an entire question set (not one call
  per question), plus one small grading call per submitted answer.
* Structured output (Pydantic schemas via `with_structured_output`) is used
  everywhere an LLM response needs to be reliably parsed, instead of
  free-form text plus manual parsing.

## Error handling

Friendly messages are shown (not raw tracebacks) for: invalid GitHub URLs,
repos that don't exist, private repos without access, network failures,
clone timeouts, empty/unreadable repos, missing `OPENAI_API_KEY`, and LLM/API
failures (including mid-quiz — a failed grading call is reported as
incorrect with an explanation rather than crashing the quiz).

## Project structure

```
agents/
  repo_reader.py   # Agent 1
  summarizer.py    # Agent 2
  quiz_agent.py    # Agent 3
graph/
  state.py         # shared state + Pydantic schemas
  workflow.py       # LangGraph graph definition
utils/
  github.py        # URL validation + git clone
  file_filter.py    # deterministic filtering/ranking/dependency parsing
  llm.py           # LLM client construction
main.py            # CLI entry point
app.py             # Flask web frontend (same graph, JSON API + single-page UI)
templates/         # web UI HTML
static/            # web UI CSS/JS
tests/             # pytest suite
```

## Testing

Run the automated test suite (no API key needed — LLM calls are mocked):

```
pip install -r requirements.txt
python -m pytest -q
```

Covers: GitHub URL validation, deterministic file filtering/ranking/ignoring,
dependency-manifest parsing, quiz score/report computation, LLM client
construction (missing key / model selection / temperature), and LangGraph
routing (asserting Agent 1 only runs once per session, and that an Agent 1
error short-circuits the rest of the graph).

For a full manual end-to-end test with a real LLM: add a valid
`OPENAI_API_KEY` to `.env` and run `python main.py` against a small public
repo (e.g. `https://github.com/karpathy/micrograd`).
