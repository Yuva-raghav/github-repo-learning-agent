let sessionId = null;

const $ = (id) => document.getElementById(id);

async function postJSON(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

function setStatus(el, text, kind) {
  el.textContent = text || "";
  el.className = "status" + (kind ? " " + kind : "");
}

function setTab(name) {
  document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  document.querySelectorAll(".tab-content").forEach((c) => c.classList.toggle("active", c.id === "tab-" + name));
}

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => setTab(btn.dataset.tab));
});

$("btn-analyze").addEventListener("click", async () => {
  const url = $("repo-url").value.trim();
  const statusEl = $("analyze-status");
  if (!url) {
    setStatus(statusEl, "Please enter a GitHub URL.", "error");
    return;
  }
  $("btn-analyze").disabled = true;
  setStatus(statusEl, "Cloning and analyzing repository... this makes one LLM call and can take a moment.", "loading");
  try {
    const data = await postJSON("/api/analyze", { repo_url: url });
    sessionId = data.session_id;
    renderAnalysis(data.analysis);
    setStatus(statusEl, "", "");
    $("panel-result").classList.remove("hidden");
    resetSummaryAndQuiz();
  } catch (err) {
    setStatus(statusEl, err.message, "error");
  } finally {
    $("btn-analyze").disabled = false;
  }
});

function renderAnalysis(analysis) {
  $("project-name").textContent = analysis.project_name || "Untitled project";
  $("ov-purpose").textContent = analysis.project_purpose || "(not available)";
  $("ov-tech").textContent = (analysis.technologies || []).join(", ") || "(none detected)";
  $("ov-deps").textContent = (analysis.dependencies || []).join(", ") || "(none detected)";

  const filesEl = $("ov-files");
  filesEl.innerHTML = "";
  (analysis.important_files || []).forEach((f) => {
    const li = document.createElement("li");
    li.innerHTML = `<strong>${escapeHTML(f.path)}</strong> &mdash; ${escapeHTML(f.purpose)}`;
    filesEl.appendChild(li);
  });

  $("ov-tree").textContent = analysis.directory_tree || "(not available)";
}

function escapeHTML(s) {
  return (s || "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function resetSummaryAndQuiz() {
  $("summary-text").textContent = "";
  setStatus($("summary-status"), "", "");
  $("quiz-config").classList.remove("hidden");
  $("quiz-question").classList.add("hidden");
  $("quiz-report").classList.add("hidden");
  setStatus($("quiz-status"), "", "");
  setTab("overview");
}

$("btn-reset").addEventListener("click", () => {
  sessionId = null;
  $("panel-result").classList.add("hidden");
  $("repo-url").value = "";
  setStatus($("analyze-status"), "", "");
});

$("btn-summary").addEventListener("click", async () => {
  const statusEl = $("summary-status");
  $("btn-summary").disabled = true;
  setStatus(statusEl, "Generating explanation (Agent 2, one LLM call)...", "loading");
  try {
    const data = await postJSON("/api/summary", { session_id: sessionId });
    $("summary-text").textContent = data.summary;
    setStatus(statusEl, "", "");
  } catch (err) {
    setStatus(statusEl, err.message, "error");
  } finally {
    $("btn-summary").disabled = false;
  }
});

$("btn-quiz-start").addEventListener("click", async () => {
  const difficulty = $("quiz-difficulty").value;
  const numQuestions = parseInt($("quiz-num").value, 10);
  const statusEl = $("quiz-status");
  $("btn-quiz-start").disabled = true;
  setStatus(statusEl, "Generating quiz questions (Agent 3, one LLM call)...", "loading");
  try {
    const data = await postJSON("/api/quiz/start", {
      session_id: sessionId,
      difficulty,
      num_questions: numQuestions,
    });
    setStatus(statusEl, "", "");
    $("quiz-config").classList.add("hidden");
    $("quiz-report").classList.add("hidden");
    showQuestion(data.question);
  } catch (err) {
    setStatus(statusEl, err.message, "error");
  } finally {
    $("btn-quiz-start").disabled = false;
  }
});

function showQuestion(q) {
  $("quiz-question").classList.remove("hidden");
  $("quiz-question").querySelector(".quiz-meta").textContent =
    `Question ${q.index + 1}/${q.total} — ${q.difficulty} — ${q.topic}`;
  $("quiz-question-text").textContent = q.question;
  $("quiz-answer").value = "";
  $("quiz-feedback").textContent = "";
  $("quiz-feedback").className = "";
  $("quiz-answer").focus();
}

$("btn-quiz-submit").addEventListener("click", submitQuizAnswer);
$("quiz-answer").addEventListener("keydown", (e) => {
  if (e.key === "Enter") submitQuizAnswer();
});

async function submitQuizAnswer() {
  const answer = $("quiz-answer").value.trim();
  $("btn-quiz-submit").disabled = true;
  try {
    const data = await postJSON("/api/quiz/answer", { session_id: sessionId, answer });
    const fb = $("quiz-feedback");
    fb.className = data.is_correct ? "correct" : "incorrect";
    let text = (data.is_correct ? "Correct! " : "Not quite. ") + data.feedback;
    if (!data.is_correct && data.correct_answer) {
      text += ` (Expected: ${data.correct_answer})`;
    }
    fb.textContent = text;

    if (data.done) {
      setTimeout(() => showReport(data.report), 900);
    } else {
      setTimeout(() => showQuestion(data.question), 900);
    }
  } catch (err) {
    setStatus($("quiz-status"), err.message, "error");
  } finally {
    $("btn-quiz-submit").disabled = false;
  }
}

function showReport(report) {
  $("quiz-question").classList.add("hidden");
  $("quiz-report").classList.remove("hidden");
  $("quiz-score").textContent = `Score: ${report.score}/${report.total} (${report.percentage}%)`;

  const strongEl = $("quiz-strong");
  strongEl.innerHTML = "";
  (report.strong_areas.length ? report.strong_areas : ["(none yet)"]).forEach((a) => {
    const li = document.createElement("li");
    li.textContent = a;
    strongEl.appendChild(li);
  });

  const weakEl = $("quiz-weak");
  weakEl.innerHTML = "";
  (report.weak_areas.length ? report.weak_areas : ["(none)"]).forEach((a) => {
    const li = document.createElement("li");
    li.textContent = a;
    weakEl.appendChild(li);
  });
}

$("btn-quiz-again").addEventListener("click", () => {
  $("quiz-report").classList.add("hidden");
  $("quiz-config").classList.remove("hidden");
  setStatus($("quiz-status"), "", "");
});
