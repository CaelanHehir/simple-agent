# Concepts learned (bturro)

What the sandbox work taught, by topic. Facts about Python, the OS and the tools, not
design choices (those are in `DECISIONS.md`).

## Execution core
- `exec(code, namespace)` with **one dict passed as globals** (so comprehensions and
  closures resolve); reusing the same dict makes variables persist.
- `eval` takes an expression and returns its value; `exec` takes statements and returns
  `None` (`x = 5` is a statement → `eval` rejects it).
- The last traceback line is `module.QualName: msg`, except when `__module__` is
  `"builtins"` or `"__main__"` (then just `QualName`). `__module__` is a plain class
  attribute: setting it in the class body changes how the class is named everywhere.
- `compile` modes: `"single"` echoes expressions (human REPL), `"exec"` doesn't (agent
  blocks: `().__class__` as a bare expression shows nothing, wrap it in `print`).
  `codeop.compile_command` only answers "is the input complete?"; `compile(source,
  "<sandbox>", "exec")` produces the code that runs and gives a known filename for frame
  filtering.
- `"single"` side effect: `sys.displayhook` writes `_` to the **real** `builtins` (host
  state).
- Pseudo-filenames like `"<sandbox>"` have no source on disk: tracebacks show line
  numbers but not code.
- Traceback to string: `"".join(traceback.format_exception(e))` (3.10 single-arg form).
  `format_exception_only` = the error line without the frame chain. Compile-time
  `SyntaxError` has no frames; runtime errors carry the full stack.
- Tracebacks can't be pickled or cross a process boundary → format to strings in the
  child.
- Closures: `nonlocal` is only needed to **rebind** an outer name; mutating an outer
  object (`storage["answer"] = x`) doesn't need it.
- **Swallowing vs handling:** an inner layer catching an exception it doesn't own is
  swallowing (forbidden for `KeyboardInterrupt`); the top-level handler owns that
  decision. `except Exception` lets `KeyboardInterrupt` / `SystemExit` through (they
  inherit from `BaseException`). Subject p. 14: they must not be *silently caught* and
  must *reach the loop* → catch / clean up / bare `raise` is handling; returning a normal
  result instead is swallowing.
- **Mutable default:** a default value is evaluated once, at `def` time → `x: dict = {}`
  is shared by every call. Default to `None`, build (or copy) inside.
- Exception text: `str(e)` = the args only (`KeyError` → `'x'`, `ValueError()` → `""`)
  → `f"{type(e).__name__}: {e}"`, same as `format_exception_only`.
- **Catch only where you can act.** A layer that can't do anything useful about an
  exception (e.g. `Channel` on a `ValidationError`) lets it propagate to the caller that
  has the context.
- A **caught** exception prints nothing. stderr only gets written by an *uncaught*
  exception (`sys.excepthook`), explicit `file=sys.stderr`, `warnings`, or unconfigured
  `logging`.
- Bare `raise` re-raises the exception being handled; `raise KeyboardInterrupt` makes a
  new one, chained "during handling of…". After a nested `except` ends, a bare `raise` in
  the outer handler re-raises the **outer** exception.

## Why in-process restriction isn't a wall
- Even with an empty `__builtins__`, code can write literals (`()`, `""`) and walk the
  object model: `().__class__.__bases__[0].__subclasses__()` reaches every loaded class,
  without any builtin or import. A class is in that list only if its module is already
  loaded; it's reached by index, so the import allowlist (which blocks *names*) doesn't
  help. These dunders are part of the object model: they can't be deleted.
- Pivot: any Python function has `.__globals__` = its module's namespace, which holds the
  **real** `__builtins__` (with `__import__`) and, for `os`, `os.environ` (API keys).
  Proved in our code, and again through the child (`SystemExit` isn't a builtin, but
  it's reachable via `BaseException.__subclasses__()`).
- Any timeout implemented by raising inside the code can be caught
  (`except BaseException`, `finally: while True`) → the hard limit must come from
  outside.
- **Isolation levels:** a thread shares memory and can't be killed cleanly; a process
  gives killability and a memory/crash firewall, but runs as the same user with the same
  filesystem view (`open("~/.ssh/id_rsa")` still works); a container/chroot/namespace is
  "a process with nothing dangerous to reach".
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

## Config (Pydantic)
- Lax by default: unknown keys ignored, types coerced. `extra="forbid"` + `strict=True`
  fix both.
- **Fail closed:** an invalid config must not fall back to defaults (whole or per field):
  defaults may be more permissive than what was meant.
- Three distinct load errors: `OSError` (file), `JSONDecodeError` (syntax),
  `ValidationError` (content; `.errors()` lists all of them).
- `model_validate_json` parses the **text** it's given; it never opens a path
  (`'sandbox_template.json'` → `json_invalid`).
- `/testbed` and `/tmp/agent` are absolute paths. `/testbed` comes from the SWE-bench
  container; macOS root is read-only, so local tests use a config with local dirs.

## Imports
- **`__import__` arguments:**

  | Statement | `name` | `fromlist` | `level` |
  |---|---|---|---|
  | `import os` | `"os"` | `None` | 0 |
  | `import os.path` | `"os.path"` | `None` | 0 |
  | `from os import path` | `"os"` | `('path',)` | 0 |
  | `from . import x` | `""` | `('x',)` | 1 |

- **Return value:** with no `fromlist`, `__import__("os.path")` returns the top-level
  `os` (that's how `import os.path` binds `os`) → allowing a submodule gives access to its
  parent. With a `fromlist`, it returns the named module itself.
  `importlib.import_module(name)` always returns the named module.
- **`__import__` binds nothing.** The caller's bytecode binds names after it returns, so
  raising inside `safe_import` leaves the namespace untouched.
- **Each module has its own globals/`__builtins__`:** a module's internal imports use the
  real `__import__`, so `safe_import` only sees imports written by the LLM.
- `import x` checks `sys.modules` first: a `sys.meta_path` finder only sees imports that
  **load** a module. A checking `__import__` sees every import statement, cached or not.
- **`sys.meta_path` finders:** asked in order, first spec wins → insert at index 0.
  Insert an **instance**, not the class (otherwise `self` shifts the arguments).
- **`find_spec(name)`** asks "where would `import name` come from?" without running the
  module. Returns a `ModuleSpec` or `None`.
  - `.origin` = *where* it loads from (path, `"built-in"`, `"frozen"`), not *what* it is.
  - `.submodule_search_locations` is not `None` only for **packages**; it becomes the
    module's `__path__`.
  - For `"a.b"` it imports `a` and searches `a.__path__`. If `a` isn't a package
    (`math.sqrt`) → raises `ModuleNotFoundError`; if `a` is a package and `b` doesn't
    exist → `None`.
- **Importing a submodule sets it as an attribute on its parent** (`email.charset`). A
  check done *after* the real import is too late: a rejected submodule stays reachable
  through the parent.
- **`from pkg import *`** is expanded *inside* the real `__import__` from `__all__` (or
  every public name), with its own internal import function → never seen by
  `safe_import`. `from email import *` bound `email.charset` unchecked.
- **Modules as attributes:** `typing.sys`, `random._os`, `collections._sys`. Allowing a
  module means trusting everything it exposes.
- Relative imports need a package; `python file.py` runs as `__main__` with none.
- `import not` is a `SyntaxError` (keyword): rejected at compile time.

## Processes and signals
- `subprocess` = any program, byte streams, explicit `env=`. `multiprocessing` = a Python
  function with `Pipe`/`Queue`; `fork` copies the parent's memory (keys!), `spawn` starts
  fresh; defaults differ macOS/Linux on 3.10.
- **pickle stores functions by reference** (module + name): a function defined by `exec`
  can't be pickled → state can't be shipped between processes.
- **`Popen` lessons (`src/sandbox/test.py`):**
  - `poll()` = `None` while running; negative = killed by that signal (`-15`
    `SIGTERM`/`terminate()`, `-9` `SIGKILL`/`kill()`).
  - A child with `SIGTERM` → `SIG_IGN` survives `terminate()`; only `kill()` stops it.
  - `wait(timeout=...)` raising `TimeoutExpired` only means the parent stopped waiting:
    the child keeps running. A parent that exits doesn't kill its child → orphans at 100%
    CPU. Always stop + reap in a `finally`.
  - Dead but un-`wait()`ed child = **zombie** → reap before respawning. `wait()` on an
    already reaped child returns the stored exit code.
  - `Popen("python -c ...")` as one string = one program name → `FileNotFoundError`;
    pass a list. Use `sys.executable`, not `"python"` (PATH lookup). No `shell=True`.
  - If `Popen` raises, `proc` is never bound (names are bound after the call returns).
- **`communicate(input=...)`** writes, **closes stdin** (= EOF for the child), waits for
  exit, collects output. One-shot → fine for one process per execution, useless for a
  persistent child.
- **Dead child vs silent child:** when a process dies, the OS closes all its fds → the
  parent's `readline()` returns `""` (EOF) at once and its next write fails. Only a child
  that is **alive but silent** (`while True`) makes `readline()` block forever (→ hard
  timeout).
- **Python's default SIGINT handler** raises `KeyboardInterrupt` at the next check point.
  Uncaught → traceback, then (3.8+) the process re-kills itself with SIGINT → exit code
  `-2`. `signal.signal(SIGINT, ...)` replaces it for the whole process.
- **Ctrl-C** sends `SIGINT` to the whole **foreground process group**. `Popen` children
  join the parent's group by default → parent *and* child get it.
  `start_new_session=True` → own group: the parent decides (`send_signal`; `terminate()` /
  `kill()` = `send_signal(SIGTERM / SIGKILL)`). A child of a SIGKILLed parent isn't killed
  with it, but exits on EOF once the pipe closes.
- **Two processes, one terminal:** an inherited stderr mixes the child's traceback with
  the REPL's prompt → a prompt buried mid-traceback looks like a hang.
- **Drain:** one request ⇒ exactly one reply; a reply left unread is read by the next step
  (off by one forever) → read it and drop it before leaving.
- **Testing a REPL in a pty:** the harness must keep reading the master, like a real
  terminal; otherwise typed-ahead input isn't processed in time and signals land at the
  wrong moment (false "desync").

## Memory limits (`resource`, `/proc`)
- **`RLIMIT_AS`** caps virtual address space: past it `mmap` / `brk` fail → `malloc`
  returns NULL → catchable `MemoryError` (not a kill). `RLIMIT_RSS` is ignored by modern
  Linux; macOS barely enforces any of them.
- **Soft vs hard:** the kernel enforces the soft one; any process can move soft up to
  hard; lowering hard is one-way (unprivileged). Limits are per process, inherited by
  `fork` / `exec`. A liftable limit is liftable by any code in the process.
- **`/proc/self/status`**: virtual text file generated by the Linux kernel; `VmSize:` =
  total virtual size, in **KiB** (kernel "kB" = 1024 B). Same number in `/proc/self/statm`
  (pages). No stdlib API for it (`getrusage` = peak RSS). `setrlimit` takes bytes.
- Child baseline measured (Linux / Docker, 2026-11-05): **35,148 KiB** (~34 MiB virtual).
- A `MemoryError` resets nothing: the limit stays; a single refused big block frees
  nothing because nothing was allocated, but many small ones fill memory up to the limit.
- Failed module body → `importlib` drops it from `sys.modules` (next import retries);
  submodules already loaded stay.

## Timers and signal handlers
- A signal handler is a normal call inserted between two bytecodes; when it returns, the
  code resumes. It can raise: that unwinds out of `exec`, the child survives, and the
  namespace keeps the step's partial changes (no rollback).
- Limits: catchable by the code; long C-level ops (`10 ** 10 ** 8`) never yield; handlers
  only run in the main thread. `SIGKILL` can't be caught.
- No signal turned into a Python exception can stop code that catches everything
  (`while True: try: ... except BaseException: pass`) → the hard kill is required.
- `setitimer` without `interval` fires **once**; it returns the remaining time
  (pause/resume); re-arming with `0` **disables** it. Without a `SIGALRM` handler, the
  default action **terminates the process**.
- Don't use `KeyboardInterrupt` for the timeout (must propagate, must be distinguishable
  from Ctrl-C) → custom exception.
- **Disarm placement:** in the `try` → skipped on error paths (alarm still armed, fires
  while idle → child dies); in a lone `finally` → a late alarm raised there escapes
  uncaught. Nested `try` (inner `try/finally` disarms, outer `try` catches) gets both.
- **Pending signals aren't checked before `SETUP_FINALLY` (CPython 3.10)**, so an async
  exception can't land between entering a `try` and its body. `while True:` whose body
  *starts* with `try` jumps straight back to `SETUP_FINALLY` (seen with `dis`) → no
  Python-level handler ever runs (soft alarm, `SIGTERM` handler) → hard kill. Any call or
  backward jump in the body is a check point (`try: len('a')` → `HALTED`). Proof that the
  hard timer is needed even for innocent code.
- **A timeout can be masked:** any exception raised *while* the timeout unwinds (a
  `finally` that raises, `except BaseException` with an undefined name → `NameError`)
  replaces it. The timeout is still on `__context__`, but the LLM controls that chain →
  **ask the alarm, not the exception**: the raise stops the code, a flag set by our
  handler says what happened. `signal.signal` takes any `(signum, frame)` callable, so a
  bound method works.
- **Dying from a handler:** `sys.exit` raises `SystemExit` into the interrupted frame (the
  LLM's code can catch it). `signal(SIG_DFL)` + `os.kill(self)` = killed by the kernel,
  uncatchable, exit code `-signum`; `os._exit` = no exception, no `finally`, no `atexit`.
  Swallowing `BaseException` just before dying is fine: the rule is about hiding
  interrupts from whoever must react, and letting one escape would skip the death.
- **`time.monotonic()` is a clock you read, not a stopwatch you start:** only the
  difference of two readings means something. Unlike wall time, it never jumps back.
- **Pausing a `threading.Timer`:** no pause, no time left → stop it (`cancel` + `join`)
  and start a new one. Store the **deadline** (pause = `deadline - now`, resume = `now +
  left`). `cancel()` alone isn't enough: a callback already running finishes; `join()`
  waits for it → after both, the flag is final.

## Streams and encoding
- **fd table:** 0 = stdin, 1 = stdout, 2 = stderr. With `stdin=PIPE, stdout=PIPE`, the
  child's fd 0/1 are pipe ends; run by hand, they're the terminal.
- `sys.stdin` / `sys.stdout` are **already-open** file objects. `open()` takes a path or
  an int fd, not a file object. A `with` block **closes** what it opened: closing fd 0
  can't be undone → use their methods directly.
- `read()` = until EOF (blocks forever on an open pipe); `readline()` = one line, `""`
  only at EOF → the right call for newline framing.
- **Flushing is the writer's job.** `write` only fills a buffer; `flush` writes into the
  pipe. No reader left → `EPIPE` → `BrokenPipeError` at `flush`, not at `write`.
- **Names vs objects:** `redirect_stdout` only rebinds the *name* `sys.stdout` (fd 1
  untouched); `print` looks the name up at call time. A reference saved **before** any
  exec keeps pointing at the pipe. Anything writing to fd 1 directly (`sys.__stdout__`,
  `os.write(1, ...)`, subprocesses) bypasses the redirect.
- **Framing:** `model_dump_json()` / `json.dumps` with no `indent` is always one line;
  newlines inside strings are escaped → NDJSON is safe. `indent=` breaks it.
- **Encoding is where strings fail.** A `str` can hold a lone surrogate (`"\ud800"`); only
  **encoding to UTF-8** raises. Source code contains the 6-character *escape* (safe);
  exec creates the real surrogate → the child's risk is on the way **out**. Pydantic's
  `validate_json` rejects a lone `\ud800`; Python's `json` *accepts* it → an LLM API
  response could carry one into the parent.
- **Error handlers:** `"replace"` → `?` (loses information); `"backslashreplace"` →
  `\ud800` (exact, one-way: 6 plain characters, never turned back into the surrogate);
  `"surrogatepass"` → invalid UTF-8 bytes (moves the problem).
- **A crash between a request and its reply desyncs the pipe** (seen in 2c): the parent
  raised before sending a `ToolResult`, the child kept waiting, and read the *next*
  `Code` as its tool result (`ValidationError: missing`). Every request must get exactly
  one reply, or the child must be reset.
- A surrogate escaped by `backslashreplace` in *source* code comes back to life inside a
  string literal (`"\ud800"` is an escape again) and is a `SyntaxError` outside one.

## Typing and Pydantic adapters
- Stream hint = **`typing.TextIO`** (`io` has no `TextIO`). Runtime class
  `io.TextIOWrapper`; `io.StringIO` also satisfies it (handy for tests).
- **Generics:** `TypeAdapter[Code]` = "an adapter that validates into `Code`". A
  `TypeVar` links a parameter to the return type (`receive(expected: TypeAdapter[T]) -> T
  | None`). Static only.
- **`TypeAdapter`** gives validation methods to *any* type, unions included.
  `validate_json` = parse + validate; surrounding whitespace is ignored. Build each one
  **once** at module level (costly, immutable).
- **Discriminated union:** `Annotated[Union[A, B], Field(discriminator="type")]` →
  Pydantic reads `type` first and validates against that model only.
- **Naming:** a type alias is a type → `CapWords` (`ParentIncoming`); module-level
  adapter instances are constants → `UPPER_SNAKE` (`CODE_ADAPTER`).

## Calls and arguments
- **`A if c else B` binds looser than `+`:** `"x" + "s" if n > 1 else ""` is
  `("x" + "s") if n > 1 else ""` → parenthesize the conditional.
- Python's bad-call wording (3.10): `takes N positional argument(s) but M was/were given`
  (`takes from X to Y` with defaults), `got an unexpected keyword argument 'x'`, `got
  multiple values for argument 'a'` (checked before the count), `missing N required
  positional argument(s): 'a'` / `'a' and 'b'` / `'a', 'b', and 'c'` (parameter order).
- **Late binding:** a closure looks a variable up when *called*, not when created →
  `[f() for f in [lambda: i for i in range(3)]]` = `[2, 2, 2]`. A factory call gives
  each function its own scope (`lambda i=i:` also works but adds a parameter).
- `__qualname__` = path from the module (`C._echo`, `make.<locals>.wrapper`); shown by
  `repr` and Python's own bad-call errors. Traceback frames use `co_name`, which neither
  attribute changes.
- `*args: T` / `**kwargs: T` type each *element* (`args` is `tuple[T, ...]`, `kwargs`
  `dict[str, T]`); `Callable[..., str]` = any arguments.
- **MCP tool:** `name`, `description`?, `inputSchema` (JSON Schema: `properties` in
  signature order, `required`?, per-property `type`, `items`, `default`, generated
  `title`), `outputSchema`?. The SDK object spells it `input_schema` (`mcp` 2.3.0,
  snake_case fields; the wire JSON is camelCase). A default of `inf`
  is not valid JSON (`read_file.end_line`).
- **Bound method:** `self.f` = function + instance, nothing runs; `self.x` inside is
  looked up at **call** time → attributes must exist before the first call, not before
  binding.
- **Name lookup:** locals → globals → builtins. `final_answer = 3` adds a global that
  *shadows* the builtin (the builtin is untouched, `del` restores it); the namespace
  persists, so it stays broken in later steps. Built-in C functions expose the real
  `builtins` module as `print.__self__`.
- **Identifiers:** `str.isidentifier()` checks characters only (`"class"` → `True`);
  `keyword.kwlist` = hard keywords, `keyword.softkwlist` = `match`, `case`, `_` (valid
  names).
- **Exception translation:** catch a low-level error where it happens and re-raise your
  own type: `raise MyError("context") from e` keeps the original as `__cause__` (shown
  in the traceback). `Popen` failures are all `OSError` subclasses (`BlockingIOError`
  EAGAIN, ENOMEM, E2BIG, `FileNotFoundError`).
- **Zombie:** a finished child stays in the process table until its parent reads its
  exit status (`wait()`); `kill()` on an already-dead child is harmless in `subprocess`.
- **Callback:** a function passed *uncalled* (`key=by_length`, no `()`); the receiver
  calls it when it needs to. `json.dumps(default=f)` calls `f(obj)` on each object it
  can't encode, at any depth: a return value is encoded instead, a raise propagates.
- **`json.dumps`:** `allow_nan=True` (default) writes `NaN` / `Infinity` (not valid JSON;
  Pydantic sends `null`) → `allow_nan=False` raises `ValueError`; a cycle →
  `ValueError("Circular reference detected")`. JSON has no tuples and only `str` keys:
  `(1, 2)` → `[1, 2]`, `{1: "a"}` → `{"1": "a"}`, and Pydantic validation converts back
  (`dict[int, str]`). The "when serializing list item 0" lines are exception **notes**
  (`__notes__`, PEP 678), added by `json` only from 3.14 and not in `str(e)` → test on
  the project's Python (`uv run python`).
- **Null object pattern:** instead of `X | None` + checks at every use, store a default
  object with the same interface that does nothing or raises.
- A function has no clean "my own name": `sys._getframe().f_code.co_name` is the *code*
  name (shared by every function a factory builds); a name that is data goes in a
  variable.

## Async and the MCP SDK
- Why async: programs that mostly **wait** (network, pipes) can wait on several things in
  one thread.
- `async def f()`: calling `f()` returns a coroutine (paused work), it doesn't run it.
  `await f()` runs it; only allowed inside `async def`. Missing `await` → a `<coroutine
  object>` + "never awaited" warning.
- `asyncio.run(main())`: the entry point from normal code into async code. It creates a
  loop, runs it, then **destroys** it: anything opened on that loop (a session) dies with
  it.
- `async with`: a `with` whose setup/cleanup can wait. Opening and closing are tied to
  **one block**, inside one function.
- `@asynccontextmanager`: code before `yield` = setup, after `yield` = cleanup (runs when
  the caller's `async with` ends).
- `contextlib.AsyncExitStack`: enter context managers by hand, close them all later
  (`aclose()`).
- **anyio task groups** (used by the MCP SDK) must be exited by the **same task** that
  entered them, or `RuntimeError: Attempted to exit cancel scope in a different task`.
  Classic trap (our HTTP `close()` bug): `asyncio.wait_for(coro)` on 3.10 runs `coro`
  **in a new task**, so `wait_for(stack.enter_async_context(...))` enters the scope in
  a throwaway task and the later `aclose()` exits it from another. Put the timeout on
  a call that opens nothing lasting (`initialize()`), not on entering a context.
- `asyncio.Queue` is not thread-safe: feed it from another thread with
  `loop.call_soon_threadsafe`; `asyncio.run_coroutine_threadsafe` submits work to a loop
  running in another thread.
- `CallToolResult` from the team's server (probed): a `list[str]` return → one
  `TextContent` per item; `None` → empty `content`; a tool that raises → `is_error=True`
  + one generic text "Error executing tool X" (cause hidden by the server). Why: the
  SDK server passes the message only for its own `ToolError`
  (`mcp.server.mcpserver.exceptions`); any other exception = a crash, logged on the
  server's stderr only.
- **MCP SDK 2.x** (2.3.0), not 1.x: `MCPServer` (not `FastMCP`), snake_case fields
  (`Tool.input_schema`, `CallToolResult.is_error` / `.content` / `.structured_content`),
  `streamable_http_client`. Unchanged: `StdioServerParameters`, `stdio_client`,
  `ClientSession`, `initialize()` / `list_tools()` / `call_tool()`.

## Loops and exceptions
- A `for` loop has no scope: the variable keeps its last value after the loop and in an
  `except`; unbound if the exception came before the first item (`UnboundLocalError`);
  the *previous* item if the iteration itself raised. Comprehension variables don't leak.
- `for ... else`: `else` runs only if the loop ended without `break` ("not found").
- Keep `try` around the one line that raises the caught type, or the `except` catches
  your own `raise` too. `int()`: `ValueError` on a bad string (whitespace, `_`, sign OK),
  `TypeError` on a non-string / non-number.

## Packaging
- Hatch `packages = ["src/x"]` installs the folder as top-level `x` (`src/` dropped);
  `packages = ["src"]` installs `src` itself. The **installed name** is what entry
  points, imports and `-m` targets must use, not the folder layout.
- `from src.x import ...` without installing works only because the cwd is on
  `sys.path`. The child runs with `env={}`, so it relies on the editable install.
- Editable install = a `.pth` file in `site-packages` adding a dir to `sys.path`; with
  `packages = ["src"]` that dir is the repo root (root files become importable too).
  Changing `pyproject.toml` needs `uv sync` to rebuild it.
- **`uv run sandbox` needs all three sections** (tested): `[project.scripts]` = *what*
  command to make; `[build-system]` = *who* installs the project (without it uv treats
  it as non-packaged: deps only, no command → "Failed to spawn"); hatch `packages` =
  *what* gets installed (default: a package named after the project, `simple_agent/` or
  `src/simple_agent/`; neither exists → "Unable to determine which files to ship").
- `dotenv` on PyPI is only a shim over `python-dotenv` (same `import dotenv`).

## Git
- `git branch` = local only; `git branch -a` = local + `remotes/origin/...`. `git fetch`
  first, or the remote list is stale.
- Read without switching: `git show origin/<branch>:<path>`; list files: `git ls-tree -r
  --name-only origin/<branch>`.
- Preview a merge: `git merge-base A B`, then `git diff --stat <base> A` / `<base> B`;
  files in both lists are where conflicts can happen.
