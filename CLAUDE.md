# Agent Smith (42, rank 5)

Team project: bturro, shapetit, chehir. **bturro owns the sandbox** (subject §V.2).
Full subject: `agent_smith.pdf`. Learning project, so the global no-code / hint-first rules apply.

## Work log
Sandbox docs live in `docs/sandbox/`. **Update them whenever a task is completed**, without
being asked, each fact in exactly one file (keep their condensed style):
- `LOG.md`: session entry, code map (only if files/roles changed), "Next";
- `TODO.md`: tick or add items, open questions (one line per done item, no changelogs);
- `DECISIONS.md`: what was decided, why, what was rejected;
- `CONCEPTS.md`: what was learned.
Implementation details and test lists belong in the code and commit messages, not here.

## What it is
A code agent: the LLM writes Python, the sandbox runs it, and the output goes back to the LLM. Loop: **Thought → Code → Observation** until `final_answer()`.
Pipeline: Orchestrator → LLM API → code extraction → **Sandbox (Python interp + MCP client)** → MCP server (separate process).
Benchmarks: **MBPP** (algorithmic problems) and **SWE-bench Verified** (real bug fixes inside Docker).

## Hard constraints
- Python **3.10**, **uv**, Pydantic models + JSON config files
- No agent frameworks (smolagents, langgraph, crewai, autogen, llama-index); the loop is our own code
- Sandbox security uses the **stdlib only** (no RestrictedPython)
- Free LLM tiers only; multiple providers and **multiple API keys per provider with rotation**
- No hardcoded keys; read them from env/.env. Crashes during evaluation = fail.

## Sandbox requirements (§V.2)
- CLI: `uv run sandbox [config.json]`, `--mcp-stdio "<cmd>"`, `--mcp-server <URL>`
- Interactive REPL mode that exits on `exit` or EOF
- `SandboxConfig`: `authorized_imports` (an allowlist; `mod.*` allows submodules), `allowed_directories`
  (`/testbed`, `/tmp/agent`), `max_execution_time_seconds=30`, `max_memory_mb=512`
- Enforce: import allowlist, path allowlist, no network, timeout, memory limit, restricted builtins
- `final_answer(str)` is a sandbox builtin, **not** an MCP tool, and is always present
- MCP tools are discovered dynamically and exposed as Python functions. Must support stdio **and** streamable HTTP, and work with an **unknown** server
- Auto-generate a "sandbox manual" (tool names, descriptions, params) for the system prompt
- Do not swallow `KeyboardInterrupt` / `SystemExit`
- Give explicit feedback for: no code block, malformed block, timeout + partial output, truncated output, syntax/lint error after an edit
- Graded by `exam_sandbox.sh`: import, builtin, network, path, timeout, memory, MCP protocol. **All must pass.**

## Other parts (teammates)
- MBPP agent + `run_tests` MCP tool (`mcp_tools_mbpp.py` at repo root). Limits: 10 iterations, 6k in / 1.5k out tokens, 120s. Pass 4/5.
- SWE-bench agent + tools: read_file, edit_file, list_files, search_code, search_function_or_class_definition_in_code,
  find_references, run_tests, get_patch, run_command (`mcp_tools_swebench.py`). Uses `TESTBED_PATH`. Limits: 30 iterations, 300k / 10k tokens, 900s. Pass 2/3.
- `StepMetrics` / `SolutionOutput` Pydantic models (subject p.11–12) → `solution.json`
- `BENCHMARK_REPORT.md`: ≥5 models, ≥2 providers, ≥3 SWE-bench tasks, plus an ablation study

## Repo state
Skeleton only: `src/`, `docs/`, empty `Makefile`, `pyproject.toml`, `README.md` template.
