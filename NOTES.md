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

## PROVEN THREAT: in-process restriction is not a wall

Tested in a scratch sandbox with `namespace["__builtins__"] = {'print': print}`:
- `().__class__.__bases__[0].__subclasses__()` returns the full loaded class graph
  WITHOUT using any builtin (literal + attribute access only). Restricting builtins
  does not stop it.
- A class appears in that list only if its module is already imported (e.g.
  `os._wrap_close` present ⇒ `os` is loaded). You reach the class OBJECT by index
  into the list — you never type the name `os`, so the import allowlist (which
  blocks the NAME) doesn't help.
- Pivot: any Python-defined method has `.__globals__` = its module's namespace,
  which contains the REAL full `__builtins__` (incl. `__import__`) AND, for `os`,
  `os.environ`. So escaped code reaches the real `__import__` and the process's
  environment variables — including API keys if they're present.

Conclusion: NO in-process scheme fully contains adversarial code, because the real
builtins are reachable from any function object in any loaded module and can't be
removed without breaking Python. In-process layers (builtins allowlist + import
allowlist + import hygiene) are DEFENSE IN DEPTH — they stop naive/honest code and
shrink the reachable graph — but the LOAD-BEARING WALL is the OS boundary.

### Mitigations (defense in depth)
1. Run LLM code in a CHILD PROCESS with a FRESH interpreter (small class graph).
2. SCRUB THE ENVIRONMENT of the child — child processes inherit the parent env BY
   DEFAULT, so this is an ACTIVE step (explicit `env=`), not automatic. API keys
   live only in the parent/orchestrator and are NEVER passed to the child. Then
   even a full escape to `os.environ` finds nothing.
3. OS-enforced no network ⇒ even a read secret can't be exfiltrated.
4. Filesystem allowlist (`/testbed`, `/tmp/agent`) enforced at OS level.
5. Timeout (SIGTERM→SIGKILL) + memory cap.
Assume the in-process escape SUCCEEDS; design so it lands on nothing.

## DECISION: subprocess architecture

Chosen: `subprocess` with a fresh `python -m <sandbox_child>` child.
Rationale (articulated): explicit `env=` control, always-fresh memory (no inherited
modules/env), and only flat JSON-serializable data needs to cross (code in, result
out) so auto-pickling (multiprocessing) buys nothing. (If multiprocessing were used
instead, it would need the `spawn` start method, not `fork`, to avoid copying the
parent's memory/env.)

- Child is spawned ONCE, BEFORE the parent loop (not per block — per-block children
  are amnesiac, they lose the namespace).
- Parent (orchestrator): holds API keys + the `while True` loop. read input → send
  code string → recv result → display. NEVER execs LLM code.
- Child (sandbox): owns the persistent `namespace` (because it's the one calling
  `exec`, the namespace lives in its memory). Own loop: recv code → exec into the
  same namespace → capture stdout/errors/final_answer → send JSON result. Writes
  its own `stderr.log` (full traceback lives only here as live frames).
- Only flat JSON crosses the pipe. Nothing live (tracebacks, objects) crosses —
  the child converts everything to strings first (`traceback.format_exc` /
  `format_exception`, trimmed to `<agent_code>` frames for the LLM).

### Result object (child → parent, JSON)
- `status` — ok | final_answer | error | timeout  (the parent's routing key)
- `stdout` — captured print output
- `final_answer` — the value, when status == final_answer (THE control signal to
  stop the loop; not just "a result")
- `error` — trimmed traceback string for the LLM (when status == error)
(full traceback is NOT sent — child writes it to stderr.log; child must be told the
 log path at spawn, via arg or scrubbed env.)

### Gotchas to handle (text-stream protocol)
- MESSAGE FRAMING: stdin/stdout is a byte stream, no message boundaries. LLM code
  contains newlines → need framing (one JSON-per-line with code as an escaped JSON
  string, or length-prefix). Otherwise messages glue/split.
- STDOUT COLLISION: child uses stdout for BOTH the JSON protocol AND the LLM's
  prints. Must capture LLM stdout (redirect_stdout/StringIO) into the JSON result
  and never let it reach the protocol stdout.

## Open questions

- With stdlib only, can we fully achieve "nothing dangerous to reach," or do we
  settle for layered: tight import allowlist + path allowlist + separate process
  + memory/timeout?
- Where exactly does the path check live so raw `open()` (not just our tool
  wrappers) is constrained? If enforcement is only in our tool functions, escaped
  code just doesn't call them.
- How does `exam_sandbox.sh` probe each restriction (import/builtin/network/path/
  timeout/memory/MCP)? Design each defense against its likely test.
- KILLABILITY on a long-lived child: block N is `while True: pass`. Can't "just not
  reuse the child" (need it for block N+1 + its namespace). Two directions:
  (a) interrupt INSIDE the child (timer/alarm) — keeps namespace, trickier;
  (b) parent watches the clock and KILLS the child on no-answer — simple, but loses
      the namespace (restart child fresh). Is namespace loss on timeout acceptable?
- OS filesystem enforcement with stdlib only (MBPP, no Docker): chroot needs root;
  what actually enforces the path allowlist so raw `open()` (not just our wrappers)
  is constrained? (resource limits, chdir, seccomp-via-? , or accept wrapper-level
  checks + rely on scrubbed env + no-network as the real containment?)
