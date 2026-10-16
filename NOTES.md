# Sandbox design notes (bturro)

Working notes for the sandbox part of Agent Smith. These are open questions and
reasoning, not conclusions — decisions get recorded once justified.

## The threat: `__class__.__bases__` escapes

- Even with an empty `__builtins__`, executed code can still write literals: `()`, `""`, `{}`.
- Every object exposes its type and ancestry through dunder attributes
  (`.__class__`, `.__bases__` / `.__mro__`, `object.__subclasses__()`).
- By walking up to the root `object` and down through its subclasses, code can
  reach classes that were never deliberately exposed — potentially ones that
  open files or spawn processes — **without importing anything**.
- These attributes are part of the object model itself, so you cannot delete
  them the way you delete a builtin.
- **Lesson:** "strip dangerous builtins" is ONE layer, not the wall. The subject
  lists it alongside five other restrictions (imports, paths, network, timeout,
  memory) for exactly this reason. No RestrictedPython allowed — stdlib only.

## Where should the real boundary sit?

Isolation levels, weakest to strongest:
- separate **thread** — shares memory + same OS process. Does NOT stop a
  filesystem escape, and can't cleanly kill runaway code. Rejected.
- separate **process** — gives killability (SIGTERM→SIGKILL, subject p.26) and a
  memory/crash firewall (enables `resource` memory limit). BUT a plain child
  runs as the same user with the same filesystem view: `open("~/.ssh/id_rsa")`
  still works. Process boundary alone ≠ filesystem isolation.
- **container / chroot / namespaces** — "a process where there's nothing
  dangerous to reach." SWE-bench gets this for free via Docker. MBPP and
  `exam_sandbox.sh` run the sandbox directly, so this isn't automatic there.

## Current thinking: layered defense

The process boundary buys killability + memory limit.
Filesystem safety comes from a second layer, not from the process boundary itself.

Key realization to pursue: the **import allowlist does most of the security work.**
If `os`, `sys`, `subprocess`, `socket` are NOT in `authorized_imports`, the
`__subclasses__()` walk still *works* but has far fewer dangerous classes to
reach. Shrinking the reachable attack surface may matter more than trying to make
`open()` itself safe.

## Execution engine (milestone 1 — no security, no MCP yet)

Core: `exec(code_obj, namespace)` where `namespace` is a dict I control.
- Same `namespace` dict reused across REPL entries → variables persist for free.
- Whatever I put in the dict is what the code can call: `final_answer`, MCP tool
  wrappers, a controlled `__builtins__`.

### compile modes — two front doors, same core
- **Human REPL** → `compile(src, "<sandbox>", "single")`: auto-echoes bare
  expressions via `sys.displayhook` (people expect REPL behavior). One statement
  at a time.
- **Agent loop** → `compile(src, "<agent_code>", "exec")`: multi-statement blocks
  (what the LLM sends). Nothing auto-prints.
  - **Decision: Option A.** The LLM is responsible for output — it must `print()`
    what it wants to observe (subject p.6 shows exactly this, models are prompted
    to print). Sandbox just captures stdout. Simple, predictable, clean to log.
  - Option B (sandbox auto-echoes last expression via `ast.Expr` inspection) is
    rejected for now — too much complexity for the agent path, adds noise. Keep as
    a localized upgrade if benchmarking shows models that don't print reliably.
- `eval` vs `exec`: `eval` takes expressions (returns a value), `exec` takes
  statements (returns None). `x = 5` is a statement → `eval` rejects it.

### stdout capture
- `print` writes to `sys.stdout`, which is just a rebindable name.
- In-process: `contextlib.redirect_stdout(io.StringIO())` — context manager so
  stdout is restored even if the code raises (vs manual reassign which leaks on
  exception).
- Cross-process: parent can't redirect the child's stdout; the **child captures
  its own stdout and ships the text back**.

### The Observation = two channels (never just one)
The LLM must never be left guessing (subject p.11). Every result carries:
1. **stdout** — what the code intentionally printed.
2. **error** — trimmed for the LLM (type + message + only the LLM's own frames).
Both can occur together (print 3 lines, then crash on line 4 → send both).

### Traceback trimming
- Raw traceback's top frames are MY frames (exec site, wrappers, src paths) →
  leaks sandbox internals + noise. Trim to only the LLM's frames.
- Mechanism: `compile(..., "<agent_code>", ...)` tags the LLM's frames with a
  synthetic filename; walk `exc.__traceback__` (via `traceback` module) and keep
  only frames whose filename matches, drop the rest.
- **Two destinations, two audiences:** trimmed error → back to LLM as Observation;
  **full** formatted traceback → `stderr.log` on disk (subject p.28) for MY
  debugging.

### final_answer as a raising signal
- Not a normal function (exec'd code isn't in a function → nothing to return to,
  and code after the call would keep running).
- `final_answer(x)` does `raise FinalAnswer(x)` (custom Exception carrying the
  value). The `raise` unwinds exec immediately = the "STOP, we got the result".
- It's a sandbox builtin, always present, NOT an MCP tool.

### Exception handling — exactly two clauses
```
try:
    exec(code_obj, namespace)
except FinalAnswer as fa:   # the control signal → stop, take fa's value
    ...
except Exception as e:      # the LLM's normal errors → feedback, loop continues
    ...
# KeyboardInterrupt / SystemExit: NO clause → they propagate untouched
```
- Python matches except clauses top-to-bottom, first match wins.
- KeyboardInterrupt/SystemExit inherit from `BaseException`, NOT `Exception`, so
  `except Exception` doesn't see them → they propagate by omission (subject p.14
  requires this). Do NOT add `except BaseException` here — it would swallow them.
- If a `try/finally` or broad catch is ever needed for cleanup (close MCP client,
  kill child, flush logs — esp. SWE-bench Docker cleanup on SIGTERM, p.26):
  catch, clean up, then bare `raise` to re-raise. Swallowing is the only sin.

### What the child sends back to the parent (the "result" crossing the pipe)
Tracebacks/exceptions can't be pickled → they don't cross a process boundary.
So the child formats everything while the frames are alive and sends serializable
data up:
- `stdout` (str)
- `error` (trimmed str for the LLM, empty if none)
- `final_answer` (was it called? the value) — the control signal that ends the loop
- (full traceback → written to stderr.log, by whoever owns the log)
This list IS the result data structure passed across the pipe.

## Open questions

- With stdlib only, can we fully achieve "nothing dangerous to reach," or do we
  settle for layered: tight import allowlist + path allowlist + separate process
  + memory/timeout?
- Where exactly does the path check live so raw `open()` (not just our tool
  wrappers) is constrained? If enforcement is only in our tool functions, escaped
  code just doesn't call them.
- How does `exam_sandbox.sh` probe each restriction (import/builtin/network/path/
  timeout/memory/MCP)? Design each defense against its likely test.
