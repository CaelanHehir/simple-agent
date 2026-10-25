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

---

## Current state of the code
- **Packaging:** hatchling, `packages = ["src/sandbox"]`, entry point
  `sandbox.__main__:main`. `uv run sandbox` works.
- **CLI:** `config_path` (optional), `--mcp-stdio`, `--mcp-server`.
- **`SandboxConfig`:** `extra="forbid"`, `strict=True`, numeric fields bounded by
  MIN/MAX constants (`constants.py`), `authorized_builtins` validated against
  `builtins`. `sandbox_template.json` == defaults.
- **Config loader:** `OSError` / `JSONDecodeError` / `ValidationError` → clean
  message + non-zero exit. Invalid test configs live in `tests/`.
- **`build_namespace(config) -> (namespace, answer_storage)`:** restricted
  `__builtins__`, `check_auth_import`, `safe_import`, `final_answer`.
- **`safe_import`:** done and tested (see Imports below).
- **`ExecutionResult`:** `outcome: Outcome` (required; `success` / `syntax_error` /
  `runtime_error`), `stdout`, `full_traceback`, `llm_traceback` (all `str`, `""` =
  nothing), `final_answer: str | None`.
- **Files:** `utils.py` (`build_namespace`), `worker.py` (`SandboxWorker`), `repl.py`.
- **`SandboxWorker(config)`:** builds namespace + storage itself; private step counter
  (from 1) and `_sources`; `_format_user_traceback(e)` fills `llm_traceback` on
  runtime errors (sandbox frames only, with code lines, across steps).
- **`SandboxWorker.execute(source)`:** resets the storage, compiles
  (`SyntaxError`/`ValueError` → early return), captures stdout, catches `FinalAnswer`
  and `Exception`, applies "answer wins", builds one result at the end. Tested on
  print / runtime error / answer / swallowed answer + crash / bad answer type /
  storage reset / syntax / null byte; `KeyboardInterrupt` propagates.
- **`final_answer`:** rejects non-`str` with `TypeError` before storing.
- **REPL:** works (multiline, history, `exit`/EOF, Ctrl+C); prints the raw
  `ExecutionResult` (temporary).

---

## Concepts learned

### Execution core
- `exec(code, namespace)` with **one dict passed as globals** (so comprehensions and
  closures resolve); reusing the same dict makes variables persist.
- `compile` modes: `"single"` echoes expressions (human REPL), `"exec"` doesn't
  (agent blocks). `codeop.compile_command` only answers "is the input complete?";
  `compile(source, "<sandbox>", "exec")` produces the code that runs and gives a known
  filename for frame filtering.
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

### Why in-process restriction isn't a wall
- With `__builtins__ = {'print': print}`, `().__class__.__bases__[0].__subclasses__()`
  still reaches the whole class graph, and `<function>.__globals__` hands back the real
  builtins and `os.environ` (API keys). Proved in our own code.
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
- **Framing:** `json.dumps` (no `indent`) is always one line → NDJSON is safe. Always
  flush, or both sides deadlock.
- **Tagged unions:** one Pydantic model per message kind with a `type: Literal[...]`,
  plus a discriminated union. No fat model full of optionals.

### Timeout and signals
- A signal handler can raise at the current bytecode: it unwinds out of `exec`, the
  child survives, and the namespace keeps step N's partial changes.
- Limits: catchable by the code; long C-level ops (`10 ** 10 ** 8`) never yield;
  handlers only run in the main thread.
- Don't use `KeyboardInterrupt` for the timeout (must propagate, must be
  distinguishable from Ctrl+C) → custom exception.
- `SIGKILL` can't be caught: a hard-killed child loses its namespace and in-memory
  output.
- `signal.setitimer` returns the remaining time (pause/resume). Re-arming with `0`
  **disables** the timer.

---

## Decisions

### Architecture
- **Subprocess**, not multiprocessing: one long-lived child (`Popen`, scrubbed `env=`,
  no API keys) owns the persistent namespace. The parent holds the keys and the loop
  and never execs LLM code. Rejected: fresh child per step + pickled state.
- **Lifetimes:** one child **per task**, alive across all its iterations (new task →
  new child: no leaks between tasks, reproducible runs). Inside it, one worker object
  (`execute(source)` method) holds the namespace, `answer_storage`, step counter and
  sources: all persist across steps (only the storage *value* is reset per
  `execute()`). Everything resets only with a new worker (new task or respawn after a
  hard kill).
- **Layers:** Orchestrator ⇄ Sandbox parent ⇄ Child. The orchestrator and the REPL
  only see `execute(code) → ExecutionResult`.
- **Core vs callers:** `execute(source, namespace)` holds compile, exec, exception
  handling, frame filtering, logging. The REPL (input, prompts, `codeop`, exit/EOF,
  Ctrl+C, printing) and the future agent worker both call it. The worker does not
  drive the REPL through stdin.
- **Channel:** child stdin/stdout, NDJSON, typed messages. Parent → child: `code`,
  `tool_result` (shutdown?). Child → parent: `tool_call`, `observation`. User prints
  are redirected inside the child so they never mix with protocol messages.

### Config
- `ConfigDict(extra="forbid", strict=True)`; numeric fields `> 0` with upper bounds as
  named constants.
- **Bounds** (`src/sandbox/constants.py`, inclusive `ge`/`le`; MIN/DEFAULT/MAX):
  time 3 / 30 / 120 s (max ≤ MBPP task budget; tool calls don't count, the alarm is
  paused), memory 64 / 512 / 1024 MB. They catch typos and unit mix-ups (fail
  closed); max ≥ default or the default config is invalid. Memory min is
  **provisional**: RSS-based (bare interpreter 13.6 MB, + pydantic + default
  allowlist 20.7 MB, macOS); re-measure under `RLIMIT_AS` in Docker (#18), where
  virtual size ≫ RSS.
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
  Python's (`  Step N, line M, in f` + 4-space code line). Needed because functions
  from step 2 can fail in step 5, and a fixed filename can't tell sources apart.
- `compile()` raises `ValueError` on null bytes on 3.10 (`SyntaxError` from 3.12) →
  caught with `SyntaxError`, both in `execute()` and around `codeop` in the REPL.
- REPL prompts are plain (`>>> ` / `... `): libedit mangles colored prompts.

### Timeout
- **Soft:** the child owns the alarm; the handler raises a custom timeout exception;
  child and namespace survive.
- **Soft-timeout observation:** "timed out after X s" + partial stdout + a generic
  warning that variables assigned before the timeout are kept and may be incomplete.
  Rejected: listing changed names (misses in-place mutations), saying nothing.
- **Hard-kill sequence:** `terminate()` → short grace → `kill()`. The child's setup
  installs a `SIGTERM` handler that sends the partial stdout and exits with
  `os._exit` (uncatchable; `sys.exit` raises `SystemExit`, which shape B swallows).
  Helps when the soft alarm failed because the code swallows exceptions; useless for
  long C-level ops (handlers only run between bytecodes) → `kill()` covers it. The
  child's own modules may use `os` (the allowlist only applies to the sandbox
  namespace). Never allow `signal` in a config. Writing from a handler mid-message
  can corrupt the protocol → design in #14.
- **Hard:** the parent owns a fallback timer (timeout + grace); if the child is still
  stuck, kill and respawn with an **empty namespace**, and say so explicitly in the
  observation. No replay, no snapshot.

### MCP
- The MCP connection lives in the **parent** (survives child deaths; separate security
  domain). In the child, each tool is a **proxy wrapper** that sends a `tool_call` and
  blocks until the matching `tool_result`.
- Tools are discovered at runtime; wrappers and the sandbox manual are generated from
  the same schema. MCP tools run outside the sandbox.
- Every `tool_call`/`tool_result` carries a per-call ID.
- The child **pauses its alarm** during tool calls (pause before `try`, resume in
  `finally`).

---

## Open questions

**Execution / results**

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

**Process / timeout / MCP**
- Grace period: how long? config field or constant?
- Resume with remaining time ≈ 0: re-arm with a minimum, or time out right away?
- The parent's fallback timer must also pause during tool calls. What if an MCP tool
  never returns?
- Tool error (MCP error, dead server): how it's encoded in `tool_result`, what the
  wrapper raises.
- Mismatched call ID: discard or raise? ID = counter or `uuid`?
- How the child gets the tool list to build its wrappers.
- Partial output after a hard kill: the child's `StringIO` dies with it. How does the
  parent still get it?
- One message union per direction?

---

## To-do

### Now: finish the execution core
1. [x] **Bug:** `"*" in fromlist` runs before the `fromlist is not None` guard →
   `import math` raises `TypeError`.
2. [x] Clean up `ExecutionResult`: one type per field (no `str | list[str]`), an
   explicit outcome field (room for timeout/killed later), `final_answer` as
   `Optional` ("never called" ≠ `""`).
3. [x] Finish `execute()`: runtime-error return, success return, `except FinalAnswer`
   (+ reading `answer_storage`), stdout capture. Remove the debug `print`.
4. [x] Write `format_user_traceback` (frames from `<sandbox>` only).
   - [x] Guard the line lookup in `_format_user_traceback`: `lineno` `None` →
     `TypeError`, too big → `IndexError` (both escape `execute()` and crash the
     worker), `0` → index `-1` = silently the wrong line. Invalid → print the frame
     line without the code line.
5. [x] REPL prints the `ExecutionResult` (`print_exec_result`). REPL compiles in
   `"single"` (echoes `2 + 2`), agent in `"exec"`: `execute(source, mode:
   Literal["exec", "single"] = "exec")`. `Literal` is static only; a bad mode reaching
   `compile()` would be reported as a syntax error. Side effect of `"single"`:
   `sys.displayhook` writes `_` to the **real** `builtins` (host state, see #17).
6. [x] `SandboxConfig`: upper bounds as named constants.

### Next: process model (experiments in a scratch file, `uv run python`)
7. [x] Signal handler + custom exception against `while True: pass`. → Stops it.
8. [x] Same against a `try/except BaseException: pass` loop (expected to fail →
   confirms the hard kill). → Depends on where the `try` is:
   - `try` **outside** the loop: the exception breaks the loop, gets swallowed, code
     continues after the `try` → looks like the timeout worked.
   - `try` **inside** a loop (`while True: try: <loop> except BaseException: pass`):
     every alarm is caught, even a repeating `setitimer` interval → never stops.
     Realistic LLM shape (`while True: try: ... except: continue`).
   - `setitimer` without `interval` fires **once**; after it's swallowed nothing
     fires again.
   - **Conclusion:** no signal turned into a Python exception can stop code that
     catches everything → the parent's hard kill (`SIGKILL`, never delivered to
     Python code) is required, not optional.
9. [x] Namespace after a soft interrupt: `x = 1`, then `y = 2; while True: pass`.
   Predict, then print. → `x` and `y` both present: no rollback, every statement
   completed before the signal stays done (incl. half-done mutations like a
   half-filled list).
   - Setup lessons: `y = 2; while ...` is a `SyntaxError` (`;` only joins simple
     statements, use `\n`). Without `signal.signal(SIGALRM, handler)`, the default
     action **terminates the process** (no Python exception). A repeating interval
     must be disarmed (`setitimer(..., 0)`) after catching, or it fires again outside
     the `try`. Catch only the custom timeout exception, only around the exec.
10. [x] Parent `Popen`s a child, waits with a deadline, kills it (`terminate` vs
    `kill`). Script: `src/sandbox/test.py` (written by Claude). Results:
    - `poll()` = `None` while running; negative = killed by that signal (`-15`
      `SIGTERM`/`terminate()`, `-9` `SIGKILL`/`kill()`).
    - A child with `SIGTERM` → `SIG_IGN` + shape-B loop survives `terminate()`;
      only `kill()` stops it.
    - `wait(timeout=...)` raising `TimeoutExpired` only means the parent stopped
      waiting: the child keeps running. A parent that exits doesn't kill its child →
      orphans at 100% CPU (3 left over from early runs). Always stop + reap in a
      `finally`.
    - Dead but un-`wait()`ed child = **zombie** → reap before respawning.
    - `Popen("python -c ...")` as one string = one program name → `FileNotFoundError`;
      pass a list. Use `sys.executable`, not `"python"` (PATH lookup). No
      `shell=True`.
    - If `Popen` raises, `proc` is never bound (same as `__import__`: names bound
      after the call returns).
10b. [ ] **Next session, first:** Claude explains `src/sandbox/test.py` line by line
    (two-level `try`, `getattr(proc, stop)()`, the `finally` cleanup, `SIG_IGN`,
    the triple-quoted child program passed to `-c`, return codes). Then rewrite it by
    hand.
11. [ ] `setitimer` pause/resume, including remaining time ≈ 0.
12. [ ] `json.dumps(..., indent=2)` breaks the one-line guarantee.

### Design (write before coding the child)
13. [ ] Message models: `Code`, `ToolCall` (id, name, args), `ToolResult`
    (id, result / error), `Observation` (outcome, `final_answer` Optional, partial
    output, who builds it after a hard kill).
14. [ ] Child main loop in plain words: one-time setup (limits, namespace, builtins,
    imports, wrappers, handler) → wait for a message (EOF → clean exit) → arm alarm →
    exec → disarm on every path → send the observation.
    - [ ] Logging in the child (not required by the subject; `full_traceback` already
      reaches `solution.json` via `sandbox_output`). Use: debugging the child,
      surviving a hard kill. Handler on stderr or a file, **never stdout**
      (protocol channel).

### Later: remaining security layers
15. [ ] Read the audit hooks docs and PEP 578; list events for imports, files,
    network.
16. [ ] Decide on transitive module access (see open questions).
17. [ ] Mitigate known escapes (`__subclasses__`, `__class__.__mro__`, `getattr`
    chains; ISSUES.md #14). Goal = block the obvious paths, not prevent everything:
    - builtins: keep `getattr`, `setattr`, `delattr`, `vars`, `globals`, `locals`,
      `dir`, `type`, `object` out of the default list; decide what happens if a config
      adds them back;
    - AST check in `execute()` before `compile`: reject `ast.Attribute` / `ast.Name`
      starting with `_` (or dunders), with a clear error;
    - attack snippets first: `__subclasses__` walk, `__globals__`,
      `"{0.__class__}".format(x)` (no `ast.Attribute`!); check that defining a class
      still works.
18. [ ] Filesystem, then network, then memory.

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
