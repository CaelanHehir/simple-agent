# Sandbox design decisions (bturro)

What was decided, why, and what was rejected. Grouped by topic; numbers like "item 6"
refer to `TODO.md`.

## Threat model and architecture
- **In-process restriction is not a wall** (proved, see `CONCEPTS.md`): builtins and the
  import allowlist are defense in depth; they stop honest code and shrink what an
  escape can reach. **Assume the escape succeeds and design so it lands on nothing:**
  1. LLM code runs in a **child process** with a fresh interpreter (small class graph);
  2. the child's **environment is scrubbed** (`env={}`, an active step: children
     inherit it by default) → no API keys to find;
  3. no network at the OS level → nothing can be exfiltrated;
  4. filesystem allowlist (`/testbed`, `/tmp/agent`), enforced as low as possible;
  5. timeout + memory cap.
- **Isolation level = process.** Rejected: a thread (shared memory, can't be killed
  cleanly). A container would be stronger, but only SWE-bench gets one (Docker); MBPP and
  `exam_sandbox.sh` run the sandbox directly.
- **`subprocess`, not `multiprocessing`:** explicit `env=`, always-fresh memory, and only
  flat JSON crosses the pipe (pickling buys nothing). Rejected: a fresh child per step +
  pickled state (functions defined by `exec` can't be pickled).
- **One persistent child per task**, alive across all its iterations (the LLM defines a
  function in step 1 and calls it in step 3) → long-lived pipes with framing, no
  `communicate()`. New task → new child (no leaks, reproducible runs). The namespace,
  `answer_storage` and sources live in the worker; everything resets only with a new
  child (new task or respawn after a kill).
- **Layers:** Orchestrator ⇄ `Sandbox` (parent) ⇄ child. The parent holds the keys and
  never execs LLM code. The orchestrator and the REPL only see
  `execute(code) → ExecutionResult`.
- **The REPL spawns a child too**, like the agent: same limits, `"single"` passed through
  `Code.mode`. Both use the same `Sandbox`.
- **`Sandbox` API:** `Sandbox(config)` spawns the child in `__init__`;
  `execute(source, mode="exec") -> ExecutionResult` **always** returns a result (even
  after a kill: message + partial output); `close()` + context manager. The child and the
  MCP connection are its resources.
- **Core vs callers:** `SandboxWorker.execute()` holds compile, exec, exception handling,
  frame filtering. The REPL (input, prompts, `codeop`, exit/EOF, Ctrl-C, printing) and
  the agent both call through `Sandbox`; nothing drives the REPL through stdin.
- **File layout by process** (shared / child / parent, see `LOG.md`): flat package, split
  into subpackages along these lines only if it grows. A file serves **one side**: the
  parent-only name checks left `namespace.py` (child) for `tool_names.py` (2026-11-03).
- **Subpackages `child/`, `parent/`, `cli/`** (2026-11-03, on request), shared files at
  the root (`models`, `protocol`, `channel`, `loader`: the orchestrator loads configs
  too). `child.py` → `child/__main__.py`, so the spawn stays `-m src.sandbox.child`;
  `__main__.py` → `cli/main.py` (entry point updated). Absolute `src.` imports
  everywhere. Rule: **no re-exports in `src/sandbox/__init__.py`** (the child imports
  it: re-exporting `Sandbox` would load the MCP SDK next to the LLM's code); checked:
  importing `child` loads nothing from `parent/`, `cli/`, `mcp`, `anyio`.
- **AST check on attributes** (item 16, 2026-11-04): a speed bump for the obvious
  chains, not a wall (frames above `exec` always hold the real builtins; can't be cut in
  pure Python). Rejects attributes starting with `__` (dunders + mangled names) except
  `ALLOWED_DUNDER_ATTRIBUTES` (harmless ones, for `super().__init__`), plus
  `FORBIDDEN_ATTRIBUTES` (frame entry points without `_`: `gi_frame`, `tb_frame`...).
  Order: forbidden → allowed → `_` (deny wins: a name added to both sets by mistake
  fails closed).
  **Constants, not config:** they are the security policy, a JSON file must not loosen
  them. Not covered (strings, not attributes): `operator.attrgetter`,
  `typing.get_type_hints` (`eval`), `str.format` (read-only, accepted). No check on
  `ast.Name`: a bare name only reaches what the namespace holds on purpose, and a `_`
  rule there breaks `for _ in`, `__name__`. Not on `ast.ImportFrom`: `safe_import`
  already refuses `from random import _os`. A broken invariant (unexpected root node)
  raises `TypeError` outside the `except`: child dies, loud, code not run.
  **`__`, not `_`** (2026-11-04): a single `_` rejected `self._x`, the usual private
  attribute in LLM classes (an iteration lost per class). Private *modules*
  (`random._os`) are dropped by the filtered copies; private non-module attributes of
  the allowed modules give no way out without a dunder. Cost: one layer less on them.
- **Filtered module copies** (item 15, 2026-11-04): `safe_import` never returns a real
  module, but a `ModuleType` copy without the module attributes the allowlist refuses
  (`typing.sys`, `json.codecs`); allowed ones replaced by their own copy (recursive).
  Same rule as the `from x import mod` check, applied to attribute access. Cache (real →
  copy, local to `build_namespace`), registered before recursing: cycles, one copy per
  module. Copies are snapshots: every import relinks the dotted path + `fromlist`
  submodules on the copies, else a later `import x.y` is missing (`AttributeError`)
  and `from x import y` falls back to the **real** `sys.modules["x.y"]`. Rejected: a
  smaller allowlist (doesn't scale: `re` → `enum` → `sys`); audit hooks alone (item 14,
  still planned as the next layer).

## Packaging
- **`src` is the installed package** (2026-10-30): non-standard (`src/` is usually a
  container), but the teammates import `src.errors`, `src.mcp_server...` and the project
  needs one shared top-level name. Rejected: `src/simple_agent/` layout (renames
  everyone's imports). Internal sandbox imports stay relative.

## Channel and protocol
- **What vs how:** `protocol.py` = message models + adapters (data, no I/O);
  `channel.py` = transport (streams, framing, flush). The channel knows nothing about
  message kinds; dispatch (`isinstance(msg, ToolCall)`) belongs to the caller. Test:
  "would the parent-side instance need exactly the same code?" → channel.
- **Framing = NDJSON:** one compact JSON object per line (newlines inside strings are
  escaped).
- Parent → child: `code`, `tool_result`. Child → parent: `tool_call`, `observation`. One
  Pydantic model per kind with `type: Literal[...]` + discriminated union; no fat model
  full of optionals.
- **User prints never reach the protocol:** the child redirects the LLM's stdout into a
  `StringIO` and ships it inside the result.
- **`receive` accepts only what's expected at that point**, via a `TypeAdapter`
  argument. Child: `CODE_ADAPTER` in the main loop, `TOOL_RESULT_ADAPTER` in the tool
  wrappers → no child union. Parent during exec: `PARENT_INCOMING_ADAPTER`
  (`ToolCall | ExecutionResult`). Rejected: `receive(expected: type[T])` (can't express
  the union), accepting both, two methods.
- **Bad message = bug in our own code** → no catch in the child or the channel; a
  `ValidationError` crashes loudly.
- **EOF on the child's stdin = normal shutdown → exit code 0.** `close()`: close the
  channel, wait `CHILD_CLOSE_TIMEOUT_SECONDS`, then `kill()`.
- Config reaches the child as a **JSON string in argv**: one source of truth, nothing on
  disk.
- The child builds its `Channel` **once, before any exec**, from `sys.stdin` and the real
  `sys.stdout`; the worker gets it **via its constructor** (testable with `StringIO`).
- `SystemExit` doesn't need to be a sandbox builtin: the rule is about not **swallowing**
  it, not about letting the LLM raise it.

## Config
- `ConfigDict(extra="forbid", strict=True)`; numeric fields bounded by named constants.
- **Bounds** (`constants.py`, inclusive; MIN / DEFAULT / MAX): time 3 / 30 / 120 s (max ≤
  MBPP task budget; tool calls don't count), memory 64 / 512 / 1024 MB. They catch typos
  and unit mix-ups; max ≥ default or the default config is invalid. Memory min is
  **provisional**: RSS-based (13.6 MB bare, 20.7 MB with pydantic + default allowlist,
  macOS); re-measure under `RLIMIT_AS` in Docker, where virtual size ≫ RSS.
- **Fail closed:** no file → defaults; file given but invalid → clean message, no
  traceback, non-zero exit (never fall back to defaults).
- `sandbox_template.json` mirrors the defaults; test configs use visibly different values
  (invalid ones live in `tests/`).
- `authorized_builtins` lives in `SandboxConfig` (validated against `builtins`).
- **Class and introspection builtins in by default** (2026-11-04): `object`, `super`,
  `property`, `staticmethod`, `classmethod` (LLM classes), `type`, `dir` (the exam's
  builtins and persistence tests use them). Safe once the AST check blocks every
  dunder on what they return (`type(x).__subclasses__`); `int.mro()[-1]` gave `object`
  anyway. Still out: `getattr`, `setattr`, `delattr`, `vars`, `globals`, `locals`,
  `eval`, `exec`, `compile`, `open` (strings → attributes / code the AST never sees).
  Exceptions the sandbox itself raises are catchable by name: `ImportError`,
  `ModuleNotFoundError`, `MemoryError`, `TimeoutError`, `OSError`, `FileNotFoundError`,
  `PermissionError` (an `except ImportError:` was a `NameError` that ended the script).

## Imports (`safe_import`)
In order:
1. `level != 0` → reject.
2. `name` must pass the allowlist.
3. `"*"` in `fromlist` → reject ("import the names you need explicitly"). Expanding
   `__all__` ourselves was judged too risky for security code.
4. For each `fromlist` item, **before** the real import (parent obtained with
   `import_module(name)`, already allowed):
   - parent is a package and `find_spec(name.item)` finds it → submodule → allowlist on
     `name.item`;
   - otherwise, `getattr(parent, item)` is a `ModuleType` → allowlist on its `__name__`
     (blocks `from typing import sys`);
   - otherwise → plain attribute, allowed.
5. Real `__import__`, return its result.

- **Allowlist matching:** exact match, or a *strict* parent with `.*`. `mod.*` does not
  allow `mod`; `a.*` allows `a.b.c`.
- **Everything an import statement binds into the LLM's namespace goes through the
  allowlist.** Plain attribute access (`typing.sys` after `import typing`) is not
  `safe_import`'s job.
- Reject = `raise ImportError` with a clear message; never prints or logs. Missing
  modules: the real import raises `ModuleNotFoundError`.

## Execution and results
- **The LLM is responsible for output:** `"exec"` mode, nothing auto-echoed; it must
  `print()` what it wants to see (subject p. 6). Rejected for now: auto-echo of the last
  expression (`ast.Expr`), kept as an upgrade if models don't print reliably.
- **`final_answer`** = a builtin (not an MCP tool) that writes `answer_storage` **then**
  raises `FinalAnswer` (the storage is the fallback when the LLM swallows the
  exception). Rejects non-`str` with `TypeError`. `except FinalAnswer: pass` = catching
  to *stop*, not to report.
- **"Answer wins":** if `answer_storage` is filled after exec (even if `FinalAnswer` was
  swallowed and the code crashed later), outcome = success; `full_traceback` kept for
  the log. Applied after the `HALTED` check.
- `answer_storage` is reset at the **start** of every `execute()` (per-step state is
  reset at the start, never before the return: an exception skips the end).
- **Errors separate from stdout** (truncating stdout never cuts the error; "did it fail?"
  needs no parsing). Full traceback → `full_traceback` (and later the log, subject
  p. 28); filtered one → `llm_feedback`.
- **Every sandbox note goes into both fields** (soft timeout in the child; late restart,
  pending note, `RESET` message in the parent): the log must show what the LLM was told.
- **`ExecutionResult`:** one type per field; `""` = nothing (no meaning of its own),
  `None` only where empty is a legitimate value (`final_answer("")`). `Outcome` is a
  `(str, Enum)` (`StrEnum` is 3.11+). A final answer is a *success that carries an
  answer*, not its own outcome.
- **`Outcome` = what the caller branches on;** details only the LLM needs go in the
  message. `SUCCESS` / `COMPILE_ERROR` / `RUNTIME_ERROR` / `HALTED` (soft timeout, child
  alive) / `RESET` (child lost, namespace gone).
- **`llm_feedback`** (ex-`llm_error`, ex-`llm_traceback`): everything the LLM should read
  besides its own stdout, errors **and** notes. `SUCCESS` may carry feedback (e.g. "your
  code ran, but the environment was restarted after it").
- **LLM tracebacks:** per-step pseudo-filenames `<sandbox-N>` (N = step, from 1; angle
  brackets so `linecache` never reads a real file); sources kept in the worker's
  `_sources`. Only frames from `_sources` are kept (host/library frames = noise + host
  path leak; the exception line still carries library messages). Format mirrors
  Python's (`  Step N, line M, in f` + code line). Invalid `lineno` → no code line.
- **Unencodable strings (2b, 2c):** every free-text message field (`stdout`,
  tracebacks, `final_answer`, `Code.source`, `ToolResult.content`) is a `Utf8Str`
  (`models.py`): `_utf8_safe` (`backslashreplace`) runs as an `AfterValidator` when the
  message is built, on both sides. Was call sites in the worker (2b); switched once the
  parent needed it too (LLM text, tool output, tool error messages): one declaration per
  field, no call site to forget. Rejected: cleaning in `Channel.send` (it gets a model,
  and `model_dump_json` is what raises: no string to clean yet). `ToolCall.args` not
  covered: a surrogate there fails in the child's `send`, inside the LLM's code → a
  normal traceback. Cost: validation silently changes data (one-way escape).
- `compile()` raises `ValueError` on null bytes on 3.10 → caught with `SyntaxError`, in
  `execute()` and around `codeop` in the REPL.
- stdout: fresh `StringIO` per call, `redirect_stdout` tight around `exec` (inside the
  `try`, so handlers write to the real stdout).
- No `return` in `finally` (it cancels a propagating `KeyboardInterrupt`); the result is
  built after the `try/except`.
- `KeyboardInterrupt` / `SystemExit` are never swallowed: `except Exception` only;
  cleanup = catch, clean up, bare `raise`.
- REPL prompts are plain (`>>> ` / `... `): libedit mangles colored prompts.

## Child death and resets
- **Detection:** `receive` → `None` (EOF) or `BrokenPipeError` on `send` (`try` around
  `send` only, `receive` in `else`). Same path: close + respawn + `RESET` result.
- **The `RESET` message** says the cause (timeout, checked first / unresponsive / killed
  by `SIGxxx` / exit code N), whether the code ran ("not executed, send it again" vs
  "may have partly run, side effects may have happened"), and that the namespace is lost.
  Child died before or during exec are both `RESET`; the difference is one sentence.
- **Anything the parent received is kept** (partial stdout from the child's last words).
- **Step numbers are owned by the parent** (`Sandbox._step`, sent in `Code.step`): state
  that must survive the child lives outside it. A step not sent still consumes its
  number. Rejected: a start offset in argv. Later, the orchestrator may pass the step.
- No replay, no snapshot after a kill: respawn with an **empty namespace** and say so.

- **Startup handshake:** every child's first message is `Ready(error=None | text)`, sent
  after config, tools, worker and signal handlers are set up (`except Exception` →
  `Ready(error=traceback)` + `sys.exit(1)`). `_spawn_child` waits for it: EOF or an error
  → `_close_child` (doesn't trust the child to exit) + `SandboxError` with the child's
  traceback. Covers respawns too. Why: startup death and death mid-run both looked like
  EOF → `RESET` on every step. Rejected: a new `Outcome` (outcomes are for the LLM; it
  can't fix a broken setup). No timeout on the wait: startup does no I/O or loops.
- **`SandboxError` = "this sandbox can't run anymore"**, the one exception callers catch,
  from `Sandbox(...)` and from `execute()` (a failed respawn is the environment: memory,
  process limit, never a code bug since the first spawn worked). `Popen`'s `OSError`
  translated in a **narrow** `try` (only `Popen`, so a bug elsewhere isn't relabeled),
  `from e` keeps the cause. The orchestrator catches it **per task** (task failed,
  run continues): an uncaught crash fails the evaluation. Rejected: retrying the
  respawn (same environment, same failure).

## Memory (item 17, 2026-11-04, done 2026-11-05)
- **`RLIMIT_AS`**: exceeding it fails `mmap` / `brk`, giving a catchable `MemoryError`
  (what `test_memory.py` expects). Rejected: `RLIMIT_RSS` (ignored by modern Linux).
- **Hard = soft, set once** in the child after startup imports, before the main loop.
  Kept for the child's whole life (respawned children set it again). Rejected: lowering
  it around each `execute()` (a liftable limit is liftable by the LLM's code too); a fresh
  child per step (the namespace can't be exported: live objects, unpickling runs code).
- **`max_memory_mb` = the LLM code's budget**: limit = measured baseline +
  `max_memory_mb`. Rejected: `max_memory_mb` as the raw total (the baseline eats an
  unknown share of it). Baseline = `VmSize` after startup imports + init; modules the
  LLM imports later count against its budget (else they're free memory).
- **Enforced on Linux only** (check "is Linux", so an unknown OS gets the warning, not a
  silent pass). Elsewhere: no limit, "memory usage restrictions are not active" on
  **stderr** at startup, before any child (stdout is program output). `RLIMIT_AS` is
  barely enforced on macOS; agent runs happen on Linux / Docker.
- **Baseline or limit can't be set → child fails to start** (`Ready(error=...)`).

## Timeout
- **Two timers:** soft in the child, hard in the parent. MCP waiting time counts for
  **neither** (both pause during a tool call).
- **Design A:** `max_execution_time_seconds` = the time the *code* gets; hard deadline =
  that + `HARD_TIMEOUT_GRACE_SECONDS` (1.5 s, implementation tuning, not policy). The
  grace covers unwind + serialize + pipe; too small → false kills under load, too large →
  wasted budget. Rejected: B (soft at `max - grace`: code gets less than configured).
- **Soft:** `setitimer` in the child; the handler (a worker method) sets `_halted` **then**
  raises `ExecutionTimeout` (a `BaseException`). Nested `try`: the inner `finally`
  disarms, the outer `try` catches. **The outcome comes from the flag, not the
  exception** (the LLM can mask or rewrite the exception chain) → `HALTED` + partial
  stdout + "variables kept but may be incomplete". Rejected: listing changed names
  (misses in-place mutations).
- **Hard:** a `threading.Timer` per `execute()` (a thread starts only once), started
  **before** `send`. Callback: set `_timed_out` **then** `terminate()` → wait
  `SIGTERM_GRACE_SECONDS` → `kill()`. The flag, not the signal number, says "we killed
  it" (the OOM killer also sends `SIGKILL`). Only the main thread respawns. After
  `receive`: `cancel()` + `join()` in a `finally` (one place for every path, Ctrl-C
  included), then branch on (result?, flag?). Rejected: `select` on the buffered pipe
  (false timeouts), reader thread + queue, `setitimer` in the parent (one per process,
  main thread only).
- **Race** (result received + flag set) → return the result, respawn now, append a note.
- **Hard timeout → `RESET`**, not `HALTED` (the environment is lost; "timed out" is in
  the message). `StepMetrics` has no timeout field: a timeout only shows in the text.
- **`SIGTERM` handler (child):** idle → ignored (the parent `kill()`s after the grace).
  Running → sends `ExecutionResult(RESET, stdout=<partial>)` (the only time the child
  sends `RESET`), best effort, then dies from the signal itself (`SIG_DFL` + re-raise,
  exit `-15`; `sys.exit` would raise `SystemExit`, which a swallowing loop catches).
  Useless for long C-level ops → `kill()` covers them. Never allow `signal` in a config.
- **Pausing for tool calls:** child: `remaining, _ = setitimer(ITIMER_REAL, 0)` before
  the call, re-armed with `remaining` in `finally`. Parent: deadline-based (rejected:
  start time + total): `cancel()` + `join()`, `time_left = deadline - monotonic()`, run
  the tool, new `Timer(time_left)`, update the deadline. Grace added once, at the start
  (else 1.5 s free per tool call). Timer already fired when pausing → skip the tool, reset
  path. Resume with what's left, no minimum.
- **Accepted race (Ctrl-C):** the drain gets a result but the hard timer fires before
  `cancel()` → next step `RESET` "not executed", then fine. Window of microseconds.
- Rare case accepted: a `send` blocked past the deadline → `code_sent = False` **and**
  timed out; the timeout only changes the cause.

## Ctrl-C
- **The child runs in its own session** (`start_new_session=True`): the terminal's
  SIGINT reaches only the parent, which decides.
- Parent: `except KeyboardInterrupt` around `receive` → `send_signal(SIGINT)` → drain one
  reply (discarded: one request ⇒ one reply) → if timed out or no reply: close + respawn
  + `_pending_note` → bare `raise` (handling, not swallowing: it still reaches the loop).
  A second Ctrl-C during the drain → `kill()`, same respawn path. Tool calls received
  during the drain are ignored.
- **Ctrl-C during a tool call re-arms the hard timer** (`timer_paused`, `time_left`
  measured before the pause) before draining: else a child that ignores the SIGINT and
  calls a tool again deadlocks with the drain (both waiting) until a second Ctrl-C.
  `cancel()` + `join()` first (the Ctrl-C may land mid-pause: never two timers).
  Answering the drained `ToolCall`s instead: polish (TODO), the timer alone bounds it.
- **The drained reply is discarded, partial stdout included** (accepted): `execute()`
  raises, so no result carries it, and Ctrl-C = a human stopping the run (the LLM never
  sees that step). Unrequested timeouts keep their partial stdout (normal return path).
  If the orchestrator must continue after a Ctrl-C: a custom exception with
  `partial_stdout`. Rejected for now: stashing it in the pending note.
- Child: the SIGINT handler raises `ExecutionInterrupted` only while `_running`
  (otherwise returns: idle race).
- **`_pending_note`:** a reset that happened while raising is told on the next result
  (prepended); dropped if that result is a `RESET` itself (no stacking).

## Tool calls and MCP
- **The MCP connection lives in the parent** (survives child deaths; separate security
  domain; the child has no network). In the child, each tool is a **proxy wrapper** that
  sends a `ToolCall` and blocks until the `ToolResult`.
- **Wrappers live in `namespace["__builtins__"]`**, like `final_answer`: `read_file = 3`
  only *shadows* the tool, `del read_file` brings it back. **Also globals** (2026-11-04):
  `dir()` lists globals only, and every exam MCP test finds tools with `tool in dir()`
  (`final_answer` too). Both places: visible to `dir()`, and the builtins entry is
  still the fallback after `read_file = 3; del read_file`.
- Tools are discovered at runtime; wrappers and the sandbox manual come from the same
  schema. MCP tools run outside the sandbox.
- **Contract** (2026-10-31): `Sandbox(config, call_fn=None, tools=None)`. **Data and
  behavior split:** `tools` = specs only (`list[ToolSpec]`: name, description, schema;
  validated, sent to the child, used for the manual); `call_fn(name, args) -> str` = one
  callable from the MCP layer (a function can't cross the JSON channel). Rejected: a
  `dict[str, Callable]` (no schemas) and a callable inside each spec (stripped before
  sending). `UNAVAILABLE` = name not in the parent's own set of names (never forward a
  name just because the child asked). No `call_fn` → null object `_no_tool_backend`
  (raises → `TOOL_ERROR`), so the type is never `None`. Tools without `call_fn` →
  `ValueError` at startup; `call_fn` without tools = OK (a server with zero tools).
  `_run_tool` → `UNAVAILABLE` (unknown name) / `TOOL_ERROR` (`except Exception`,
  `"Type: message"`) / `SUCCESS`. A non-`str` return → `TOOL_ERROR` "returned int instead
  of str" (a contract violation = our bug, shown, not hidden by `str()`). `_run_tool`
  never knows about MCP.
- **`--mcp-stdio` command run as given** (2026-11-03): `shlex.split`, then the OS looks
  `python` up in `PATH` (no shell); under `uv run`, `.venv/bin` comes first → the
  project's 3.10 with `mcp`. A bad command / path → `[MCPERROR]`, exit 1 (tested).
  Rejected: replacing `python` with `sys.executable` (silently rewrites the user's
  command; `python3.12` on purpose would be lost).
- The MCP layer adapts `CallToolResult` to that contract: text blocks joined, `is_error`
  → **raise** → `TOOL_ERROR` via `_run_tool`.
- **In the child, a failed tool call raises `ToolError`** (2026-11-02, item 18; replaces
  the earlier error strings): `_call_tool` raises instead of returning, so the error
  lands in the LLM's code **at the call line**. `ToolError(Exception)` is a sandbox
  builtin (reserved name), one class shared by the worker and `build_namespace`. Why: a
  code agent; the LLM sees it even without printing (`RUNTIME_ERROR` + `llm_feedback`), a
  traceback at the right line instead of a confusing failure later, Python's own
  convention, and `try/except ToolError` still lets it continue. Not a `BaseException`:
  it's a normal error the LLM may catch, and the worker's `except Exception` must turn it
  into `RUNTIME_ERROR` (`BaseException` = control flow only). A tool that *runs* but
  reports a bad result (`run_tests` with failing tests) is not an error: no raise.
  **Presented as a builtin:** installed by `build_namespace` (so `except ToolError`
  works; otherwise a `NameError` would fire only when a tool fails) and
  `__module__ = "builtins"` (traceback shows `ToolError`, not `src.errors.ToolError`).
  Empty body: no Python-defined method, so no `__globals__` into `src.errors`.
  Rejected: `"[TOOL ERROR] ..."` strings (invisible unless printed; the error string
  flows on as data; only `startswith` can detect it; a JSON-tool-calling convention
  where the string *is* the observation, which doesn't apply to code).
- **Wrapper = a Python function over named args** (item 11): `(*args, **kwargs)`, bound
  with the schema's `properties` order (every param is positional-or-keyword: JSON
  Schema has no positional-only / keyword-only); `required` only for the missing check,
  done last on `bound`. Bad call → `TypeError` with **Python's exact wording** (the LLM
  knows it), names only, never values (a whole `code` string would eat the token
  budget). No type checks (a Python function doesn't either; the server's error comes
  back as a `ToolError`); defaults not filled (left out, the server applies them). The
  tool name is data (schema `name`), never introspected (`co_name` = `_run_tests`).
- **Factory in `namespace.py`** (item 12): `make_tool_fn(call_fn, tool_name, schema,
  description)`; `call_fn` = the worker's `_call_tool` (no `self`, testable alone).
  `params` / `required` read once at build time (`.get` fallbacks: no `properties` = no
  params, no `required` = all optional); `__name__` = `__qualname__` = tool name, `__doc__`
  = MCP `description` (else `None`).
- **Arguments must be JSON** (item 19, 2026-11-03): checked in the wrapper, after the
  bad-call checks, before `call_fn`; `TypeError` `tool() argument 'x': <reason>`. Not a
  type check against the schema (still the server's), only "can it cross the wire".
  `describe_unsendable` = `json.dumps(allow_nan=False, default=reject_unsendable)`, its
  `str(e)` reused as is (also the vague float one: rare). The `default=` callback sees
  the offending object at any depth → hint "pass the source code as a string" for
  functions, nested ones included. Kept as conversions: tuple → list, non-`str` keys →
  `str` (JSON has neither; Pydantic on the server converts back). Rejected: a hand-written
  recursive checker (cycles, keys: more code for the same result); `__class__.__name__`
  on the top-level value (misses nested functions).
- **`ToolSpec` model** (`models.py`): `name`, `description: str | None`, `input_schema`
  (SDK spelling: our own parent ↔ child format, no alias / `by_alias`). `extra="ignore"`,
  not strict: built straight from an SDK `Tool` dump (`title`, `annotations`, ... dropped).
  Rejected: plain dicts (the `input_schema` / `inputSchema` `KeyError` mypy couldn't see;
  the child trusted unvalidated data).
- **Specs reach the child via `argv[2]`**, like the config: startup data in argv, the
  channel only for the run loop; a respawn re-sends them for free. A `ToolSpecs` wrapper
  model = one JSON document for the list (rejected: a `TypeAdapter`). Known limit: one
  argument ≤ 128 KiB on Linux (`MAX_ARG_STRLEN`); measured MBPP 594 B, SWE-bench 4,777 B
  (9 tools) → ~27× margin; only a huge unknown server would hit it (`OSError` at spawn).
  Types are left to the server (JSON Schema ≠ Python types; it validates anyway).
- **Tool-call ids:** an `int` counter on the worker. Mismatch = protocol out of sync = our
  bug → **uncatchable** exit (`os._exit(PROTOCOL_ERROR_EXIT_CODE = 70)`; a `raise` would
  start inside the LLM's code, which can swallow it) → the parent's reset path resyncs.
  EOF in a wrapper → `os._exit(0)` (parent gone). With one call in flight the id is a
  sanity check; it matters if a stale reply ever arrives.
- **Teammates' `McpClient` is not the sandbox client as is:** fixed `"mbpp"` /
  `"swebench"` + hardcoded HTTP URL (the subject needs any `--mcp-stdio` command /
  `--mcp-server` URL), a new session (= a new server process over stdio) **per call**,
  returns `structured_content`, raises on errors. Good reference for the SDK calls.
- **Client lifetime = option A** (item 10): one long-running async function, in its own
  thread with its own event loop, holds the `async with` (connection + session) and
  serves requests until a sentinel tells it to stop. The connection is opened once per
  `Sandbox`. Rejected: `AsyncExitStack` opened and closed from separately submitted
  coroutines (the SDK's anyio task groups must be exited by the task that entered them);
  `asyncio.run` per call (the session dies with its loop).
- **Ownership** (2026-10-31): `McpClient` adapted **with the team** (one long-lived
  session, any `--mcp-stdio` / `--mcp-server`), plus a new **`McpLayer`** between it and
  the sandbox: owns the client (option A thread + loop), exposes `list[ToolSpec]` and
  `call(name, args) -> str`. Rejected: writing a separate sandbox-only client (two
  clients to maintain).
- **Split by what each knows:** `McpClient` = MCP only (transport, session, async
  `list_tools` / `call_tool` → SDK objects), knows nothing about the sandbox, stays
  usable in the team's tests. `McpLayer` = the bridge: background thread + loop, `Tool`
  → `ToolSpec`, `CallToolResult` → `str` (raise on `is_error`), blocking `call` for
  `Sandbox`'s thread.
- **Bridge = anyio blocking portal** (2026-11-02, option B of the `mcp_layer.py` guide):
  `start_blocking_portal()` = loop in a thread; the client's lifetime goes through
  `portal.wrap_async_context_manager(client)` (enter and exit in **one** task), one-shot
  calls (`discover_tools`, `call_tool`) through `portal.call(fn, *args)` (a new task
  each, fine: they open nothing). Why: anyio already ships with the SDK, and it solves the
  same-task rule, startup errors and shutdown for us. Rejected: hand-made thread + loop +
  long-running coroutine (option A: loop handoff, ready signal, error passing, stop
  event, all by hand). Tested: stdio, list tools, close, no leftover server process.
  Layer calls `get_session().call_tool()` itself (full `CallToolResult`, `is_error`
  handled in the layer); `McpClient` unchanged.
- **The MCP layer is separate from `Sandbox`** (2026-10-31): it connects, runs
  `list_tools()` once and hands `Sandbox` the tool specs and one call
  function. Why: keeps "`_run_tool` never knows about MCP", fake tools in tests, the
  connection outlives child respawns.
- **`Sandbox` builds the manual** (2026-11-02) and hands it to the orchestrator. Why:
  it alone knows the tools **and** its own rules (`final_answer`, allowed imports,
  directories, limits); subject §V.2 puts the manual in the sandbox. The orchestrator
  never reads the tool list. Rejected: the orchestrator building it from the layer's list.
  **Built once at startup**: it depends only on config + specs, which a respawn reuses
  unchanged. Rejected: rebuilding on every request.
- **Manual contents** (2026-11-03/04, item 13): read-only `Sandbox.manual` (a `str`
  is immutable: no copy needed). **Sandbox part only**: the orchestrator owns the
  intro and response format (rejected: `generate_manual(intro)`). Tools as **Python
  signatures** (`schema_to_type`: JSON Schema → Python type, recursive; anything
  unknown → `Any`, never a crash), Python names only, always `-> str` (the layer
  returns text; rejected: the server's `outputSchema`, `list_files` would claim
  `list[str]`). Defaults with `repr`; optional with no default → `= ...` (rejected:
  `Optional[X]`, which means "may be None", not "may be omitted"). Rules: only those
  that change the code (imports, dirs, time / memory, no network, no `open()` when
  absent, JSON args, `str` results, `ToolError`, persistence, print to see).
  Rejected: listing the builtins (long; `NameError` is self-explanatory).
  **Terse on purpose** (2026-11-04): resent on every call, and the token budget is
  cumulative → telegraphic rules, imports shown merged (`x` + `x.*` → `x.*` = "x and
  its submodules"; a lone `x.*` marked "submodules only", since the config needs
  both entries for the module itself). MBPP manual 1,761 → 1,103 chars, SWE-bench
  4,391 → 3,678. Rejected: stripping docstring sections by heuristics (fragile on
  unknown servers; the teammates' docstrings get fixed at the source instead).
- **Manual also in the namespace as `sandbox_manual`** (2026-11-04; the exam's manual
  test looks it up with `dir()`, i.e. the **globals**, not the builtins). The child
  **builds it itself** with the same `build_manual(config, tools)`: it already has
  both from argv (renamed specs), so no new transport. Rejected: argv (same data sent
  twice; size was not the issue: the specs are bigger), an init message (protocol for
  a computable string). The parent keeps `Sandbox.manual` for the orchestrator (built
  before the spawn). Overwritable by the LLM's code: harmless, the real one is in the
  system prompt.
- **Callers never mutate `config` / `tools` after `Sandbox(...)`** (2026-11-02): a
  contract (stated in the `__init__` docstring), not enforced. `Sandbox` keeps the
  caller's objects (aliases); the manual, `_tool_names` and every respawn's argv rely on
  them staying unchanged. Why: the only callers (REPL, orchestrator) build them once and
  never touch them again. Rejected: `frozen=True` + tuple fields (shallow anyway), deep
  copies, JSON snapshots in `__init__` (guarding against a caller that doesn't exist).
  Caller opens it before and closes it after `Sandbox` (nested `with`). Rejected:
  `Sandbox.__init__` calling `list_tools()` itself (every test needs a server).
  **Superseded** (2026-11-03): `Sandbox` owns the layer (next entry).
- **`Sandbox` owns the MCP layer** (2026-11-03): `Sandbox(config, mcp_server=None,
  required_tools=frozenset())`; one `with` for the orchestrator, which no longer imports
  `McpLayer`. `mcp_server`: list = stdio argv, str = URL (McpClient's convention), None
  = no tools (`_no_tool_backend`). `__init__` opens the layer first, closes it on any
  `BaseException` before re-raising (`__exit__` never runs for a failed `__init__`);
  `close()` = child, then layer (`finally`). Tested: no server left after `close()` or a
  failed `__init__`. The earlier objection (tests need a server) is accepted: tool tests
  use a scratch server. Dropped: `call_fn` / `tools` parameters and the "tools without
  `call_fn`" `ValueError`. Coupling: `sandbox.py` imports `McpLayer` (SDK in the parent
  only; the child's imports never reach `sandbox.py` → `namespace.py` must never import
  `mcp_layer.py`).
- **Mandatory tools = a list passed in, not a mode** (2026-11-03): `required_tools`
  (server names, checked before renaming, all missing ones in one `ConfigError`);
  constants `MBPP_REQUIRED_TOOLS`, `SWEBENCH_REQUIRED_TOOLS` in `constants.py`, passed by
  the agents; the CLI passes none (unknown server must work). Rejected: `benchmark=`
  mode (`Sandbox` would know the benchmarks, and a mode grows). Limit: names only, so
  `run_tests` can't tell an MBPP server from a SWE-bench one.
  **Moved into `SandboxConfig.required_tools`** (2026-11-04): one config file per
  benchmark (`configs/mbpp.json`, `configs/swebench.json`) describes the whole setup;
  the `Sandbox` parameter and the two constants are gone; the CLI checks too when
  given one of these files. **Default `[]`**, not a mandatory field: the template,
  test configs and whatever config `exam_sandbox.sh` passes keep loading. Rejected:
  a mandatory field (configs without it fail validation).
- **Benchmark configs** (2026-11-04): same builtins, imports, limits; **same
  `allowed_directories` in both** (the filesystem restriction applies whatever the
  benchmark). A shorter MBPP manual comes from the config, not a `compact` flag.
- **Manual rules printed only when they apply** (2026-11-04): `x.*` note only if a
  `.*` entry exists; "no imports" when the list is empty. Files: no `open()` → "your
  code cannot open files" and **no directories line** (the directories only matter to
  the LLM's own code; tools run on the server); `open()` allowed → the directories (or
  "no file access" if empty). Known gap: an allowed import that reaches files
  (`pathlib`, `os`) isn't considered.
- **Tool names checked in the parent, at startup** (`validate_tool_names`), before the
  child is spawned: not an identifier, hard keyword (`keyword.kwlist`; soft ones allowed),
  reserved (`final_answer`, `__import__`, authorized builtins, any `__` prefix), duplicate
  → fail with a clear error. Rejected: checking in the child (startup death looks like a
  crash → respawn loop, message lost); skipping bad tools with a warning (silent).
  **Superseded by renaming** (item 20, 2026-11-03); kept as a safety net after it (a
  failure = our bug).
- **Tool names renamed, not rejected** (item 20, 2026-11-03): an unknown server must
  work, one odd name must not block its other tools. `sanitize_tool_name` (ASCII only:
  not `A-Za-z0-9_` → `_`; not an identifier or starts with `_` → prefix `tool_`; hard
  keyword → trailing `_`), then `assign_python_names` over the whole list: taken
  (authorized builtins, reserved names, earlier tools) → `_2`, `_3`, ... Done **in
  `Sandbox`**, not the layer: validity and builtin clashes are Python / sandbox facts
  (the layer would have needed the config); the layer stays pure MCP, the child and
  wrappers only see Python names. `_server_names` holds **every** tool (`python →
  server`): one `.get` in `_run_tool` both checks (`UNAVAILABLE`) and translates.
  Rejected: Unicode-aware names (NFKC: `ﬁle` is parsed as `file`; real servers and LLM
  APIs use ASCII anyway); `_`-prefixed names (item 16, `__` safety net); failing on
  clashes; doing it in the layer. Known cost, accepted: server error texts use the
  server name; the manual shows only Python names (tokens on every prompt for a rare,
  mild mismatch).
- **Reserved names = one constant** (`RESERVED_BUILTIN_NAMES`, `constants.py`), read by
  `validate_tool_names`; `build_namespace` collects its own builtins in a dict, checks the
  keys **equal** the constant (both directions) before installing. Rejected: a config
  field (a `config.json` could un-reserve `__import__`; it's a fact of the code, not a
  setting); one constant per name (forgetting the set stays silent).
- **Which exception: who can fix it?** The user (bad config or server) → `ConfigError`,
  clean CLI message (bad tool names: the server is outside our code). A developer
  (`Sandbox` wired wrong) → a standard `ValueError` with its traceback. Rejected:
  `ValueError` for tool names (`__main__` catching it would hide real bugs);
  `BaseException` subclasses (only for control flow inside the LLM's code).
