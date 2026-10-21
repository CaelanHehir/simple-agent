# Work log — sandbox (bturro)

## Session (2026-10-16 → 2026-10-18)

Focus: read the subject, designed the sandbox from first principles, started the
interactive REPL. Full design reasoning lives in `NOTES.md`.

### Learned / reasoned
- **Execution core:** `exec(code, namespace)` with one dict (passed as globals so
  comprehensions/closures resolve correctly); same dict reused → variables persist.
- **compile modes:** `"single"` for the human REPL (auto-echoes expressions),
  `"exec"` for agent blocks. `eval` = expressions, `exec` = statements.
- **Proved the escape in our own code:** with `__builtins__ = {'print': print}`,
  `().__class__.__bases__[0].__subclasses__()` still reaches the full class graph,
  and `<method>.__globals__` hands back the REAL builtins + `os.environ` (API keys!).
  ⇒ in-process restriction is NOT a wall; the OS boundary is.
- **allowlist > blocklist:** false-positive (safe code blocked, cheap) beats
  false-negative (escape, catastrophic). Generous with SAFE builtins is free;
  capability builtins (open/eval/exec/__import__/compile) stay out — also because
  `exam_sandbox.sh` tests builtin/import block independently.
- **final_answer** = a custom exception that is raised (carries the value) → stops
  exec. Exception handling: `except FinalAnswer` then `except Exception`; let
  KeyboardInterrupt/SystemExit propagate (they're BaseException, not Exception).
- **Tracebacks don't cross a process boundary / can't be pickled** → format in the
  child to strings. `traceback.format_exception_only` = clean error w/o frame chain;
  compile-time SyntaxError (no frames) vs runtime raise (full stack) explains the
  "clean vs noisy" traceback difference.
- **MCP tools** run OUTSIDE the sandbox (separate server, not subject to sandbox
  timeout). Sandbox injects wrapper functions into the namespace that forward calls
  to the MCP client. Tools are DISCOVERED at runtime ("list tools") — nothing
  hardcoded; wrappers + the sandbox manual are generated from the same schema.

### Decisions
- **subprocess architecture** (not multiprocessing): fresh interpreter, explicit
  scrubbed `env=` (no API keys in the child), flat JSON over stdin/stdout. Child
  spawned ONCE before the loop; child owns the persistent namespace; parent holds
  keys + loop and never execs LLM code.
- REPL uses `codeop.compile_command` for multiline continuation; agent path doesn't
  need it (LLM sends complete blocks).
- Prompt color dropped — libedit (macOS readline) doesn't honor `\001/\002`
  width markers, so colored prompts corrupt history redraw. Plain `>>> ` / `... `.

### Code progress
- Packaging fixed: added `[build-system]` (hatchling) + `packages = ["src/sandbox"]`,
  entry point `sandbox.__main__:main`. `uv run sandbox` works.
- `interactive_sandbox()`: input loop, `codeop.compile_command` multiline buffer,
  `exec` into namespace, SyntaxError shown via `format_exception_only`, readline
  history, `exit`/EOF handling, KeyboardInterrupt caught.
- Argparse: `template_file_path` (nargs="?"), `--mcp-stdio`, `--mcp-server`.

### Open / next
- Add `except Exception` around the exec so runtime errors don't crash the REPL.
- Builtins allowlist: in SandboxConfig vs hardcoded vs hardcoded-default-config-narrows
  (leaning hardcoded, security-critical, shouldn't be user-wideneable).
- MCP client placement: parent vs child (how a wrapper call crosses to the server).
- Killability of the long-lived child (interrupt-inside vs parent-kills + namespace
  loss tradeoff).
- OS-level filesystem enforcement with stdlib only (MBPP, no Docker).
- Move the subprocess child + JSON protocol from design to code.

## Session (2026-10-19)

Focus: config validation, timeout/kill design, parent⇄child protocol, MCP proxying.
Design only, no sandbox code written. Resolves two open items from last session
(MCP placement, killability).

### Learned / reasoned
- **Pydantic is lax by default:**
  - unknown keys are silently ignored (`extra="ignore"`), so a typo like
    `max_memmory_mb` silently falls back to the default;
  - types are coerced (`"30"` → `30`). **Strict mode** turns coercion off.
- **Fail closed vs fail open:** an invalid config must not fall back to the defaults,
  either for the whole file or field by field. The defaults may be *more permissive*
  than what the user meant, and a partial merge is a config nobody wrote.
- **`json.load` + `model_validate`** gives two distinct errors:
  - `JSONDecodeError` = bad syntax;
  - `ValidationError` = bad content (it holds *all* errors at once; `.errors()` gives
    them as structured data).
  - A missing/unreadable file is a third case (`OSError`).
- **`/testbed` and `/tmp/agent` are absolute paths**, not repo folders:
  - `/testbed` is provided by the SWE-bench Docker container;
  - macOS's root filesystem is read-only, so local testing uses a separate config with
    real local dirs;
  - `/tmp/agent` = scratch, can be created at runtime.
- **pickle stores functions by reference** (module + name), not by code. A function
  defined by `exec` lives only in the namespace dict, so pickling fails
  (`Can't pickle <function f>: it's not found as __main__.f`). Verified by experiment.
  Since MBPP = "write a function", state can't be shipped between processes this way.
- **A signal can interrupt code without killing the process.** The handler raises an
  exception at the current bytecode, it unwinds out of `exec`, and the child catches
  it and survives. The namespace stays in memory, including step N's partial changes.
- **Limits of the soft interrupt:**
  - the code can catch it (`except BaseException: pass` in a loop);
  - a long C-level op (`10 ** 10 ** 8`) never yields to the handler;
  - handlers only run in the main thread;
  - don't use `KeyboardInterrupt` for the timeout (it must propagate, and it must be
    distinguishable from a real Ctrl+C), so use a custom exception.
- **`SIGKILL` can't be caught.** A hard-killed child can't save anything, so its
  namespace and in-memory `StringIO` output are gone.
- **`subprocess` vs `multiprocessing`:**
  - `subprocess` = any program, byte streams, explicit `env=`;
  - `multiprocessing` = a Python function, `Pipe`/`Queue` built in;
  - mixing them works against the API;
  - start methods: `fork` copies the parent's memory (keys!), `spawn` = new
    interpreter; the macOS and Linux defaults differ on 3.10.
- **Message framing:**
  - `}` is not a valid delimiter;
  - `json.dumps` escapes real newlines to `\n`, so its output is always one line
    (unless `indent=` is used), which makes **newline-delimited JSON (NDJSON)** safe;
  - length-prefixed framing is also correct (and cheap); the trade-off is
    complexity, not compute;
  - always **flush** after writing, or parent and child deadlock waiting on each other.
- **Discriminated (tagged) unions:** one Pydantic model per message kind, each with a
  `type: Literal[...]` field, plus a union with a discriminator. Avoids one fat model
  full of optional fields that allows nonsense states.
- **`signal.setitimer` returns the remaining time**, so it can be paused and resumed.
  Trap: re-arming with `0` *disables* the timer instead of firing it.
- **Layers:** Orchestrator ⇄ Sandbox parent ⇄ Child. The orchestrator (and the REPL)
  only sees `execute(code) → Observation`, never the pipes or the child.
- Run everything with `uv run python` (Python 3.10), not the system `p3` (3.13).

### Decisions
- **Config:**
  - `ConfigDict(extra="forbid", strict=True)`;
  - numeric fields must be `> 0` and have upper bounds (named constants, not magic
    numbers);
  - no file → defaults;
  - file given but invalid → clean error message (no traceback), sandbox refuses to
    start, **non-zero exit**.
- **Config loading:** `json.load(f)` then `model_validate`.
- **Template files:** `sandbox_template.json` mirrors the defaults (documentation);
  a separate test config uses visibly different values (short timeout, changed
  imports, local dirs) to prove that loading works.
- **Process model:** one long-lived child (`subprocess.Popen`, clean `env=`) holds the
  persistent namespace. Rejected: a fresh child per execution plus pickled state
  (functions can't be pickled).
- **Timeout = two levels:**
  1. soft: the **child owns the alarm** (`signal`); its handler raises a custom
     timeout exception, which interrupts the exec but keeps the child and namespace;
  2. hard: the **parent owns the fallback timer** (timeout + grace period); if the
     child is still stuck, it kills it and respawns a fresh child with an **empty
     namespace**.
- **After a hard kill:** the observation must say explicitly that the whole namespace
  was reset, so the LLM redefines what it needs. No replay or snapshot.
- **MCP connection lives in the parent.** It survives child deaths, and MCP is a
  separate security domain. In the child, each tool is a **proxy wrapper** that sends
  a `tool_call` to the parent and blocks until the `tool_result` comes back.
- **Channel:** child stdin/stdout, NDJSON, typed messages:
  - parent → child: `code`, `tool_result`, (shutdown?)
  - child → parent: `tool_call`, `observation`
- **User prints are redirected** inside the child (needed anyway to capture output),
  so they never mix with protocol messages on stdout.
- **Every `tool_call` / `tool_result` carries a per-call ID** so a result is never
  matched to the wrong call (safety net).
- **The child pauses its alarm during tool calls** (tool time isn't sandbox time).
  This is the real fix for stale results. The pause goes before the `try`; the
  resume goes in `finally`.

### Open questions
- Soft interrupt that succeeds: the namespace holds step N's *partial* changes. Should
  the observation mention it?
- Grace period: how long? Config field or constant?
- Resume with remaining time ≈ 0: re-arm with a small minimum, or raise the timeout
  right away?
- The parent's fallback timer must also pause during tool calls. What if an MCP tool
  never returns (a parent-side tool limit, or rely on the orchestrator's budget)?
- Tool error (MCP error or dead server): how is it encoded in `tool_result`, and what
  does the wrapper raise in the child?
- Wrapper receives a mismatched ID: discard and keep reading, or raise?
- Call ID: counter or `uuid`?
- Where the child gets the tool list to build its wrappers.
- Partial output after a hard kill: the `StringIO` dies with the child. How does the
  parent still get it?
- Missing allowed directory at startup: fatal, warning, or just unreachable?
- `/tmp/agent` cleanup: per execution, per task, or at exit?
- Memory limit (`resource.setrlimit`, inside the child): which `RLIMIT_*`, how much
  the interpreter's baseline uses up, how the parent tells `MemoryError` from a dead
  child. macOS doesn't fully enforce these, so test on Linux/Docker.
- Does the parent receive only the messages its direction allows (one union per
  direction)?

### To-do
**Experiments (scratch file, `uv run python`):**
1. [ ] Signal handler + custom exception against `while True: pass`
2. [ ] Same against a `try/except BaseException: pass` loop (expected to fail; confirms
   why the hard kill is needed)
3. [ ] Namespace survives a soft interrupt: `x = 1`, then `y = 2; while True: pass`.
   Predict, then print the namespace.
4. [ ] Parent `Popen`s a child, waits with a deadline, then kills it
   (`terminate` vs `kill`)
5. [ ] `setitimer` pause/resume, including the remaining-time-≈-0 case
6. [ ] `json.dumps(..., indent=2)`: check that it breaks the one-line guarantee

**Design (write before coding):**
7. [ ] Message models: `Code`, `ToolCall` (id, name, args), `ToolResult`
   (id, result / error), revised `Observation`:
   - an explicit outcome (ok / error / timeout / killed);
   - `final_answer` as Optional ("never called" ≠ `""`);
   - traceback vs stderr: who reads each?
   - partial output;
   - who builds it after a hard kill?
8. [ ] Child main loop in plain words:
   - one-time setup (limits, namespace, builtins, imports, wrappers, handler);
   - wait for a message, with EOF → clean exit;
   - arm alarm → exec → disarm on every path;
   - send the observation.

**Code:**
9. [ ] `SandboxConfig`: `ConfigDict`, `Field` bounds, constants
10. [ ] Config loader: `OSError` / `JSONDecodeError` / `ValidationError` → clean
    message + non-zero exit
11. [ ] Test config file with non-default values; show the active config at REPL start

## Session (2026-10-19, part 2): builtins, imports, filesystem

Focus: where each restriction is enforced, and how imports actually work.

### Learned / reasoned
- **Policy vs mechanism:** `SandboxConfig` is the *policy* (what is allowed). It
  enforces nothing. The enforcement layers are the *mechanism* (how it holds). One
  policy entry can be enforced by several layers.
- **Enforcement layers in the child**, from weakest to strongest:

  | Layer | Controls | Bypassable by LLM code? |
  |---|---|---|
  | Namespace (`__builtins__`, injected funcs) | which names the code sees | yes, via introspection (proved last session) |
  | Import machinery (`__import__`, `sys.meta_path`) | what `import x` does | depends on the hook |
  | Process-wide hooks (audit hooks, PEP 578) | interpreter events, whatever path triggered them | much harder; still to study |
  | OS / process (`env=`, rlimits, cwd, ...) | what the process can do at all | no (kernel-enforced) |

- **`sys.meta_path`** is a plain list of finder objects, asked **in order**; the first
  one to return a spec wins. Default: built-in, frozen, and `sys.path` finders. A
  custom finder must be inserted at **index 0**, or the defaults answer first and it is
  never called.
- **A finder** = an object with `find_spec(self, fullname, path, target=None)`.
  It returns a spec, or `None` ("not me, ask the next finder"). `path` is `None` for a
  top-level module and the parent package's `__path__` for a submodule.
- **Bug hit: inserted the class, not an instance.** On the class, `find_spec` is
  unbound, so the arguments shift by one (`self` ← name, `fullname` ← path), which is
  why `print(fullname)` showed `None` and directory lists.
- **Experiment result** (finder printing `fullname`; `import json` twice, then
  `import os`):
  - the first `import json` → 5 lookups: `json`, `json.decoder`, `json.scanner`,
    `_json` (C accelerator), `json.encoder`. One import triggers the package's own
    imports;
  - the second `import json` → nothing;
  - `import os` → nothing.
- **`import x` checks `sys.modules` first.** If the module is already loaded, no finder
  is asked. ⇒ a finder sees every import that **loads** a module, not every **access**
  to one.
- **`os` is not a submodule of `sys`.** `sys` is built into the interpreter. `os` (and
  much more) is loaded **at interpreter startup**, before the script's first line
  (`site`, encodings, `io`, ...).
- **Relative imports need a package:** running `python file.py` makes it `__main__`
  with no parent package, so `from .x import y` fails. Run it with
  `uv run python -m sandbox.test`, or use an absolute import.
- **A checking `__import__`** = a function with the same signature as the builtin,
  `(name, globals=None, locals=None, fromlist=(), level=0)`, put into the namespace's
  `__builtins__["__import__"]`. It checks the request against the policy, raises a
  clear error if it's denied, and otherwise delegates to the saved real `__import__`.
  The `import` statement calls whatever `__import__` the code's `__builtins__` holds.

### Hypotheses to verify (not yet confirmed)
- Each module has its **own globals and `__builtins__`**. If so, `json`'s internal
  imports go through the *real* `__import__`, not the sandbox's. Then a checking
  `__import__` in the LLM namespace:
  - sees only imports **written by the LLM** (so `json.decoder` / `_json` aren't
    blocked);
  - **does** see `import os` even when `os` is already in `sys.modules` (the call
    happens before the cache lookup).
  - If both hold, this one layer solves both finder blind spots. Check
    `json.__dict__["__builtins__"]`.
- Escapes (`__subclasses__`, `__globals__`) can still reach the real `__import__` or
  `sys.modules` directly, so a second layer is needed (candidate: audit hooks).

### Open questions
- How do the different `import` forms reach `__import__`? (`name`, `fromlist`,
  `level`):
  - `import collections.abc`
  - `from collections import abc` (the submodule arrives in `fromlist`; how does the
    `collections.*` rule apply?)
  - `from collections.abc import Mapping`
  - `import math as m`
- What does the real `__import__` return for `import collections.abc`: the top
  package or the submodule?
- Should LLM code ever have `level != 0` (relative import)?
- Which exception should a denied import raise so the LLM understands it?
- Builtins: still hardcoded (not in `SandboxConfig`)? Which builtins are
  *capabilities* and which are just computation?
- Config can list dangerous builtins (`eval`, `exec`, `open`, …): denylist the ones
  that can't be made safe? Always replace `open` / `__import__` with the checking
  versions, whatever the config says? *Postponed until the `open` wrapper exists.*
- Audit hooks:
  - which events exist (`open`, `import`, `socket.connect`, `subprocess.Popen`?);
  - can a hook be removed once added;
  - what does PEP 578 say they are *not* for;
  - do they share the `sys.modules` blind spot for imports?
- Who can modify `sys.meta_path` / `sys.modules` from inside the sandbox?
- Filesystem:
  - which paths reach the disk besides `open`;
  - path comparison robust to `..` and symlinks (`os.path.realpath`).
- Network: is the import allowlist enough, or what if a config adds `urllib`?
- Child startup: what the `-S` / `-I` interpreter flags change.

### To-do
**Experiments:**
12. [ ] `uv run python -c "import sys; print(sorted(sys.modules))"` and
    `uv run python -X importtime -c "pass"`: what's loaded at startup, and by whom
13. [ ] Add `print("os" in sys.modules)` before the imports in `test.py`
14. [ ] Print `json.__dict__["__builtins__"]` vs the sandbox namespace's builtins
15. [ ] A checking `__import__` that only **prints** its arguments, for the 4
    `import` forms above
16. [ ] Then make it **block**: verify that `import json` still works (internal
    imports pass) and that `import os` is denied even though it's cached
17. [ ] Read the audit hooks docs and PEP 578; list the events relevant to imports,
    files and network

**Method:** for each concern, write the attack snippets first, watch them succeed in
the current REPL, then enforce until they fail. Order: builtins + imports → filesystem
→ network.
