# Work log — sandbox (bturro)

Full design reasoning lives in `NOTES.md`. This file is the condensed version:
what was learned, what was decided, where the code stands, what's next.

## Sessions
- **2026-10-16 → 18**: read the subject, designed the sandbox from first principles,
  interactive REPL.
- **2026-10-19**: config validation, timeout/kill design, parent⇄child protocol, MCP
  proxying (design only).
- **2026-10-19 (part 2)**: enforcement layers, how imports work.
- **2026-10-21**: `final_answer` storage, first `safe_import`, `execute()` split.
- **2026-10-22**: `safe_import` finished (submodules vs attributes, modules as
  attributes, wildcard imports).
- **2026-10-25**: `ExecutionResult` cleanup, `execute()` finished (stdout capture,
  "answer wins", null bytes), `final_answer` type check. Then `SandboxWorker` class,
  LLM tracebacks across steps, REPL `"single"` mode, config bounds, experiments
  #7–10 (soft alarm vs swallowing code, partial namespace, `terminate` vs `kill`).
- **2026-10-26**: started `child.py` and drifted off the to-do on purpose. Reading
  stdin properly led to a real transport layer: `Channel` class (NDJSON), `TypeAdapter`s
  and the parent union in `protocol.py`, the worker takes the channel. Child main loop
  works by hand (persistence checked). Designed the `Sandbox` parent API. Lots of
  streams/pipes/typing concepts along the way.
- **2026-10-27 → 28**: `Sandbox` parent (spawn, `execute`, close, context manager),
  child death → reset + respawn (EOF and broken pipe), unencodable strings (2b), step
  numbering owned by the parent.
- **2026-10-29**: soft timeout core (item 5: nested `try`,
  `_halted` flag, `HALTED` message), `SETUP_FINALLY` signal-check surprise, REPL on
  `Sandbox` (item 7), Ctrl-C handling (7b) + pending note. Tool calls (item 6) steps 1–2:
  parent loop + `_run_tool`, child `_call_tool` + `echo`, round trip working. Step 3:
  parent's hard timer paused around tool calls (deadline + `time.monotonic()`).
  `SIGTERM` handler (item 5, written by Claude on request): partial stdout on a hard
  timeout. Async basics; looked at the teammates' `mcp-server` branch (prep for
  item 9). Ctrl-C tests postponed.
- **2026-10-30**: packaging switched to `src` as the installed package (option 1) to
  match the teammates' `src.` imports, before merging `mcp-server` (written by Claude
  on request).

---

## Current state of the code
- **Packaging:** hatchling, `src/__init__.py` back, `packages = ["src"]`, entry point
  `src.sandbox.__main__:main`, child spawned with `-m src.sandbox.child`. `uv run
  sandbox` works (also from another cwd); flake8 + mypy clean.
- **CLI:** `config_path` (optional), `--mcp-stdio`, `--mcp-server`.
- **Models:** all inherit `SandboxModel` (shared `ConfigDict`).
- **`SandboxConfig`:** `extra="forbid"`, `strict=True`, numeric fields bounded by
  MIN/MAX constants (`constants.py`), `authorized_builtins` validated against
  `builtins`. `sandbox_template.json` == defaults.
- **Config loader:** `OSError` / `JSONDecodeError` / `ValidationError` → clean
  message + non-zero exit. Invalid test configs live in `tests/`.
- **`build_namespace(config) -> (namespace, answer_storage)`:** restricted
  `__builtins__`, `check_auth_import`, `safe_import`, `final_answer`.
- **`safe_import`:** done and tested (see Imports below).
- **`ExecutionResult`** (`models.py`, `type: "observation"`): `outcome: Outcome`
  (`SUCCESS` / `COMPILE_ERROR` / `RUNTIME_ERROR` / `HALTED` (unused yet) / `RESET`),
  `stdout`, `full_traceback`, `llm_feedback` (ex-`llm_error`, ex-`llm_traceback`; all
  `str`, `""` = nothing), `final_answer: str | None`.
- **`protocol.py`:** `Code` (`source`, `step: int >= 1` (required), `mode`), `ToolCall`
  (`name`, `args`, `id`),
  `ToolResult` (`outcome: ToolOutcome` = `SUCCESS` / `TOOL_ERROR` / `UNAVAILABLE`,
  `content`, `id`). `ParentIncoming` = `ToolCall | ExecutionResult`, discriminated on
  `type`. Constants: `CODE_ADAPTER`, `TOOL_RESULT_ADAPTER`, `PARENT_INCOMING_ADAPTER`.
- **`channel.py`:** `Channel(in_stream, out_stream)`. `send(msg)` = one JSON line +
  `\n` + flush. `receive(expected: TypeAdapter[T]) -> T | None` = `readline`, `None`
  on EOF, `validate_json` (a `ValidationError` propagates). `close()` closes the out
  stream (`BrokenPipeError` ignored: reader already gone) then the in stream. Hints are
  `IO[str]` (what `Popen` pipes are typed as).
- **`Sandbox`** (`sandbox.py`, parent): `__init__` sets `_step = 1` then
  `_spawn_child()`: `Popen([sys.executable, "-X", "utf8", "-m", "sandbox.child",
  config_json])`, stdin/stdout pipes, `encoding="utf-8"`, `env={}`, `Channel(proc.stdout,
  proc.stdin)` (missing pipe → kill, reap, `SandboxError`). `_close_child()` → `(code,
  forced)`: close channel (EOF → child exits 0), `wait(CHILD_CLOSE_TIMEOUT_SECONDS = 2)`,
  else `kill()` + `wait()`. Context manager (`__exit__` → `_close_child`).
- **`Sandbox.execute(source, mode)`:** takes and increments `_step`; resets
  `_timed_out`; starts a `threading.Timer(max_execution_time_seconds +
  HARD_TIMEOUT_GRACE_SECONDS, _on_hard_timeout)` **before** `send`; `try: send` /
  `except BrokenPipeError: code_sent = False, result = None` / `else: code_sent = True,
  receive` / `finally: timer.cancel(); timer.join()` (also runs on Ctrl-C).
  `ExecutionResult` → returned; if `_timed_out` is set too (race), close + respawn and
  append a note to `llm_feedback` (one blank line after an existing traceback; outcome
  and other fields untouched). Anything else (EOF) → close + respawn → `RESET` result
  whose `llm_feedback` comes from `_reset_message(code, forced, code_sent, timed_out)`:
  cause (timeout, checked first / unresponsive / killed by `SIGxxx` / exit code N),
  "not executed, send it again" vs "may have partly run, side effects may have
  happened", namespace lost. A `ToolCall` currently falls into the reset path (TODO,
  item 6). Tested: `x = 1` / `print(x)`, kill before send, `SystemExit(3)` during
  exec, numbering across a reset, `while True: pass` with a 3 s limit (back after
  4.5 s, `RESET`, next step OK), race (receive wrapped to sleep past the deadline →
  result kept + note, next step in a fresh child).
- **Hard timer paused around tool calls** (item 6 step 3): `deadline = monotonic() +
  interval` when the first `Timer` starts. On a `ToolCall`: `cancel()` + `join()`; if
  `_timed_out` → `result = None` + `break` (reset path, tool not run); else `time_left
  = deadline - monotonic()`, `_run_tool`, then a **new** `Timer(time_left)` bound to the
  same name (the `finally` stops the latest one) + `deadline = monotonic() +
  time_left`. Grace added once, at the start only. Tested (3 s limit): one 5 s tool →
  `SUCCESS` 5.1 s; two 5 s tools → `SUCCESS` 10.0 s; 5 s tool then alarm-swallowing loop
  → `RESET` 9.5 s; plain loop → `HALTED` 3.0 s, namespace kept; next step after reset
  OK. Ctrl-C tests not re-run yet (need a pty).
- **`_on_hard_timeout()`** (runs in the timer thread): sets `_timed_out` **then**
  `terminate()` → `wait(SIGTERM_GRACE_SECONDS = 0.5)` → `kill()` on `TimeoutExpired`.
  The `wait` reaps in the timer thread (fine: `Popen.wait` is locked, a later `wait`
  returns the stored code); no respawn there: only the main thread replaces.
- **`SIGTERM` handler** (`worker.sigterm_handler`, registered in `child.py`): idle
  (`not _running`) → ignored (the parent `kill()`s after the grace). Running → sends
  `ExecutionResult(RESET, stdout=self._buffer)` (`_buffer` = the step's `StringIO`,
  stored by `execute()`), best effort (`except BaseException: pass`), then
  `SIG_DFL` + `os.kill(getpid(), SIGTERM)` (exit code `-15`, like Python's own
  `KeyboardInterrupt` re-kill), `os._exit(1)` as a fallback. Parent: a `RESET` result
  from the child = its last words → reset path with that `stdout`;
  `_reset_message(..., has_output)` adds "Any output printed before that is shown
  above." Tested (3 s): print then alarm-dodging loop → `RESET` 4.5 s, `stdout`
  kept; same after a tool call; `sum(range(10**11))` (C code) → `kill()` at 5.0 s,
  output lost; next step OK.
- **`child.py`:** config JSON from `argv[1]` → `Channel(sys.stdin, sys.stdout)` built
  before the worker → `SIGALRM` handler (`_sigalrm_handler` raises `ExecutionTimeout`,
  a `BaseException`) → loop: `receive(CODE_ADAPTER)` → `worker.execute` → `send`. EOF →
  exit 0. Tested by hand: `x = 1` then `print(x)` works, newlines inside `stdout`
  escaped, Ctrl-D → exit code 0.
- **Files:** `namespace.py` (`build_namespace`, ex-`utils.py`), `worker.py`
  (`SandboxWorker`), `repl.py` (+ `print_exec_result`), `channel.py`, `child.py`,
  `protocol.py`. Grouped by the process they run in:

  | Side | Files |
  |---|---|
  | **Shared** (both processes import it) | `models`, `protocol`, `channel`, `errors`, `constants` |
  | **Child** (runs LLM code: the security boundary) | `child`, `worker`, `namespace` |
  | **Parent** (CLI, REPL, `Sandbox`) | `__main__`, `args`, `loader`, `repl`, `sandbox` |

  Flat package for now; split into subpackages along these lines only if it grows.
  `test.py` is an experiment script → to move out of the package.
- **`SandboxWorker(config, io_channel)`:** builds namespace + storage itself, stores the
  channel (unused until the tool wrappers exist); `_sources`; no counter anymore (the
  step comes from the parent); `_format_user_traceback(e)` fills `llm_feedback` on runtime
  errors (sandbox frames only, with code lines, across steps).
- **`SandboxWorker.execute(source, step, mode="exec")`:** resets the storage, compiles
  as `<sandbox-{step}>` (`SyntaxError`/`ValueError` → early return), captures stdout,
  catches `FinalAnswer` and `Exception`, applies "answer wins", builds one result at the
  end with `stdout`, `full_traceback`, `llm_feedback`, `final_answer` (if not `None`)
  passed through `_utf8_safe`. Tested on print / runtime error / answer / swallowed
  answer + crash / bad answer type / storage reset / syntax / null byte / lone
  surrogates; `KeyboardInterrupt` propagates.
- **Soft timer (item 5, in progress):** nested `try` in `execute()`: inner `try` arms
  `setitimer(ITIMER_REAL, max_execution_time_seconds)` + exec, inner `finally` disarms
  (`setitimer(..., 0)`); outer `try` holds `except FinalAnswer` / `except
  ExecutionTimeout: pass` (stops it) / `except Exception`. A late alarm in the inner
  `finally` is still caught by the outer `try`. **The outcome comes from a flag, not
  from the exception:** `sigalrm_handler` is a worker method (registered as a bound
  method in `child.py`) that sets `_halted` **then** raises; `_halted` reset at the
  start of `execute()` with the answer storage; after the `try`, `_halted` →
  `HALTED` + a note appended to `llm_feedback` and `full_traceback` (blank line after
  an existing traceback): "stopped after X s, output above, variables kept but may be
  incomplete". Runs **before** "answer wins". Masked timeouts (`finally` that raises,
  `except BaseException` → `NameError`) now come back `HALTED` with the error + note.
  Tested through `Sandbox` (3 s limit): `while True: pass` → `HALTED` in 3.0 s, child
  alive; partial stdout kept; namespace kept (`x` set before the loop); idle > limit
  after a fast step / a runtime error → child fine (timer disarmed); `except
  Exception` inside the loop doesn't catch it; bare `except:` → hard kill (`RESET`,
  4.5 s). See the two surprises in *Timeout and signals*.
- **`_utf8_safe(text) -> str`** (module-level in `worker.py`): `encode("utf-8",
  errors="backslashreplace").decode("utf-8")`.
- **`final_answer`:** rejects non-`str` with `TypeError` before storing.
- **REPL:** works (multiline, history, `exit`/EOF); prints the raw `ExecutionResult`
  (temporary). Runs on **`Sandbox`** (item 7): `with Sandbox(config) as sandbox:` around
  the loop, `sandbox.execute(source, "single")`; `codeop` completeness check stays in
  the parent; stopgap channel and local step counter gone. Tested: persistence,
  multiline `def`, `HALTED` after 3 s then namespace kept, EOF → no child left.
  Ctrl-C: see `Sandbox` Ctrl-C below.
- **Ctrl-C (7b):** child in its own session (`start_new_session=True`): the terminal's
  SIGINT only reaches the parent. Child: `worker.sigint_handler` (registered in
  `child.py`) raises `ExecutionInterrupted` only while `_running` (set in the inner
  `try`, cleared in the inner `finally`), otherwise returns (idle race);
  `except ExecutionInterrupted: pass`. Parent: `except KeyboardInterrupt` around
  `receive` → `send_signal(SIGINT)` → drain one `receive` (discarded) → if `_timed_out`
  or `None`: close + respawn + `_pending_note` → bare `raise`. Hard timer still armed
  during the drain (the `finally` runs after it). A second Ctrl-C during the drain →
  `kill()` + same respawn path.
- **`_pending_note`** (`Sandbox`): a reset that happened while raising is told on the
  next result. `_deliver_pending_note(result)` on both returns of `execute()`: prepends
  the note (blank line), clears it; dropped if that result is a `RESET` (no stacking).
  Tested in a pty (3 s): idle Ctrl-C harmless; Ctrl-C in a loop → back at once, `x`
  kept, no stale result; resisting loop → back after 3.5 s (hard timer), next step
  `NameError` + note, the one after without; next step resetting too → `RESET` message
  only.

---

## Concepts learned

### Execution core
- `exec(code, namespace)` with **one dict passed as globals** (so comprehensions and
  closures resolve); reusing the same dict makes variables persist.
- `compile` modes: `"single"` echoes expressions (human REPL), `"exec"` doesn't
  (agent blocks: `().__class__` as a bare expression shows nothing, wrap it in
  `print`). `codeop.compile_command` only answers "is the input complete?";
  `compile(source, "<sandbox>", "exec")` produces the code that runs and gives a known
  filename for frame filtering.
- `"single"` side effect: `sys.displayhook` writes `_` to the **real** `builtins`
  (host state).
- Pseudo-filenames like `"<sandbox>"` have no source on disk: tracebacks show line
  numbers but not code.
- Traceback to string: `"".join(traceback.format_exception(e))` (3.10 single-arg
  form). `format_exception_only` = the error line without the frame chain.
  Compile-time `SyntaxError` has no frames; runtime errors carry the full stack.
- Tracebacks can't be pickled or cross a process boundary → format to strings in the
  child.
- Closures: `nonlocal` is only needed to **rebind** an outer name; mutating an outer
  object (`storage["answer"] = x`) doesn't need it.
- **Swallowing vs handling:** an inner layer catching an exception it doesn't own is
  swallowing (forbidden for `KeyboardInterrupt`); the REPL's top-level handler owns
  that decision. `except Exception` lets `KeyboardInterrupt`/`SystemExit` through.
  Subject (p. 14): they must not be *silently caught* and must *reach the loop*. →
  catch / clean up / re-raise in `Sandbox.execute()` is handling; returning a normal
  result instead would be swallowing. The child getting SIGINT is a process-group
  accident, not the program's control flow.
- **Mutable default:** a default value is evaluated once, at `def` time → `x: dict =
  {}` is shared by every call. Default to `None`, build (or copy) inside.
- Exception text: `str(e)` = the args only (`KeyError` → `'x'`, `ValueError()` → `""`)
  → `f"{type(e).__name__}: {e}"`, same as `format_exception_only`.
- **Catch only where you can act.** A layer that can't do anything useful about an
  exception (e.g. `Channel` on a `ValidationError`) lets it propagate to the caller
  that has the context.
- A **caught** exception prints nothing. stderr only gets written by an *uncaught*
  exception (`sys.excepthook`), explicit `file=sys.stderr`, `warnings`, or
  unconfigured `logging`.

### Why in-process restriction isn't a wall
- With `__builtins__ = {'print': print}`, `().__class__.__bases__[0].__subclasses__()`
  still reaches the whole class graph, and `<function>.__globals__` hands back the real
  builtins and `os.environ` (API keys). Proved in our own code, and again on
  2026-10-26 through the child (`SystemExit` isn't a builtin, but it's reachable via
  `BaseException.__subclasses__()`).
- Any timeout implemented by raising inside the code can be caught
  (`except BaseException`, `finally: while True`) → the hard limit must come from
  outside.
- **Enforcement layers**, weakest to strongest:

  | Layer | Controls | Bypassable by LLM code? |
  |---|---|---|
  | Namespace (`__builtins__`, injected funcs) | which names the code sees | yes, via introspection |
  | Import (`__import__`) | what `import` statements bind | yes, via attributes of allowed modules |
  | Process-wide hooks (audit hooks, PEP 578) | interpreter events, any path | much harder; to study |
  | OS / process (`env=`, rlimits, cwd, ...) | what the process can do at all | no (kernel) |

- **Policy vs mechanism:** `SandboxConfig` is the policy; the layers are the mechanism.
  One policy entry can be enforced by several layers.
- **Allowlist > blocklist:** a false positive (safe code blocked) is cheap, a false
  negative (escape) is catastrophic.

### Config (Pydantic)
- Lax by default: unknown keys ignored, types coerced. `extra="forbid"` +
  `strict=True` fix both.
- **Fail closed:** an invalid config must not fall back to defaults (whole or per
  field): defaults may be more permissive than what was meant.
- Three distinct load errors: `OSError` (file), `JSONDecodeError` (syntax),
  `ValidationError` (content; `.errors()` lists all of them).
- `model_validate_json` parses the **text** it's given; it never opens a path
  (`'sandbox_template.json'` → `json_invalid`).
- `/testbed` and `/tmp/agent` are absolute paths. `/testbed` comes from the SWE-bench
  container; macOS root is read-only, so local tests use a config with local dirs.

### Imports
- **`__import__` arguments:**

  | Statement | `name` | `fromlist` | `level` |
  |---|---|---|---|
  | `import os` | `"os"` | `None` | 0 |
  | `import os.path` | `"os.path"` | `None` | 0 |
  | `from os import path` | `"os"` | `('path',)` | 0 |
  | `from . import x` | `""` | `('x',)` | 1 |

- **Return value:** with no `fromlist`, `__import__("os.path")` returns the top-level
  `os` (that's how `import os.path` binds `os`) → allowing a submodule gives access to
  its parent. With a `fromlist`, it returns the named module itself.
  `importlib.import_module(name)` always returns the named module.
- **`__import__` binds nothing.** The caller's bytecode binds names after it returns,
  so raising inside `safe_import` leaves the namespace untouched.
- **Each module has its own globals/`__builtins__`:** a module's internal imports use
  the real `__import__`, so `safe_import` only sees imports written by the LLM.
- `import x` checks `sys.modules` first: a `sys.meta_path` finder only sees imports
  that **load** a module. A checking `__import__` sees every import statement, cached
  or not.
- **`sys.meta_path` finders:** asked in order, first spec wins → insert at index 0.
  Insert an **instance**, not the class (otherwise `self` shifts the arguments).
- **`find_spec(name)`** asks "where would `import name` come from?" without running
  the module. Returns a `ModuleSpec` or `None`.
  - `.origin` = *where* it loads from (path, `"built-in"`, `"frozen"`), not *what* it is.
  - `.submodule_search_locations` is not `None` only for **packages**; it becomes the
    module's `__path__`.
  - For `"a.b"` it imports `a` and searches `a.__path__`. If `a` isn't a package
    (`math.sqrt`) → raises `ModuleNotFoundError`; if `a` is a package and `b` doesn't
    exist → `None`.
- **Importing a submodule sets it as an attribute on its parent** (`email.charset`).
  A check done *after* the real import is too late: a rejected submodule stays
  reachable through the parent.
- **`from pkg import *`** is expanded *inside* the real `__import__` from `__all__`
  (or every public name), with its own internal import function → never seen by
  `safe_import`. `from email import *` bound `email.charset` unchecked.
- **Modules as attributes:** `typing.sys`, `random._os`, `collections._sys`. Allowing a
  module means trusting everything it exposes.
- Relative imports need a package; `python file.py` runs as `__main__` with none.
- `import not` is a `SyntaxError` (keyword): rejected at compile time, before any
  import runs.

### Process model and IPC
- `subprocess` = any program, byte streams, explicit `env=`. `multiprocessing` = a
  Python function with `Pipe`/`Queue`; `fork` copies the parent's memory (keys!),
  `spawn` starts fresh; defaults differ macOS/Linux on 3.10.
- **pickle stores functions by reference** (module + name): a function defined by
  `exec` can't be pickled → state can't be shipped between processes.
- **`Popen` lessons (experiment #10, `src/sandbox/test.py`):**
  - `poll()` = `None` while running; negative = killed by that signal (`-15`
    `SIGTERM`/`terminate()`, `-9` `SIGKILL`/`kill()`).
  - A child with `SIGTERM` → `SIG_IGN` + shape-B loop survives `terminate()`; only
    `kill()` stops it.
  - `wait(timeout=...)` raising `TimeoutExpired` only means the parent stopped
    waiting: the child keeps running. A parent that exits doesn't kill its child →
    orphans at 100% CPU. Always stop + reap in a `finally`.
  - Dead but un-`wait()`ed child = **zombie** → reap before respawning.
  - `Popen("python -c ...")` as one string = one program name → `FileNotFoundError`;
    pass a list. Use `sys.executable`, not `"python"` (PATH lookup). No `shell=True`.
  - If `Popen` raises, `proc` is never bound (names bound after the call returns).
- **`communicate(input=...)`** writes, **closes stdin** (= EOF for the child), waits
  for exit, collects output. One-shot: a second call with input raises `ValueError`.
  Calling it again *without* input after `TimeoutExpired` collects what's left. →
  Fine for one process per execution, useless for a persistent child.
- **Dead child vs silent child:** when a process dies, the OS closes all its fds. Its
  stdout's write end closes → the parent's `readline()` returns `""` (EOF) at once. Its
  stdin's read end closes → the parent's next write fails. Only a child that is
  **alive but silent** (`while True`) makes `readline()` block forever (→ hard timeout).
- **Broken pipe:** `write` only fills a buffer; `flush` asks the OS to write into the
  pipe. No reader left → `EPIPE` → `BrokenPipeError` at `flush`, not at `write`.
- `wait()` on an already reaped child just returns the stored exit code.
- **Python's default SIGINT handler** (`signal.default_int_handler`) raises
  `KeyboardInterrupt` at the next check point. Uncaught → traceback, and since 3.8 the
  process re-kills itself with SIGINT → exit code `-2`. `signal.signal(SIGINT, ...)`
  replaces it for the whole process.
- `start_new_session=True` → the child has its own process group: the terminal's
  Ctrl-C never reaches it; the parent decides (`send_signal(SIGINT)`; `terminate()` /
  `kill()` are `send_signal(SIGTERM / SIGKILL)`). A child of a SIGKILLed parent isn't
  killed with it, but exits on EOF once the pipe closes.
- **Two processes, one terminal:** an inherited stderr mixes the child's traceback
  with the REPL's prompt → a prompt buried mid-traceback looks like a hang.
- Bare `raise` re-raises the exception being handled; `raise KeyboardInterrupt`
  makes a new one, chained "during handling of…". After a nested `except` ends, a bare
  `raise` in the outer handler re-raises the **outer** exception.
- **Drain:** one request ⇒ exactly one reply; a reply left unread is read by the next
  step (off by one forever) → read it and drop it before leaving.
- **Testing a REPL in a pty:** the harness must keep reading the master, like a real
  terminal; when it stops, the REPL's typed-ahead input isn't processed in time and
  signals land at the wrong moment (false "desync").
- **Ctrl-C** sends `SIGINT` to the whole **foreground process group**. `Popen`
  children join the parent's group by default (unless `start_new_session=True`) →
  parent *and* child get it.

### Packaging
- Hatch `packages = ["src/x"]` installs the folder as top-level `x` (`src/` dropped);
  `packages = ["src"]` installs `src` itself. The **installed name** is what entry
  points, imports and `-m` targets must use, not the folder layout.
- Imports like `from src.x import ...` without installing work only because the cwd is
  on `sys.path`. The child runs with `env={}`, so it relies on the editable install.
- Editable install = a `.pth` file in `site-packages` adding a dir to `sys.path`; with
  `packages = ["src"]` that dir is the repo root (root files become importable too).
  Changing `pyproject.toml` needs `uv sync` to rebuild it.

### Async (`asyncio`), the minimum for the MCP SDK
- Why: programs that mostly **wait** (network, pipes) can wait on several things in
  one thread. The MCP SDK is async; the sandbox is sync (→ bridge in item 10).
- `async def f()`: calling `f()` does **not** run it, it returns a coroutine (paused
  work). `await f()` runs it and gives the result; only allowed inside `async def`.
- `asyncio.run(main())`: the one entry point from normal code into the async world.
- `async with`: a `with` whose setup/cleanup can wait (connection, session).
- Missing `await` → a `<coroutine object>` instead of a result + "coroutine was never
  awaited" warning.

### Git
- `git branch` = local only; `git branch -a` = local + `remotes/origin/...`. `git
  fetch` first, or the remote list is stale (the `mcp-server` branch had changed a lot).
- Read without switching: `git show origin/<branch>:<path>`; list files: `git ls-tree
  -r --name-only origin/<branch>`.

### Streams and pipes
- **fd table:** 0 = stdin, 1 = stdout, 2 = stderr. With `stdin=PIPE, stdout=PIPE`,
  the child's fd 0/1 are pipe ends; run by hand, they're the terminal. Same code,
  different destination.
- `sys.stdin` / `sys.stdout` are **already-open** file objects (`io.TextIOWrapper`
  around fd 0/1). `open()` takes a path or an int fd, not a file object
  (`open(sys.stdin)` → `TypeError`). A `with` block **closes** what it opened: closing
  fd 0 can't be undone → use their methods directly, no `open`, no `with`.
- `read()` = until EOF (blocks forever on a pipe that stays open); `readline()` = one
  line, `""` only at EOF → the right call for newline framing.
- **Flushing is the writer's job:** each side flushes after each message it writes;
  a reader has nothing to flush.
- `print()` ≈ `sys.stdout.write(... + "\n")`.
- **Names vs objects:** `redirect_stdout` only rebinds the *name* `sys.stdout` (fd 1
  untouched). `print` looks the name up at call time. A reference saved **before**
  any exec keeps pointing at the pipe (`a = [1]; b = a; a = [2]` → `b` is `[1]`).
  Anything writing to fd 1 directly (`sys.__stdout__`, `os.write(1, ...)`,
  subprocesses) bypasses the redirect.
- **Framing:** `model_dump_json()` / `json.dumps` with no `indent` is always one line;
  newlines *inside* strings are escaped (`"stdout":"1\n"`) → NDJSON is safe. `indent=`
  breaks it.
- **Encoding is where strings fail.** A `str` can hold a lone surrogate (`"\ud800"`,
  `chr(0xD800)`) without problems; only **encoding to UTF-8** raises
  (`model_dump_json()` → `PydanticSerializationError`). Source code contains the
  6-character *escape* (ASCII, safe); exec creates the real surrogate. So the child's
  risk is on the way **out** (runtime strings). Pydantic's `validate_json` rejects a
  lone `\ud800` JSON escape, and the parent can't write one anyway; Python's `json`
  module *accepts* it → an LLM API response could carry a real surrogate into the
  parent (2c).
- **Error handlers:** `"replace"` → `?` (ambiguous, loses information);
  `"backslashreplace"` → `\ud800` (exact, Python's own escape syntax);
  `"surrogatepass"` → invalid UTF-8 bytes (moves the problem). `backslashreplace` is
  one-way: the result is 6 plain characters; JSON escapes the backslash and decoding
  gives back the same text, never the surrogate (only Python *source* interprets
  escapes).
- **Tagged unions:** one Pydantic model per message kind with a `type: Literal[...]`,
  plus a discriminated union. No fat model full of optionals.

### Typing and Pydantic adapters
- Stream hint = **`typing.TextIO`** (`io` has no `TextIO`). Runtime class
  `io.TextIOWrapper`; `io.StringIO` also satisfies it (handy for tests).
- **Generics:** `TypeAdapter[Code]` = "an adapter that validates into `Code`", like
  `list[int]`. A `TypeVar` links a parameter to the return type
  (`receive(expected: TypeAdapter[T]) -> T | None`). Static only: ignored at runtime.
  Unbound `TypeVar` there, because a union isn't a `SandboxModel` subclass.
- **`TypeAdapter`** gives validation methods to *any* type, unions included (a union
  has no `.model_validate_json`). `validate_json` = parse + validate in one step;
  surrounding whitespace (the trailing `\n`) is ignored.
- **Discriminated union:** `Annotated[Union[A, B], Field(discriminator="type")]` →
  Pydantic reads `type` first and validates against that model only; unknown `type` →
  one clear `ValidationError`.
- **Naming:** a type alias is a type → `CapWords` (`ParentIncoming`); module-level
  adapter instances are constants → `UPPER_SNAKE` (`CODE_ADAPTER`).
- Building a `TypeAdapter` builds a validator → create each one **once** at module
  level (immutable + costly + identical every time).

### Timeout and signals
- A signal handler can raise at the current bytecode: it unwinds out of `exec`, the
  child survives, and the namespace keeps step N's partial changes (no rollback,
  half-done mutations stay).
- Limits: catchable by the code; long C-level ops (`10 ** 10 ** 8`) never yield;
  handlers only run in the main thread.
- No signal turned into a Python exception can stop code that catches everything
  (`while True: try: ... except BaseException: pass`) → the hard kill is required.
- `setitimer` without `interval` fires **once**. A repeating interval must be disarmed
  (`setitimer(..., 0)`) after catching. Without `signal.signal(SIGALRM, handler)`, the
  default action **terminates the process**.
- Don't use `KeyboardInterrupt` for the timeout (must propagate, must be
  distinguishable from Ctrl+C) → custom exception.
- `SIGKILL` can't be caught: a hard-killed child loses its namespace and in-memory
  output.
- `signal.setitimer` returns the remaining time (pause/resume). Re-arming with `0`
  **disables** the timer.
- **Disarm placement:** in the `try` → skipped on error/answer/timeout paths (alarm
  still armed afterwards: fires while idle in `receive` → child dies); in a lone
  `finally` → a late alarm raised there escapes uncaught. Nested `try` (inner
  `try/finally` disarms, outer `try` catches) gets both.
- **Pending signals aren't checked before `SETUP_FINALLY` (CPython 3.10).** The handler
  only runs when the eval loop checks for pending signals, and it skips that check
  when the next opcode is `SETUP_FINALLY` (so an async exception can't land between
  entering a `try` and its body). `while True:` whose body *starts* with `try` jumps
  straight back to `SETUP_FINALLY` (seen with `dis`) → the soft alarm never fires →
  hard kill. One statement before the `try` → `HALTED` normally. Proof that the hard
  timer is required even for innocent code.
- **A timeout can be masked:** any exception raised *while* the `ExecutionTimeout`
  unwinds (a `finally` that raises, `except BaseException` where the name doesn't
  exist → `NameError`) replaces it → `except Exception` → `RUNTIME_ERROR` with an
  unrelated traceback after 3 s. The timeout is still on `__context__`, but the LLM
  controls that chain (`e.__context__ = None`, or swallow the timeout and crash
  later) → **ask the alarm, not the exception**: the handler (our code) sets a flag.
- A signal handler is a normal call inserted between two bytecodes; when it returns,
  the code resumes. The **raise** stops the code, the **flag** says what happened:
  both are needed. `signal.signal` takes any `(signum, frame)` callable, so a bound
  method works (`self` already filled in).
- The `SETUP_FINALLY` skip only bites when the `try` body has no other check point:
  calls and backward jumps check for signals (`try: len('a')` → `HALTED`). Accepted:
  rare, and the hard timer covers it.
- The `SETUP_FINALLY` skip blocks **every** Python-level handler, not only `SIGALRM`:
  `while True: try: pass / except: pass` never runs the `SIGTERM` handler either →
  output lost, `kill()` after the grace. With `len("a")` in the `try` it works.
- **`time.monotonic()` is a clock you read, not a stopwatch you start:** one reading
  means nothing, the difference of two readings is elapsed time. Unlike wall time, it
  never jumps back (NTP, DST).
- **Pausing a `threading.Timer`:** it has no pause and doesn't expose its time left →
  stop it (`cancel` + `join`) and start a new one. Store the **deadline** (one number;
  pause = `deadline - now`, resume = `now + left`) rather than start + total (two
  numbers to update on every resume). Every resume must update the deadline, or the
  second pause counts the first tool's time.
- `cancel()` alone isn't enough: if the timer already fired, its callback may be
  running; `join()` waits for it → after both, the flag is final.
- **Reset per-step state at the start**, not before the return: an exception that
  leaves `execute()` (Ctrl-C) skips the end and leaks the value into the next step.

---

## Decisions

### Architecture
- **Subprocess**, not multiprocessing: one long-lived child (`Popen`, scrubbed `env=`,
  no API keys) owns the persistent namespace. The parent holds the keys and the loop
  and never execs LLM code. Rejected: fresh child per step + pickled state.
- **Persistent child** confirmed on 2026-10-26 (the LLM defines a function in step 1
  and calls it in step 3) → long-lived pipes with framing, no `communicate()`.
- **Lifetimes:** one child **per task**, alive across all its iterations (new task →
  new child: no leaks between tasks, reproducible runs). Inside it, one worker object
  holds the namespace, `answer_storage`, step counter and sources: all persist across
  steps (only the storage *value* is reset per `execute()`). Everything resets only
  with a new worker (new task or respawn after a hard kill).
- **Layers:** Orchestrator ⇄ `Sandbox` (parent) ⇄ Child. The orchestrator and the REPL
  only see `execute(code) → ExecutionResult`.
- **The REPL spawns a child too**, like the agent: same limits, `"single"` passed
  through `Code.mode`. Both use the same `Sandbox` component.
- **`Sandbox` API:** `Sandbox(config)` spawns the child in `__init__`;
  `execute(source, mode="exec") -> ExecutionResult` **always** returns a result (even
  after a kill: message + partial output); `close()` + context manager
  (`__enter__` returns `self`, `__exit__` calls `close()`): the child and the MCP
  connection are resources. Owns the MCP client.
- **Core vs callers:** `execute(source, namespace)` holds compile, exec, exception
  handling, frame filtering, logging. The REPL (input, prompts, `codeop`, exit/EOF,
  Ctrl+C, printing) and the future agent worker both call it. The worker does not
  drive the REPL through stdin.
- **`src` is the installed package** (2026-10-30): non-standard (usually `src/` is a
  container), but the teammates import `src.errors`, `src.mcp_server...`; the school
  project needs one shared top-level name. Rejected: `src/agent_smith/` layout (renames
  everyone's imports). Internal sandbox imports stay relative.

### Channel and protocol
- **What vs how:** `protocol.py` = message models + adapters (data, no I/O);
  `channel.py` = transport (streams, framing, flush). The channel knows nothing about
  message kinds; dispatch (`isinstance(msg, ToolCall)`) belongs to the caller. Test:
  "would the parent-side instance need exactly the same code?" → channel.
- Parent → child: `code`, `tool_result`. Child → parent: `tool_call`, `observation`.
  User prints are redirected inside the child so they never mix with protocol
  messages.
- **`receive` accepts only what's expected at that point**, via a `TypeAdapter`
  argument. Child: `CODE_ADAPTER` in the main loop, `TOOL_RESULT_ADAPTER` in the tool
  wrappers → **no child union** (a `ToolResult` in the main loop is a violation).
  Parent during exec: `PARENT_INCOMING_ADAPTER` (it can't know which comes next).
  Rejected: `receive(expected: type[T])` (can't express the union), accepting both
  (`type[T] | TypeAdapter[T]`), two methods.
- **Bad message = bug in our own code** (the parent builds every message) → no catch
  in the child or the channel; `ValidationError` crashes loudly. The parent must
  notice a dead child (`receive` → `None`) and raise a clear error.
- **EOF on the child's stdin = normal shutdown → exit code 0.**
- Config reaches the child as a **JSON string in argv** (`config.model_dump_json()`),
  not a file path: one source of truth, nothing on disk.
- The child builds its `Channel` **once, before any exec**, from `sys.stdin` and the
  real `sys.stdout`; every protocol message goes through it. The worker gets it **via
  its constructor** (explicit, testable with `StringIO`).
- `SystemExit` doesn't need to be a sandbox builtin: the subject's rule is about not
  **swallowing** it (`except Exception` already complies), not about letting the LLM
  raise it.

### Config
- `ConfigDict(extra="forbid", strict=True)`; numeric fields `> 0` with upper bounds as
  named constants.
- **Bounds** (`src/sandbox/constants.py`, inclusive `ge`/`le`; MIN/DEFAULT/MAX):
  time 3 / 30 / 120 s (max ≤ MBPP task budget; tool calls don't count, the alarm is
  paused), memory 64 / 512 / 1024 MB. They catch typos and unit mix-ups (fail
  closed); max ≥ default or the default config is invalid. Memory min is
  **provisional**: RSS-based (bare interpreter 13.6 MB, + pydantic + default
  allowlist 20.7 MB, macOS); re-measure under `RLIMIT_AS` in Docker, where virtual
  size ≫ RSS.
- No file → defaults. File given but invalid → clean message, no traceback, non-zero
  exit.
- `sandbox_template.json` mirrors the defaults; test configs use visibly different
  values.
- `authorized_builtins` lives in `SandboxConfig` (validated against `builtins`).

### Imports (`safe_import`)
In order:
1. `level != 0` → reject.
2. `name` must pass the allowlist.
3. `"*"` in `fromlist` → reject ("import the names you need explicitly"). Expanding
   `__all__` ourselves was judged too risky for security code.
4. For each `fromlist` item, **before** the real import (parent obtained with
   `import_module(name)`, already allowed):
   - parent is a package and `find_spec(name.item)` finds it → submodule → allowlist
     on `name.item`;
   - otherwise, `getattr(parent, item)` is a `ModuleType` → allowlist on its
     `__name__` (blocks `from typing import sys`);
   - otherwise → plain attribute, allowed.
5. Real `__import__`, return its result.

- **Allowlist matching:** exact match, or a *strict* parent with `.*`. `mod.*` does not
  allow `mod`; `a.*` allows `a.b.c`.
- Rule of thumb: **everything an import statement binds into the LLM's namespace goes
  through the allowlist.** Plain attribute access (`typing.sys` after `import typing`)
  is not `safe_import`'s job.
- Reject = `raise ImportError` with a clear message. `safe_import` never prints or
  logs. Missing modules: let the real import raise `ModuleNotFoundError`.

### Execution and errors
- `final_answer` = closure that writes `answer_storage` **then** raises `FinalAnswer`
  (storage is the fallback when LLM code swallows the exception). It is a builtin, not
  an MCP tool.
- Errors: full traceback → `logging` + a result field; frames filtered to `<sandbox>`
  → `llm_traceback`. Errors stored **separately from stdout** (truncating stdout never
  cuts the error; "did it fail?" needs no parsing).
- `KeyboardInterrupt` propagates out of `execute()`; the REPL resets the buffer.
- **`ExecutionResult`:** one type per field; `""` when empty has no meaning of its
  own, `None` when empty is a legitimate value (`final_answer("")`). Outcome is a
  `(str, Enum)` (`StrEnum` is 3.11+). A final answer is a *success that carries an
  answer*, not its own outcome (one fact, one field).
- **`Outcome` = what the caller branches on;** details only the LLM needs go in the
  message. "Child died before the send" and "died during exec" are both `RESET` (the
  orchestrator reacts the same); the difference is one sentence in `llm_feedback`.
- **`llm_feedback`** (renamed from `llm_error`): everything the LLM should read besides
  its own stdout, errors **and** notes. `SUCCESS` may carry a non-empty `llm_feedback`
  (on purpose, e.g. "your code ran, but the environment was restarted after it");
  "SUCCESS ⇒ empty feedback" is no longer an invariant.
- **Hard deadline = `max_execution_time_seconds` + `HARD_TIMEOUT_GRACE_SECONDS`**
  (1.5 s, `constants.py`: implementation tuning, not user policy). Design A:
  `max_execution_time_seconds` = the time the *code* gets; the hard timer is a safety
  net that normally never fires. The grace only has to cover unwind + build + serialize
  + pipe (ms); too small → false hard kills under load, too large → wasted budget.
  Rejected: B (soft at `max - grace`, hard at `max`: code gets less than configured).
- **Hard timeout (item 4):** a `threading.Timer` (one per `execute()`: a thread can
  only be started once) started **before** `send` (also covers a blocked send) whose
  callback sets a flag **then** kills the child; the blocked `readline()` gets EOF.
  After `receive`: cancel + `join()` (callback guaranteed finished), then branch on
  (result?, flag?). Race (result received + flag set) → return the result, respawn
  now, add a note. The flag, not the signal number, says "we killed it" (Linux OOM
  killer also sends `SIGKILL`). A real hard timeout has no stdout: it lives in the
  child's `StringIO` (partial output = item 5). Rule: anything the parent received is
  kept. Rejected: `select` on the buffered pipe (data already in Python's buffer is
  invisible to `select` → false timeouts; would need raw `os.read` + own framing),
  reader thread + queue, `signal.setitimer` in the parent (one per process, main
  thread only, process-wide handler).
- **Accepted race (Ctrl-C):** the drain gets a result but the hard timer fires before
  `cancel()` → child killed, not respawned → next step `RESET` "not executed", then
  fine. Window of microseconds; a proper fix would move the respawn decision after the
  `finally`.
- **Tool-call ids:** an `int` counter on the worker. Mismatch = protocol out of sync
  = our bug → **uncatchable** exit (a `raise` would start inside the LLM's code, which
  can swallow it) → the parent's reset path resyncs. Same for EOF in a wrapper
  (`os._exit(0)`: the parent is gone).
- **Hard timer pause:** deadline-based (rejected: start time + total). Grace added
  only to the first interval; adding it on each resume would give 1.5 s free per tool
  call. Timer already fired when pausing → skip the tool, go straight to the reset
  path.
- **Resume with what's left, no minimum:** a tiny `remaining` → the alarm fires right
  after the tool returns = correct (the code spent its own budget).
- **Timer cleanup in `finally`** (one place for every path): without it, a Ctrl-C
  during `receive` leaves a live timer that kills the child later and keeps a
  non-daemon thread alive at exit.
- **Hard timeout → `RESET`**, not `HALTED`: the environment is lost, that's what the
  caller acts on; "timed out" is in the message. `HALTED` = soft timeout only (child
  alive). `StepMetrics` has no timeout field (checked in the subject): a timeout only
  shows up as text in `sandbox_output`.
- Rare case accepted: a `send` blocked past the deadline → `code_sent = False` **and**
  `timed_out = True`. The timeout only changes `cause`; `code_sent` still picks the
  "executed or not" sentence.
- **Child death:** detected by `receive` → `None` (EOF) or `BrokenPipeError` on `send`
  (`try` around `send` only, `receive` in `else`). Both go through the same reset path
  (close + respawn + `RESET` result). A step not sent still consumes its number.
- **Unencodable strings:** every string produced at runtime (`stdout`, tracebacks,
  `final_answer`) goes through `_utf8_safe` (`backslashreplace`) before leaving the
  worker. Compile-error fields don't need it (they only echo `source`). Chosen over a
  Pydantic validator on `ExecutionResult`.
- **Step numbers are owned by the parent.** State that must survive the child lives in
  something that survives it: `Sandbox._step`, sent in `Code.step`. Rejected: a start
  offset in argv (two counters to keep in sync). Later, the orchestrator may pass the
  step itself (it owns the loop; an iteration without a code block would otherwise
  drift).
- **"Answer wins":** if `answer_storage` is filled after exec (even if the LLM
  swallowed `FinalAnswer` and later crashed), outcome = success, `llm_traceback`
  cleared, `full_traceback` kept for the log.
- `answer_storage` is reset at the start of every `execute()` (the REPL keeps the
  namespace across calls).
- No `return` in `finally` (it cancels a propagating `KeyboardInterrupt`); the result
  is built after the `try/except`, which runs on every path that returns.
- `except FinalAnswer: pass`: catching to *stop*, not to report.
- stdout: fresh `io.StringIO` per call, `redirect_stdout` tight around `exec` (inside
  the `try`, so handlers write to the real stdout).
- `final_answer` rejects non-`str` (`str(func)` is `<function ...>`, and
  `inspect.getsource` can't read `"<sandbox>"`).
- **LLM tracebacks:** per-step pseudo-filenames `<sandbox-N>` (N from 1, matches the
  loop's iteration numbers; angle brackets so `linecache` never reads a real file);
  sources kept in the worker's own `_sources` (filename → lines), not `linecache`.
  Frames kept = filename in `_sources` (host and library frames dropped: noise + host
  path leak; the exception line still carries library messages). Format mirrors
  Python's (`  Step N, line M, in f` + 4-space code line). Invalid `lineno` → frame
  line without the code line.
- `compile()` raises `ValueError` on null bytes on 3.10 (`SyntaxError` from 3.12) →
  caught with `SyntaxError`, both in `execute()` and around `codeop` in the REPL.
- REPL prompts are plain (`>>> ` / `... `): libedit mangles colored prompts.

### Timeout
- **Two timers:** soft in the child, hard in the parent. MCP waiting time counts for
  **neither** (both pause during a tool call).
- **Soft:** the child owns the alarm; the handler raises a custom timeout exception;
  child and namespace survive.
- **Soft-timeout observation:** "timed out after X s" + partial stdout + a generic
  warning that variables assigned before the timeout are kept and may be incomplete.
  Rejected: listing changed names (misses in-place mutations), saying nothing.
- **Hard-kill sequence:** `terminate()` → short grace (`SIGTERM_GRACE_SECONDS`, its
  own constant: it only covers serialize + pipe) → `kill()`. The child's setup
  installs a `SIGTERM` handler that sends the partial stdout and dies from the
  signal itself (uncatchable; `sys.exit` raises `SystemExit`, which shape B
  swallows). The child marks those last words with `RESET` (it never sends `RESET`
  otherwise). Idle child → handler ignores the signal (same rule as SIGINT).
  Helps when the soft alarm failed because the code swallows exceptions; useless for
  long C-level ops (handlers only run between bytecodes) → `kill()` covers it. The
  child's own modules may use `os` (the allowlist only applies to the sandbox
  namespace). Never allow `signal` in a config. Writing from a handler mid-message
  can corrupt the protocol.
- **Hard:** the parent owns a fallback timer (timeout + grace); if the child is still
  stuck, kill and respawn with an **empty namespace**, and say so explicitly in the
  observation (in agnostic terms). No replay, no snapshot.

### MCP
- **Teammates' `mcp-server` branch** (fetched 2026-10-29): `mcp_tools_mbpp.py` at the
  root, started as `python mcp_tools_mbpp.py stdio | streamable-http`; one tool,
  `run_tests(code, test_list) -> str` (a JSON string `{"success", "output"}`). Imports
  their `src.` package → must run from **their** checkout (`git worktree add
  ../mcp-server origin/mcp-server`). `src/mcp_server/example_client.py` = a working
  stdio/HTTP example (read it, write my own).
- **SDK = `mcp` 2.x** (2.3.0, unpinned on their branch), not 1.x: `MCPServer` (not
  `FastMCP`), `Tool.input_schema`, `CallToolResult.is_error` / `.content` /
  `.structured_content`, `streamable_http_client`. Unchanged: `StdioServerParameters`,
  `stdio_client`, `ClientSession`, `initialize()` / `list_tools()` / `call_tool()`.
- **Their `McpClient`** (`src/mcp_server/McpClient.py`) can't be the sandbox's client
  as is: hardcoded `"mbpp"` / `"swebench"` (sandbox must take any `--mcp-stdio` command
  / `--mcp-server` URL), a new connection (= a new server process over stdio) **per
  call**, tool errors → raises `McpError` and returns `structured_content` (vs my
  "always a `str`" contract). → talk to the team about who owns the MCP client.
- The MCP connection lives in the **parent** (survives child deaths; separate security
  domain; the child has no network). In the child, each tool is a **proxy wrapper**
  that sends a `tool_call` and blocks until the `tool_result`, then returns to the LLM
  code as a normal function call.
- Tools are discovered at runtime; wrappers and the sandbox manual are generated from
  the same schema. MCP tools run outside the sandbox.
- **Tool errors** (`TOOL_ERROR` / `UNAVAILABLE`): the wrapper **returns a string**,
  clearly marked as an error (fixed prefix), rather than raising.
- Every `tool_call`/`tool_result` carries a per-call ID. With one call in flight it's
  only a sanity check; it becomes essential if threads are allowed or if a stale
  reply arrives after the parent gave up on a slow MCP call.
- The child **pauses its alarm** during tool calls (pause before `try`, resume in
  `finally`).

---

## Open questions

**Security layers**
- Transitive module access without an import (`typing.sys`, `random._os`): AST rule on
  `_` attributes? filtered module objects? remove modules from the allowlist? Or rely
  on audit hooks + OS layer.
- Builtins: config can list `eval`, `exec`, `open`, ... Denylist the unsafe ones, or
  always replace `open`/`__import__` with checking versions? (postponed until the
  `open` wrapper exists)
- Audit hooks: relevant events (`open`, `import`, `socket.connect`,
  `subprocess.Popen`), can they be removed, what PEP 578 says they're *not* for.
- Who can modify `sys.meta_path` / `sys.modules` from inside the sandbox?
- Filesystem: which paths reach the disk besides `open`; robust path checks
  (`os.path.realpath`, `..`, symlinks). Missing allowed directory: fatal, warning, or
  unreachable? `/tmp/agent` cleanup: per execution, per task, or at exit?
- Network: is the import allowlist enough if a config adds `urllib`?
- Memory: which `RLIMIT_*`, interpreter baseline, telling `MemoryError` from a dead
  child (test on Linux/Docker; macOS doesn't fully enforce).
- Child startup: what `-S` / `-I` change.
- **LLM code can kill its own child:** `SystemExit` is reachable via
  `BaseException.__subclasses__()`; `raise SystemExit(3)` gets past the worker's
  `except Exception` → child exits with code 3 → `RESET`. Handled cleanly, but it's a
  free namespace wipe (and `KeyboardInterrupt` the same way?). To include in item 16.

**Process / timeout / MCP**
- Timeout exception base class: `Exception` gets swallowed by the LLM's own
  `except Exception`; `BaseException` gets past `worker.py`'s `except Exception`. Where
  is it caught?
- `SIGTERM` landing while the child is mid-`send` of a `ToolCall`: the handler's
  send may fail (reentrant write) or follow it on the next line; the parent reads the
  `ToolCall`, sees `_timed_out`, drops the rest → output lost, no corruption seen.
  Not tested (timing too narrow).
- Check what `exam_sandbox.sh`'s timeout test measures (confirms design A vs B).
- A hung MCP server: separate per-tool-call limit? (then the stale-reply case is real)
- How the child gets the tool list to build its wrappers.
- Step number: keep it in `Sandbox`, or have the orchestrator pass it to `execute()`?
- Worker / wrappers: for now `echo` is injected in `__init__` after `build_namespace`
  (a bound worker method). Move into `build_namespace` with the item 12 factory?
- A bound-method wrapper exposes `__self__` (= the worker: `_io_channel`, `_namespace`,
  …); a closure exposes `__closure__`. Same class of escape as `__subclasses__` → add
  both to item 16's attack snippets.
- `SystemExit` / `SIGINT` sent to the child only (not Ctrl-C): the parent sees the
  child vanish. Shutdown, or "execution failed, respawn"?
- What the parent does with the child's stderr (pipe it and read it? inherit?). A
  piped stderr that's never read can fill up and block the child. Currently inherited:
  a child crash prints its traceback in the parent's terminal.
- A `ValidationError` from `receive` in the parent (child sent garbage) is not caught:
  crash (our bug) or reset?

---

## To-do

### Done (details in the sections above)
- Execution core: `safe_import`, `ExecutionResult`, `execute()`, LLM tracebacks, REPL
  `"single"`, config bounds.
- Process experiments: soft alarm, swallowing code, partial namespace,
  `terminate`/`kill` (`test.py`).
- Message models (`Code`, `ToolCall`, `ToolResult`, `ExecutionResult`) and adapters.
- `Channel`; child main loop (receive → execute → send, EOF → 0); worker takes the
  channel.
- `Sandbox` parent: spawn, `execute`, close, context manager (item 2).
- Unencodable strings in the child (item 2b).
- Child death → reset + respawn, EOF and broken pipe, "code sent or not" in the message
  (item 3); step numbering moved to the parent.
- Hard timeout in the parent, race case included (item 4); `llm_feedback` rename;
  `.mypy.ini` (excludes `moulinette/`).
- Packaging: `src` as the installed package (2026-10-30).

### Next
- [ ] Create `sandbox_mcp` from `sandbox`, merge `origin/mcp-server` (only
  `.gitignore` and `pyproject.toml` overlap; watch for a duplicate `mcp` dependency),
  `uv sync`, check `uv run sandbox`.

### Pending from before
1. [ ] Claude explains `src/sandbox/test.py` line by line (two-level `try`,
   `getattr(proc, stop)()`, the `finally` cleanup, `SIG_IGN`, the triple-quoted child
   program passed to `-c`, return codes). Then rewrite it by hand.

### Now: the `Sandbox` parent (test after each step)
2. [x] **Spawn + basic `execute` + cleanup.**
2b. [x] **Unencodable strings crash the child** → `_utf8_safe` in the worker.
2c. [ ] **Unencodable strings in the parent.** A real lone surrogate in the LLM's text
   (Python's `json` accepts `\ud800` in an API response) → `send(Code(...))` raises in
   the parent. Clean the source before sending (same helper, shared module?).
3. [x] **Child death:** EOF or `BrokenPipeError` → reap, respawn, `RESET` result.
4. [x] **Hard timeout (parent):** `threading.Timer` → flag + `kill()`, EOF → reset
   with a timeout message; race → result kept + note. (`terminate` → grace → `kill`
   moved to item 5, with the `SIGTERM` handler.)
5. [ ] **Soft timeout (child):** `setitimer` + custom exception, partial stdout in the
   result, new `Outcome` value; pause/resume with remaining time ≈ 0; `SIGTERM`
   handler for the hard-kill path.
   - [x] arm / disarm (nested `try`), `ExecutionTimeout` → `HALTED`, partial stdout.
   - [x] `HALTED` feedback message; masked timeouts via the `_halted` flag.
   - [x] REPL handler: solved by item 7 (the REPL's code now runs in the child).
   - [x] Pause/resume around tool calls (child alarm: item 6 step 2; parent timer:
     step 3).
   - [x] `SIGTERM` handler (written by Claude): why = a hard timeout used to be
     `kill()` = instant death → partial stdout lost. Now `terminate()` → child sends
     it → grace → `kill()`. See *Current state*. To read through and understand.
6. [ ] **Tool calls:** parent dispatch loop on `PARENT_INCOMING_ADAPTER`; child
   wrappers through the channel (see MCP below). **Pause the hard timer** around each
   MCP call: a `Timer` can't pause → cancel + `join()`, remaining time from
   `time.monotonic()`, resume = new `Timer` with what's left.
   - [x] Step 1, parent: `Sandbox(config, tools: dict[str, Callable[..., str]] | None
     = None)` (copied: `dict(tools)`; `None` default, not `{}`); `_run_tool(call)` →
     `UNAVAILABLE` (unknown name, empty `content`) / `TOOL_ERROR` (`except Exception`,
     `"Type: message"`) / `SUCCESS`; `execute()` loops on `receive` until
     `ExecutionResult | None`, answers each `ToolCall`, `BrokenPipeError` on that send →
     `None` + `break`; the Ctrl-C drain loops too, **ignoring** `ToolCall`s, inside the
     second-Ctrl-C `try`. Tested `_run_tool` alone (known, unknown, raises, missing /
     wrong arg); timeout + Ctrl-C tests unchanged. Non-`str` return (strict model →
     `ValidationError` → parent crash) → `isinstance` check → `TOOL_ERROR` "Tool 'x'
     returned int instead of str" (a contract violation = our bug, shown, not hidden by
     `str()`). Tested `int` and `None`.
   - Decided: the **wrapper** writes the `UNAVAILABLE` message (it knows its name). The
     MCP layer (items 10–11) adapts `CallToolResult` to the `Callable[..., str]`
     contract: text blocks joined, `isError` → **raise** → `TOOL_ERROR` via
     `_run_tool`'s `except Exception`. `_run_tool` never knows about MCP.
   - [x] Step 2, child: `_call_tool(name, args) -> str` (generic: protocol) + `_echo`
     (thin: signature → `args`), `echo` in `__builtins__`. `_tool_call_id` counter.
     Alarm paused with `remaining, _ = setitimer(ITIMER_REAL, 0)` before a
     `try: send; receive / finally: setitimer(ITIMER_REAL, remaining)` (no `except`;
     `0` restores "disarmed", no `if` needed). EOF → `os._exit(0)` (parent gone).
     id mismatch → stderr message (`flush=True`) + `os._exit(PROTOCOL_ERROR_EXIT_CODE
     = 70)` → parent: EOF → `RESET` "exited unexpectedly". `TOOL_ERROR` /
     `UNAVAILABLE` → `TOOL_ERROR_PREFIX = "[TOOL ERROR] "` + text (`constants.py`).
     Tested: round trip, many calls, persistence, `echo()` → `TypeError` in the child
     (shows `SandboxWorker._echo()`: fix `__name__`/`__qualname__` in item 12), shadow +
     `del`, unicode, timeout after tools, non-`str` / raising / unknown tool, a 4 s tool
     under a 3 s limit (soft alarm paused: `SUCCESS`), Ctrl-C during a tool (back in 1 s,
     `x` kept). **Still wrong:** a 5 s tool → hard-killed at 4.5 s (`RESET` "your code
     ran longer…") → step 3.
   - [x] Step 3: parent's hard timer paused around `_run_tool` (see *Current state*).
     5 s tool under a 3 s limit → `SUCCESS`.
   - [ ] Re-run the Ctrl-C tests in a pty (idle, loop, resisting loop, during a tool).
   - [ ] **Ctrl-C during `_run_tool`:** the timer is paused (cancelled) when the
     `except KeyboardInterrupt` runs → nothing protects the drain's `receive` if the
     child ignores the SIGINT (only a second Ctrl-C). Restart a timer for the drain?
7. [x] **REPL refactor** onto `Sandbox` (drop the stdin `Channel` stopgap).
7b. [x] **Ctrl-C handling**: child in its own session, SIGINT forwarded during exec
   only, drain + re-raise, pending note after a forced restart.
   - [x] Second Ctrl-C during the drain → `kill()`, `drained = None` → respawn + note,
     then bare `raise` (the **first** `KeyboardInterrupt`). Tested: back at once, next
     step `NameError` + note.
8. [ ] Child logging (optional): handler on stderr or a file, **never stdout**.

### Then: MCP tools
9. [ ] Experiment: connect to `mcp_tools_mbpp.py` from a scratch file, print
   `list_tools()` and a raw `CallToolResult` (`content` = list of blocks, `is_error`,
   `structured_content`). Call `run_tests` with passing tests and with crashing code.
   Then do the same over streamable HTTP. Needs: `uv add mcp`, a worktree of
   `origin/mcp-server` (see *MCP* decisions), async basics (see *Async*).
   - [ ] Talk to the team: who owns the MCP client (theirs: `McpClient`)?
10. [ ] MCP client in the parent: stdio + HTTP from the CLI flags, `list_tools` once
    at startup, `call_tool` on each `ToolCall`. Sync child ⇄ async SDK bridge.
11. [ ] Hand-write one wrapper (`read_file` or `run_tests`) on top of the channel:
    args → dict (names from `inputSchema`), required check, `TypeError` in Python's own
    wording, flatten text blocks, error → marked string. Decide: non-text blocks
    dropped or mentioned?
12. [ ] Generalize to `make_tool_fn(tool_name, schema)`: a factory, not a closure
    defined straight in the loop (late binding: all wrappers would call the last
    tool). Handle a schema without `required`. Set `__name__` / `__doc__`.
    - [ ] Warm-up: predict then run `[f() for f in [lambda: i for i in range(3)]]`.
    - [x] Decided: wrappers in `namespace["__builtins__"]`, like `final_answer`. Lookup
      is globals → builtins: `read_file = 3` only *shadows* the tool, `del read_file`
      brings it back (in globals it would be gone until a respawn).
13. [ ] Sandbox manual generated from the same tool list (name, description,
    params), plus `final_answer`.

### Later: remaining security layers
14. [ ] Read the audit hooks docs and PEP 578; list events for imports, files,
    network.
15. [ ] Decide on transitive module access (see open questions).
16. [ ] Mitigate known escapes (`__subclasses__`, `__class__.__mro__`, `getattr`
    chains). Goal = block the obvious paths, not prevent everything:
    - builtins: keep `getattr`, `setattr`, `delattr`, `vars`, `globals`, `locals`,
      `dir`, `type`, `object` out of the default list; decide what happens if a config
      adds them back;
    - AST check in `execute()` before `compile`: reject `ast.Attribute` / `ast.Name`
      starting with `_` (or dunders), with a clear error;
    - attack snippets first: `__subclasses__` walk, `__globals__`,
      `"{0.__class__}".format(x)` (no `ast.Attribute`!); check that defining a class
      still works.
17. [ ] Filesystem, then network, then memory.

**Method:** for each concern, write the attack snippets first, watch them succeed,
then enforce until they fail.

### Optional (polish, later)
- [ ] Compile-time `SyntaxError` in the same `Step N, line M` style as runtime errors
  (currently `File "<sandbox-N>", line M` from `format_exception_only`). Rebuild the
  location line from `e.filename` / `e.lineno` with a shared "filename + lineno
  (+ optional name) → location + code line" helper; caret from `e.offset` (1-based),
  shifted by whatever `lstrip()` removes.
- [ ] Branch on "no sandbox frames" rather than `isinstance(e, SyntaxError)` if the
  syntax formatter gets merged into `_format_user_traceback`: a runtime `SyntaxError`
  (e.g. `ast.parse`, if a config allows it) has frames and must keep them; its caret
  already comes through `format_exception_only`.
- [ ] Step number parsed back from the filename (`split('-')`): define the
  `"<sandbox-"` prefix once and use it to build and strip, or store the step number
  next to the source in `_sources`.
