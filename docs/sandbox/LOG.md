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

## Code map
Branch `sandbox_mcp` (= `sandbox` + teammates' `mcp-server`). Packaging: `src` is the
installed package, entry point `src.sandbox.__main__:main`, child run as
`-m src.sandbox.child`. `uv run sandbox` works; flake8 + mypy clean.

| Side | File | Role |
|---|---|---|
| Shared | `models.py` | `SandboxConfig`, `ExecutionResult`, `Outcome` (all on `SandboxModel`), `Utf8Str` |
| | `protocol.py` | `Code`, `ToolCall`, `ToolResult` + `TypeAdapter` constants |
| | `channel.py` | `Channel`: one JSON line per message, `receive(adapter)` |
| | `errors.py`, `constants.py` | exceptions; bounds, grace periods, exit codes |
| Child | `child.py` | entry point: config from argv, signal handlers, main loop |
| | `worker.py` | `SandboxWorker`: `execute()`, tracebacks, timers, tool proxies |
| | `namespace.py` | `build_namespace`: builtins, `safe_import`, `final_answer` |
| Parent | `__main__.py`, `args.py`, `loader.py` | CLI, config loading |
| | `sandbox.py` | `Sandbox`: spawn/respawn, `execute()`, hard timer, `_run_tool` |
| | `repl.py` | interactive REPL on `Sandbox` |

Teammates' code (not ours): `src/mcp_server/` (servers, tools, `McpClient`),
`mcp_tools_*.py` at the root, `src/errors.py`, `src/constants.py`.

**Works:** config + validation, import allowlist, restricted builtins, `final_answer`,
LLM tracebacks, soft + hard timeout (partial stdout kept), child death → respawn, Ctrl-C,
tool-call round trip with a local `echo` tool.
**Not yet:** MCP (no real tools), filesystem, network, memory limits, sandbox manual.

## Next
1. **Item 12:** register the wrappers in the worker (hand-written tool list), fix E501,
   re-run the end-to-end test; then item 13 (manual).
2. **Item 9:** MCP probe script, see `scratch/INSTRUCTIONS.md`.
3. Tell the team: `mcp_tools_mbpp.py` crashes without a transport argument (the subject
   runs it with none); who owns the MCP client; `read_file`'s `end_line = inf` default
   isn't valid JSON (use `None`); `McpClient` session per call (`docs/mcp_session_issue.md`).
4. **Item 10:** MCP client in the parent (option A, see `DECISIONS.md` › MCP).
