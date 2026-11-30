# Sandbox work log (bturro)

Where the sandbox stands and what's next. Start here.

| File | Contents | Changes |
|---|---|---|
| `LOG.md` (this) | sessions, code map, next steps | every session |
| [`TODO.md`](TODO.md) | full roadmap + open questions | when an item starts/ends |
| [`DECISIONS.md`](DECISIONS.md) | what was decided, why, what was rejected | when a decision is made |
| [`CONCEPTS.md`](CONCEPTS.md) | what was learned (Python, OS, tooling) | when something is learned |

## Sessions
- **2026-10-16 → 18**: read the subject, designed the sandbox from first principles,
  interactive REPL.
- **2026-10-19**: config validation, timeout/kill design, parent⇄child protocol, MCP
  proxying (design only). Enforcement layers, how imports work.
- **2026-10-21 → 22**: `final_answer` storage, `safe_import` (submodules vs attributes,
  modules as attributes, wildcard imports), `execute()` split.
- **2026-10-25**: `ExecutionResult` cleanup, `execute()` finished, `SandboxWorker`, LLM
  tracebacks across steps, REPL `"single"` mode, config bounds, process experiments.
- **2026-10-26**: transport layer: `Channel` (NDJSON), `protocol.py` adapters, child
  main loop. Designed the `Sandbox` parent API.
- **2026-10-27 → 28**: `Sandbox` parent (spawn, `execute`, close), child death → reset
  + respawn, unencodable strings, step numbering owned by the parent.
- **2026-10-29**: soft timeout, REPL on `Sandbox`, Ctrl-C handling, tool-call round trip
  (`echo`) with both timers paused, `SIGTERM` handler (written by Claude). Async basics.
- **2026-10-30**: `src` as the installed package (written by Claude); merged
  `mcp-server` into `sandbox_mcp`, deps cleaned; read the teammates' MCP code; MCP
  client lifetime design (option A); item 9 guide in `scratch/INSTRUCTIONS.md`; work log
  split into `docs/sandbox/`. `McpClient` per-call session issue written up for the team
  (`docs/mcp_session_issue.md`). 2c: `Utf8Str` on the models (written by Claude). Item 5 read through. Item 6
  tests all pass in a real terminal; parent notes also into `full_traceback`. 6b: hard
  timer re-armed on Ctrl-C during a tool (written by Claude).
  Item 11: `run_tests` wrapper written by hand, tested end to end.
  Item 12 started: `make_tool_fn` in `namespace.py` written by hand, unit-tested;
  wrappers not registered yet (the sandbox has no tools right now).
- **2026-10-31**: item 12 continued. Wrappers registered by `build_namespace` (by hand);
  `validate_tool_names` in the parent at startup (by hand, messages by Claude); MCP layer
  decided **separate** from `Sandbox`; tools split into data (specs) + behavior (one
  `call_fn`); `_run_tool` rewritten on it (by hand); null object `_no_tool_backend` and
  fake tool list in the worker (by Claude). Style review; `Optional` → `X | None`.
  ~1,070 lines of code in `src/sandbox/`. Specs → child via `argv[2]` (by hand);
  `ToolSpec` / `ToolSpecs` models + refactor off dicts (by Claude); tool round trip
  tested end to end through a real `Sandbox`. `RESERVED_BUILTIN_NAMES` (constant by
  Claude, check by hand); startup handshake `Ready` and `Popen`'s `OSError` →
  `SandboxError` (by Claude). Team items gathered in Next.
- **2026-11-02**: async `Sandbox` reconsidered, option A kept (bridge in `McpLayer`).
  Read chehir's new `McpClient` (long-lived session); HTTP `close()` bug reproduced.
  Sandbox constants and errors now live in `src/constants.py` / `src/errors.py`.
  Manual: built by `Sandbox`, once. Callers-don't-mutate contract. `McpLayer` guide
  written (by Claude), then the layer written by hand (anyio portal + `ExitStack`,
  `call` → `str` or `ToolError`; the two `call` messages by Claude). `__main__` wired:
  `run_tests` called from the REPL through the MBPP server over stdio, end to end.
  Decided: tool errors raise `ToolError` in the LLM's code (item 18); then installed
  as a builtin with `__module__ = "builtins"`. Lost server error messages traced to
  the SDK (only its own `ToolError` keeps its text). Items 19–20 planned.
- **2026-11-03**: item 19, tool arguments must be JSON: `json` route chosen, `json`
  messages tested on 3.10 (3.14 adds notes), `default=` callback for the function hint
  (code by Claude, on request). Tuple / int keys kept as conversions. Tests left.
  `--mcp-stdio` command left as typed (`PATH` under `uv run`). Item 20: names renamed
  instead of rejected; ASCII chosen over Unicode (NFKC); `sanitize_tool_name` by hand;
  moved from the layer to `Sandbox` (refactor by Claude, on request). Tests left.
  `Sandbox` now owns the MCP layer (`mcp_server=`), `required_tools` + benchmark
  constants, REPL takes a ready `Sandbox`, `main` catches startup errors (refactor by
  Claude, on request). Tested over stdio with the MBPP server and through the CLI.
  Item 13 designed: read-only `manual` property, built once in `__init__` by
  `manual.py`, sandbox part only (no intro), Python names only, rules that change the
  code (imports, dirs, time limit, `ToolError`). Parent-side name checks split out of
  `namespace.py` into `tool_names.py`; `test.py` deleted; package split into `child/`,
  `parent/`, `cli/` (all by Claude, on request). Startup tests + CLI rerun after.
- **2026-11-04**: item 13: `schema_to_type` (recursion), `format_param`, `format_tool`
  by hand, reviewed in rounds (crashes on bad shapes, `return` in a loop, dict
  iteration); same shape guards added to `make_tool_fn`. `build_manual` by Claude, on
  request; rendered against both servers. Left: wiring, tests, cleanup.
  Token budget is cumulative (manual resent every call: ~75% of MBPP's 6k over 10
  iterations) → `required_tools` into `SandboxConfig` (default `[]`), `configs/mbpp.json`
  + `configs/swebench.json`, manual rules only when they apply (all by Claude, on
  request). Manual compacted: terse wording + `_compact_imports` (by Claude, on
  request): MBPP 440 → 275 tokens. Manual wired into `Sandbox` by hand (read-only
  `manual` property, built once).
  Item 16: escapes reproduced by hand (`print.__self__`, `final_answer.__globals__`,
  traceback walk), then generator / coroutine walks (no dunder), `operator.attrgetter`,
  `typing.sys`. AST check on attributes (`child/ast_check.py` by hand; constants,
  messages, `SyntaxError` location by Claude) wired into `execute()` (parse → check →
  compile the tree, by hand). Found: classes never worked (`__name__` missing, fixed by
  hand), `super` not a builtin. Item 15: filtered module copies (`filter_module` by
  hand, path relinking by Claude); `is_package` unbound fixed (by Claude).
  AST rule narrowed to `__` (by hand). Builtins: class names, `type`, `dir`, the
  exceptions the sandbox raises (by Claude, on request). **`exam_sandbox.sh` run:**
  PASS = only a final marker (read the `FAIL:` lines). Fixes: REPL skips blank /
  comment lines; piped stdin → `cli/script.py`, one step per top-level statement
  (the tests assume REPL semantics); manual also in the namespace as `sandbox_manual`
  (child builds it, `main` wired by hand); tools + `final_answer` also globals
  (`dir()`); branch `sandbox_mcp_fastmcp`: mcp 2.x → 1.30 (the exam's server needs
  `mcp.server.fastmcp`), `spawn` for MBPP `run_tests`, HTTP `close()` fix (all by
  Claude, on request, logged for chehir). `/testbed` vs `TESTBED_PATH` →
  `docs/testbed_environment.md`. `make linux_test_container` (Docker, git set up):
  the exam runs fully on Linux.
- **2026-11-05**: item 17, memory: `RLIMIT_AS`, hard = soft, set once in
  `child/__main__.py` before `Ready`; limit = measured `VmSize` baseline (35,148 KiB) +
  `max_memory_mb`; Linux only, warning elsewhere. `_set_memory_restrictions` by hand
  (`for ... else`, narrow `try`). A debug `print` on the child's stdout broke `Ready`
  (protocol channel). `test_memory.py` passes in Docker.

## Code map
Branch `sandbox_mcp` (= `sandbox` + teammates' `mcp-server`). Packaging: `src` is the
installed package, entry point `src.sandbox.cli.main:main`, child run as
`-m src.sandbox.child` (its `__main__.py`). `uv run sandbox` works; flake8 + mypy clean.
Orchestrator imports: `src.sandbox.parent.sandbox.Sandbox`, `src.sandbox.loader`,
`src.sandbox.models`.

| Dir | File | Role |
|---|---|---|
| `src/sandbox/` (shared) | `models.py` | `SandboxConfig`, `ToolSpec`, `ToolSpecs`, `ExecutionResult`, `Outcome` (all on `SandboxModel`), `Utf8Str` |
| | `protocol.py` | `Code`, `ToolCall`, `ToolResult` + `TypeAdapter` constants |
| | `channel.py` | `Channel`: one JSON line per message, `receive(adapter)` |
| | `loader.py` | `load_sandbox_config` (CLI and orchestrator) |
| | `../errors.py`, `../constants.py` | exceptions; bounds, grace periods, exit codes (shared files) |
| `child/` | `__main__.py` | entry point: config from argv, signal handlers, main loop |
| | `worker.py` | `SandboxWorker`: `execute()` (parse → AST check → compile), tracebacks, timers, tool proxies |
| | `namespace.py` | `build_namespace`: builtins, `safe_import` (filtered module copies), `final_answer`, tool wrappers (`make_tool_fn`, `describe_unsendable`) |
| | `ast_check.py` | `reject_forbidden_attr`: forbidden attributes → `SyntaxError` with location |
| `parent/` | `sandbox.py` | `Sandbox`: owns the `McpLayer`, required tools + renaming, spawn/respawn, `execute()`, hard timer, `_run_tool` → `call_fn` (server name via `_server_names`), `close()` |
| | `mcp_layer.py` | `McpLayer` (item 10): portal + client, `tools`, `call(name, args) -> str` |
| | `tool_names.py` | `sanitize_tool_name`, `assign_python_names`, `check_required_tools`, `validate_tool_names` |
| | `manual.py` | `build_manual(config, tools)` → `Sandbox.manual` (rules, tools as Python signatures, `final_answer`) |
| `cli/` | `main.py` | `uv run sandbox`: args, config, builds the `Sandbox` (startup errors → `[MCPERROR]` / `[CONFIGERROR]`) |
| | `args.py` | argparse, `--mcp-stdio` / `--mcp-server` validation |
| | `repl.py` | interactive REPL on a ready `Sandbox` |
| | `script.py` | piped stdin: one step per top-level statement (`ast`), exit code |

Teammates' code (not ours): `src/mcp_server/` (servers, tools, `McpClient`),
`mcp_tools_*.py` at the root, `src/errors.py`, `src/constants.py`.

**Works:** config + validation, import allowlist, restricted builtins, `final_answer`,
LLM tracebacks, soft + hard timeout (partial stdout kept), child death → respawn, Ctrl-C,
tool-call round trip, real MCP tools over stdio (`McpLayer`), memory limit (Linux).
**Not yet:** MCP over HTTP (chehir's fix), filesystem, network.

## Next
1. **Item 14, audit hook:** PEP 578 + the audit events table; log events first, then
   policy (`open`, `socket.connect`, `subprocess.Popen`, imports).
2. **Files, then network (item 17)** on that hook: path allowlist via `realpath`,
   network blocked even if a config allows `socket` / `urllib`.
3. **Output size limit (item 22)**, then the tests (item 16 attacks, 19, 20, 21, 13, 15).
   Fillers: memory leftovers (item 17), item 16 decisions. Exam runs: repo root,
   `--student-path .`, inside `make linux_test_container`.
4. **Tell chehir:** `docs/testbed_environment.md`, the fixes on `sandbox_mcp_fastmcp`
   (merge), list in `TODO.md` item 23; plus the older list (item 10) and the
   orchestrator points (new `Sandbox` API, `final_answer(get_patch())`, `SandboxError`
   per task, `ToolError` in the LLM's code).
5. **Small:** move `manual.py` to `src/sandbox/`, `.PHONY` on one line, `list_files` leftovers (F841, docstring), REPL
   pending block at EOF, `operator.attrgetter` decision.
6. **Tests:** attack snippets (item 16), items 19, 20, 13, 15.
