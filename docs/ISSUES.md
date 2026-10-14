# GitHub Issues
A list of every issue that needs to be completed. Each issue has a title, labels, a short description, and acceptance criteria. Issues are grouped by milestone and roughly ordered by dependency.

**Initial schedule:** 15 October 2026 – 15 November 2026. Dates are planned targets; overlapping ranges reflect parallel work on related components. This is an aggressive one-month schedule for the full scope.

It is important to keep in mind that this schedule is only a rough draft, and is subject to change.



# Milstones

## Milestone 1: Foundation

### 1. Initialize project scaffolding with uv
**Start:** 2026-10-15 | **End:** 2026-10-15

**Labels:** `setup`

Create the repo skeleton: `pyproject.toml` (managed with `uv`, Python 3.10), `.gitignore`, package layout, `.env.example`, and a settings loader that reads API keys from `.env`.
- [ ] `uv sync` yields a working environment on Python 3.10
- [ ] `.env` is git-ignored; `.env.example` lists every expected variable
- [ ] Settings loader reads keys only from the environment, never from source
- [ ] Missing or invalid env vars produce a clear error message, not a traceback

### 2. Define central error model and graceful error handling
**Start:** 2026-10-15 | **End:** 2026-10-16

**Labels:** `setup`, `errors`

Create a shared exception hierarchy (sandbox, provider, MCP, parsing, budget) and a top-level handler so no uncaught exception crashes the agent.
- [ ] Every module raises/handles typed exceptions
- [ ] Errors are converted to explicit, LLM-readable observations when they occur inside the loop
- [ ] No bare `except:` anywhere; `KeyboardInterrupt` and `SystemExit` are never swallowed

---

## Milestone 2: LLM Providers

### 3. Provider abstraction layer
**Start:** 2026-10-16 | **End:** 2026-10-17

**Labels:** `llm`

Define an abstract provider interface (`generate(messages, max_tokens, ...) -> response + usage`) so providers can be swapped without refactoring the agent.
- [ ] Abstract base class and a normalized response type (text, token usage, finish reason)
- [ ] Provider registry/factory selectable by config or CLI flag
- [ ] Agent code has zero provider-specific imports

### 4. Implement first free LLM provider
**Start:** 2026-10-17 | **End:** 2026-10-18

**Labels:** `llm`

Implement a concrete provider against a free-tier API (e.g. Gemini, Groq, OpenRouter free models, Mistral free tier).
- [ ] Works end-to-end with a free model
- [ ] Respects `max_tokens` and reports reasoning/thinking tokens in usage
- [ ] API errors are mapped to the typed error model

### 5. Implement second free LLM provider
**Start:** 2026-10-19 | **End:** 2026-10-20

**Labels:** `llm`

Implement a second provider to prove the abstraction and enable multi-provider support.
- [ ] Same interface, different vendor
- [ ] Switching providers requires only a config change

### 6. Multiple API tokens per provider
**Start:** 2026-10-19 | **End:** 2026-10-20

**Labels:** `llm`

Support a list of keys per provider via `.env` (e.g. `PROVIDER_API_KEYS=k1,k2,k3` or numbered variables).
- [ ] Key pool loaded and validated at startup
- [ ] No key ever logged or printed in full


### 7. Token rotation on rate-limit and quota exhaustion
**Start:** 2026-10-20 | **End:** 2026-10-21

**Labels:** `llm`

Detect 429/quota errors and rotate to the next key, with cooldown tracking per key.
- [ ] Rate-limited keys are put on cooldown and skipped
- [ ] Rotation is transparent to the agent loop
- [ ] Retries are counted in usage tracking
- [ ] When all keys are exhausted, a clear error is raised (or fallback is triggered, see #8)

### 8. Provider fallback (recommended)
**Start:** 2026-10-21 | **End:** 2026-10-22

**Labels:** `llm`, `enhancement`

When every key for a provider is exhausted or the provider is down, fall back to the next configured provider.
- [ ] Ordered fallback chain configurable
- [ ] Fallback events logged and counted

### 9. Retry and backoff policy
**Start:** 2026-10-20 | **End:** 2026-10-21

**Labels:** `llm`, `errors`

Add bounded retries with exponential backoff for transient failures (timeouts, 5xx, network).
- [ ] Retries never exceed the task time limit
- [ ] Each retry is recorded in usage tracking

### 10. Usage tracking
**Start:** 2026-10-18 | **End:** 2026-10-20

**Labels:** `llm`

Track tokens (input/output/reasoning), retries, latency, and requests, per iteration and per task.
- [ ] Tracker records every LLM request
- [ ] Per-task summary printed and saved (JSON)
- [ ] Cumulative totals are exposed to the budget enforcer (#31)

---

## Milestone 3: Sandbox

### 11. Sandbox config models (Pydantic + JSON)
**Start:** 2026-10-18 | **End:** 2026-10-19

**Labels:** `sandbox`

Define Pydantic models for sandbox settings (allowed imports, blocked builtins, filesystem roots and permissions, network policy, timeout, memory limit) with JSON file loading.
- [ ] JSON config validates against the models with helpful error messages
- [ ] Default configs shipped for MBPP and SWE-bench
- [ ] Every restriction below reads from this config

### 12. Sandbox executor core
**Start:** 2026-10-19 | **End:** 2026-10-21

**Labels:** `sandbox`

Execute model-generated Python in an isolated subprocess, capturing stdout, stderr, exceptions and return values, with variable state persisting between iterations.
- [ ] Code runs in a child process, not the agent process
- [ ] stdout/stderr and tracebacks are returned as observations
- [ ] State persists between iterations within a task

### 13. Import restrictions
**Start:** 2026-10-21 | **End:** 2026-10-22

**Labels:** `sandbox`, `security`

Use a custom `__import__` (stdlib only) enforcing an allowlist from config.
- [ ] Disallowed imports raise a clear error that is shown to the LLM
- [ ] Submodule imports and `importlib`/`__import__` tricks are covered

### 14. Restricted builtins
**Start:** 2026-10-22 | **End:** 2026-10-23

**Labels:** `sandbox`, `security`

Build a curated `__builtins__` dict that removes dangerous names (`eval`, `exec`, `compile`, `open`, `__import__`, `globals`, etc.) as configured.
- [ ] Blocked builtins raise a clear error
- [ ] Known escapes (`__subclasses__`, `__class__.__mro__`, `getattr` chains) are mitigated

### 15. Filesystem restrictions
**Start:** 2026-10-23 | **End:** 2026-10-25

**Labels:** `sandbox`, `security`

Restrict file access to allowed directories and modes via wrapped `open`, `os`, `pathlib`, and `shutil`.
- [ ] Reads/writes outside allowed roots are denied
- [ ] Path traversal and symlink escapes are handled
- [ ] Read-only vs read-write paths are configurable

### 16. Block network access
**Start:** 2026-10-24 | **End:** 2026-10-25

**Labels:** `sandbox`, `security`

Disable `socket` creation and related modules inside the sandbox using the standard library only.
- [ ] Outbound connections fail with an explicit message
- [ ] Sandbox can still talk to the MCP bridge (see #17)

### 17. Tool bridge: MCP tools callable as Python functions
**Start:** 2026-10-25 | **End:** 2026-10-27

**Labels:** `sandbox`, `mcp`

Because the sandbox has no network, build an IPC bridge (pipes/stdio) that injects Python function stubs for each tool and routes calls to the host/MCP client.
- [ ] `read_file(...)` etc. can be called directly from sandbox code
- [ ] Arguments and results are serialized safely
- [ ] Tool errors come back as exceptions or observations with explicit messages
- [ ] Works for dynamically discovered tools from unknown servers

### 18. Execution timeout
**Start:** 2026-10-26 | **End:** 2026-10-27

**Labels:** `sandbox`

Enforce a per-execution timeout inside the sandbox, returning partial output.
- [ ] Runaway loops are killed
- [ ] Partial stdout is returned with an explicit "timeout, output partial" notice
- [ ] Child processes are cleaned up

### 19. Memory use limits
**Start:** 2026-10-26 | **End:** 2026-10-27

**Labels:** `sandbox`

Limit memory via `resource.setrlimit` (stdlib) in the sandbox process.
- [ ] Exceeding the limit produces a clear `MemoryError` observation, not a crash of the agent
- [ ] Limit is configurable

### 20. Let `KeyboardInterrupt` and `SystemExit` propagate
**Start:** 2026-10-27 | **End:** 2026-10-28

**Labels:** `sandbox`, `errors`

Ensure sandboxed code (and sandbox internals) never silently catches these; they must reach the agent loop.
- [ ] `sys.exit()` in sandbox code surfaces in the agent loop
- [ ] Ctrl+C is handled cleanly by the agent loop
- [ ] Unit tests cover both

### 21. `final_answer` tool provided by the sandbox
**Start:** 2026-10-28 | **End:** 2026-10-29

**Labels:** `sandbox`

Implement `final_answer(...)` inside the sandbox (not the MCP server) so calling it ends the task and returns the result to the agent loop.
- [ ] Calling it terminates the run and returns the value
- [ ] Works for both MBPP (code) and SWE-bench (patch) modes

### 22. Agent manual
**Start:** 2026-10-29 | **End:** 2026-10-30

**Labels:** `sandbox`, `docs`

Generate a manual for the agent that explains how each tool works (signature, arguments, return values, examples, limits), including dynamically discovered tools.
- [ ] Manual generated from tool schemas plus hand-written notes
- [ ] Included in the system prompt within token budgets

### 23. Sandbox security test suite
**Start:** 2026-10-29 | **End:** 2026-11-01

**Labels:** `sandbox`, `security`, `testing`

Write tests for escape attempts across imports, builtins, filesystem, network, memory, and timeouts.
- [ ] Each restriction has positive and negative tests
- [ ] Tests run via `uv run pytest`

---

## Milestone 4: MCP Server and Tools

### 24. MCP server skeleton
**Start:** 2026-10-22 | **End:** 2026-10-23

**Labels:** `mcp`

Create the MCP server with tool, resource, and prompt registration.
- [ ] Server starts and lists capabilities
- [ ] Shared code for both entry points (MBPP, SWE-bench)


### 25. stdio transport
**Start:** 2026-10-23 | **End:** 2026-10-24

**Labels:** `mcp`

- [ ] Server runs over stdio and the client can connect, list, and call tools

### 26. Streamable HTTP transport
**Start:** 2026-10-24 | **End:** 2026-10-26

**Labels:** `mcp`

- [ ] Server runs over streamable HTTP
- [ ] Same tools/resources/prompts behave identically across transports

### 27. Expose MCP resources
**Start:** 2026-10-26 | **End:** 2026-10-27

**Labels:** `mcp`

Expose useful resources (e.g. repo file tree, agent manual, task description).
- [ ] Resources are listable and readable by the client

### 28. Expose MCP prompts
**Start:** 2026-10-26 | **End:** 2026-10-27

**Labels:** `mcp`

Expose prompts (e.g. MBPP and SWE-bench system prompt templates).
- [ ] Prompts are listable and retrievable with arguments

### 29. File system tools
**Start:** 2026-10-27 | **End:** 2026-10-29

**Labels:** `tools`

Implement `list_files(directory, pattern)`, `read_file(filepath, start_line, end_line)`, `edit_file(filepath, old_str, new_str)`.
- [ ] Each works standalone, independent of the agent loop
- [ ] `read_file` supports line ranges and reports truncation when output is too large
- [ ] `edit_file` fails explicitly if `old_str` is not found or not unique
- [ ] `edit_file` runs a syntax check and lint after editing and reports violations to the LLM
- [ ] Paths respect filesystem restrictions

### 30. Code search tools
**Start:** 2026-10-28 | **End:** 2026-10-30

**Labels:** `tools`

Implement `search_code(pattern, file_pattern)`, `search_function_or_class_definition_in_code(name)`, `find_references(name, filepath, line)`.
- [ ] Definition search uses `ast` for Python
- [ ] `find_references` resolves by name and location
- [ ] Results are capped with an explicit truncation notice
- [ ] Each works standalone

### 31. Execution tools
**Start:** 2026-10-29 | **End:** 2026-11-01

**Labels:** `tools`

Implement `run_command(command, workdir)`, `run_tests()` for SWE-bench, `run_tests(code, test_list)` for MBPP, and `get_patch()`.
- [ ] `run_command` has a timeout and output cap with truncation notices
- [ ] SWE-bench `run_tests()` runs the relevant test suite and returns a summarized result
- [ ] MBPP `run_tests` executes candidate code against the test list safely
- [ ] `get_patch()` returns a valid `git diff`
- [ ] Each works standalone

### 32. Root-level MCP tool files
**Start:** 2026-10-30 | **End:** 2026-10-31

**Labels:** `mcp`

Create `mcp_tools_mbpp.py` and `mcp_tools_swebench.py` at the repository root exposing the mandatory tools for each benchmark.
- [ ] Both files are at the repo root
- [ ] Each exposes exactly the tools needed for its benchmark

### 33. Tool output truncation handling
**Start:** 2026-11-01 | **End:** 2026-11-02

**Labels:** `tools`, `errors`

Standardize truncation across all tools.
- [ ] Every tool truncates at a configurable limit
- [ ] A clear "output truncated: N lines/chars omitted" marker is always appended

### 34. Tool unit tests (standalone)
**Start:** 2026-11-01 | **End:** 2026-11-03

**Labels:** `testing`

- [ ] Every mandatory tool is tested without the agent loop
- [ ] Edge cases covered: missing files, bad ranges, no matches, syntax errors

---

## Milestone 5: MCP Client and Unknown-Server Support

### 35. MCP client for stdio and HTTP
**Start:** 2026-11-02 | **End:** 2026-11-04

**Labels:** `mcp`

Implement a client that connects over either transport, selected by config.
- [ ] Connection lifecycle (init, list, call, close) handled with error handling
- [ ] Connection failures give clear errors

### 36. Dynamic tool discovery and Python wrapper generation
**Start:** 2026-11-04 | **End:** 2026-11-05

**Labels:** `mcp`, `sandbox`

Discover tools from any MCP server at runtime, generate sandbox-callable Python functions with docstrings from the JSON schemas, and add them to the manual.
- [ ] Works with the project's own server and a third-party server
- [ ] Handles arbitrary parameter types and tool name sanitization

### 37. Mandatory tool integration check
**Start:** 2026-11-05 | **End:** 2026-11-06

**Labels:** `mcp`, `agent`

Ensure the mandatory tools are always available to the agent, and validate at startup that the connected server provides them.
- [ ] Clear startup error if mandatory tools are missing


### 38. Test with an unknown third-party MCP server
**Start:** 2026-11-06 | **End:** 2026-11-07

**Labels:** `mcp`, `testing`

- [ ] Agent runs successfully against at least one external MCP server (e.g. the reference filesystem server)
- [ ] No hardcoded assumptions about tool names beyond the mandatory set

---

## Milestone 6: Agent Core

### 39. Agent loop (Thought → Code → Observation)
**Start:** 2026-11-06 | **End:** 2026-11-07

**Labels:** `agent`

Implement the iterative loop: prompt LLM, parse response, execute in sandbox, feed observation back, repeat until `final_answer` or limits.
- [ ] Configurable max iterations
- [ ] Terminates cleanly on `final_answer`, budget exhaustion, or fatal error
- [ ] Every iteration is logged

### 40. Multi-format function calling parsers
**Start:** 2026-11-07 | **End:** 2026-11-08

**Labels:** `agent`

Support four formats: Python code blocks, JSON, XML, and ReAct.
- [ ] Parser per format, normalized into a common tool-call representation
- [ ] Format selected by config/CLI
- [ ] JSON/XML/ReAct calls are translated into sandbox executions
- [ ] Unit tests with valid and malformed samples for each format

### 41. Response parsing error feedback
**Start:** 2026-11-08 | **End:** 2026-11-09

**Labels:** `agent`, `errors`

Give the LLM explicit feedback for parsing problems.
- [ ] If no valid code block is found, an observation explains the expected format
- [ ] If a block is malformed but interpreted anyway, the observation explains how it was interpreted (e.g. unclosed fence, wrong language tag)
- [ ] Tested for each format

### 42. System prompt design
**Start:** 2026-11-08 | **End:** 2026-11-10

**Labels:** `agent`

Design system prompts (instructions, tool docs, example reasoning and responses) for each format and each benchmark.
- [ ] Templates for MBPP and SWE-bench, parameterized by format
- [ ] Includes few-shot examples of thought/code/observation
- [ ] MBPP prompt fits within the 6,000 input token cumulative budget across iterations

### 43. Budget and hard-limit enforcement
**Start:** 2026-11-09 | **End:** 2026-11-10

**Labels:** `agent`, `limits`

Enforce hard limits by task: iterations, cumulative input and output tokens (including reasoning tokens), and time.

| Metric | MBPP | SWE-bench |
|---|---|---|
| Max iterations | 10 | 30 |
| Max input tokens | 6,000 | 300,000 |
| Max output tokens | 1,500 | 10,000 |
| Timeout | 120s | 900s |

- [ ] Token counting before each request (estimate) and after (actual)
- [ ] Per-request `max_tokens` is derived from the remaining output budget
- [ ] Agent stops and submits its best answer before exceeding any limit
- [ ] Limits configurable per benchmark profile

### 44. Context management
**Start:** 2026-11-10 | **End:** 2026-11-11

**Labels:** `agent`, `limits`

Keep the conversation within input-token limits (observation truncation, history summarization or pruning).
- [ ] Old observations are compacted when the budget gets tight
- [ ] The MBPP flow works within 6,000 cumulative input tokens

### 45. External timeout and process handling
**Start:** 2026-11-11 | **End:** 2026-11-12

**Labels:** `agent`, `limits`

Make the agent process safe to be force-killed externally: run in its own process group, handle `SIGTERM` gracefully (flush logs/usage), and make sure child processes die with it.
- [ ] Wrapper script/test that kills with `SIGTERM` then `SIGKILL`
- [ ] No orphaned sandbox or MCP server processes after kill

---

## Milestone 7: Benchmark Agents

### 46. MBPP agent
**Start:** 2026-11-10 | **End:** 2026-11-11

**Labels:** `agent`

Dedicated agent configuration for MBPP: prompt, tools, limits, and answer extraction.
- [ ] Solves tasks using `run_tests(code, test_list)` and `final_answer`
- [ ] Respects the MBPP hard limits

### 47. MBPP runner and evaluation script
**Start:** 2026-11-11 | **End:** 2026-11-12

**Labels:** `agent`, `testing`

Load MBPP tasks, run the agent, and report pass rate and usage.
- [ ] Reproducible runs over a sample of tasks
- [ ] Reports pass rate, tokens, iterations, and latency

### 48. SWE-bench agent
**Start:** 2026-11-11 | **End:** 2026-11-12

**Labels:** `agent`

Dedicated agent for SWE-bench: localization, editing, testing, and patch submission, autonomously.
- [ ] Uses search, read, edit, `run_tests`, and `get_patch` tools
- [ ] Submits a patch via `final_answer`
- [ ] Respects the SWE-bench hard limits

### 49. SWE-bench environment setup and runner
**Start:** 2026-11-12 | **End:** 2026-11-13

**Labels:** `agent`, `testing`

Prepare repo checkouts at the base commit, run the agent, and evaluate resulting patches.
- [ ] Per-instance workspace setup and cleanup
- [ ] Runner collects patch and usage
- [ ] Evaluation of the patch against the instance tests

### 50. SWE-bench strategy tuning
**Start:** 2026-11-13 | **End:** 2026-11-14

**Labels:** `agent`

Tune prompts and workflow (e.g. locate → reproduce → fix → verify) to fit in 30 iterations.
- [ ] Measured improvement on a sample of instances

---

## Milestone 8: CLI and REPL

### 51. Command-line interface
**Start:** 2026-11-12 | **End:** 2026-11-13

**Labels:** `cli`

Mandatory CLI with options for benchmark mode, provider, model, function-calling format, MCP transport and server, sandbox config path, and verbosity.
- [ ] `--help` documents all options
- [ ] Invalid options give clear errors

### 52. REPL interface
**Start:** 2026-11-13 | **End:** 2026-11-14

**Labels:** `cli`

Interactive prompt loop where the user types tasks and the agent runs them.
- [ ] Working `exit` command (and clean handling of Ctrl+D/Ctrl+C)
- [ ] Agent state resets properly between prompts
- [ ] Errors in one prompt don't kill the REPL

---

## Milestone 9: Quality, Docs and Final Checks

### 53. Error-feedback test suite
**Start:** 2026-11-13 | **End:** 2026-11-14

**Labels:** `testing`, `errors`

Verify the LLM receives explicit feedback in all required situations.
- [ ] No valid code block found
- [ ] Malformed block interpreted anyway (explanation present)
- [ ] Edit introduced a syntax error or lint violation
- [ ] Tool output truncated
- [ ] Execution timeout with partial output

### 54. End-to-end integration tests
**Start:** 2026-11-13 | **End:** 2026-11-15

**Labels:** `testing`

- [ ] MBPP and SWE-bench runs on sample tasks across all four formats
- [ ] stdio and HTTP transports both exercised
- [ ] Key rotation exercised with simulated rate limits

### 55. Hardcoded-secret audit
**Start:** 2026-11-14 | **End:** 2026-11-14

**Labels:** `security`

- [ ] Repo and git history scanned for API keys
- [ ] `.env` untracked; `.env.example` contains placeholders only

### 56. Documentation
**Start:** 2026-11-14 | **End:** 2026-11-15

**Labels:** `docs`

- [ ] README: install with `uv`, configure `.env`, run the CLI, run benchmarks
- [ ] Documented sandbox config schema and example JSON
- [ ] Documented how to add providers and MCP servers

### 57. Final hard-limit and requirements verification
**Start:** 2026-11-15 | **End:** 2026-11-15

**Labels:** `testing`, `release`

Run a full dry run against the hard limits and walk through `REQUIREMENTS.md`.
- [ ] No task exceeds iterations, tokens, or timeout across a benchmark sample
- [ ] Every checkbox in `REQUIREMENTS.md` is confirmed