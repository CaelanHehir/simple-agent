# Item 9: MCP probe (step-by-step)

Goal: connect to the MBPP MCP server by hand and **look at the raw objects** the SDK
returns, before designing the real client (item 10) and the tool wrappers (items 11–12).

Throwaway code: one file, `scratch/mcp_probe.py`, no classes, no error handling.
Run it with `uv run python scratch/mcp_probe.py [stdio|http]`.

---

## What you want to learn
1. What `list_tools()` gives you, especially each tool's **parameter schema**.
2. What a raw `CallToolResult` looks like when the code passes, fails, or crashes.
3. Whether stdio and HTTP behave the same once connected.

---

## Step 0: predict first (write the answers down before running anything)
- [ ] **P1.** Failing tests: is `is_error` `True` or `False`?
      (Hint: read what `run_tests` returns in `src/mcp_server/tools/exec_tools_mbpp.py`.)
- [ ] **P2.** Where does `run_tests`' JSON string show up: `content`,
      `structured_content`, or both?
- [ ] **P3.** Unknown tool name: Python exception, or a result with `is_error=True`?
- [ ] **P4.** Over stdio, where do the server's own `print`s / logs go?
      (Hint: what is the server's stdout already used for?)

---

## Step 1: file skeleton
- [ ] Create `scratch/mcp_probe.py` with four pieces:

```
async def probe(session)   ← the experiment itself, works for any transport
async def run_stdio()      ← opens a stdio connection, calls probe()
async def run_http(url)    ← opens an HTTP connection, calls probe()
main                       ← asyncio.run(...) on one of them, picked from sys.argv
```

Why `probe` is separate: both transports run **exactly** the same tests (same idea as
"core vs callers" in `docs/sandbox/DECISIONS.md`).

---

## Step 2: connect over stdio (`run_stdio`)
Three layers nested with `async with`, outermost first:

- [ ] **`StdioServerParameters(command=..., args=[...])`**: how to start the server.
      - `command` = `sys.executable`
      - `args` = path to `mcp_tools_mbpp.py` **plus `"stdio"`** (their server crashes
        without a transport argument; this is a bug to report to the team, see below).
- [ ] **`stdio_client(params)`**: starts the process and yields `(read, write)` streams.
- [ ] **`ClientSession(read, write)`**: the MCP session on those streams.
      - first `await session.initialize()` (the handshake),
      - then `await probe(session)`.

Imports: `mcp` (`ClientSession`, `StdioServerParameters`) and `mcp.client.stdio`
(`stdio_client`).
Stuck on the nesting? Look at `src/mcp_server/example_client.py:112-140`.

- [ ] Checkpoint: with `probe` doing just `print("connected")`, does it run and exit
      cleanly?

---

## Step 3: discover the tools (`probe`, part A)
- [ ] `await session.list_tools()` returns an object; the list is in `.tools`.
- [ ] For each tool, print `name`, `description`, and **`input_schema`**
      (this SDK version uses snake_case `input_schema`, not the spec's `inputSchema`).
- [ ] Look for:
      - where the parameter names and types are;
      - which ones are in `required`;
      - how `list[str]` is described.

---

## Step 4: call the tool (`probe`, part B)
Use `await session.call_tool(name, arguments)`, where `arguments` is a **dict** keyed by
the parameter names you found in step 3.

- [ ] Case 1, **passes**: a correct `add(a, b)` + 2 asserts that pass.
- [ ] Case 2, **fails**: a wrong `add` + the same asserts.
- [ ] Case 3, **crashes**: code that raises at definition (`1/0`) or a syntax error.
- [ ] Case 4 (optional): an unknown tool name; then a wrong argument name.
      Exception or result?

For each call print:
- [ ] `type(result)` (`call_tool` is annotated to return a union: check what you
      actually get);
- [ ] `repr(result)` (the whole thing);
- [ ] then separately: `content`, `structured_content`, `is_error`, and the type of each
      block inside `content`.

---

## Step 5: same thing over HTTP (`run_http`)
- [ ] **Terminal 1:** start the server:
      `uv run python mcp_tools_mbpp.py streamable-http`
      It should listen on `http://127.0.0.1:8000/mcp` (check its startup log).
- [ ] **Terminal 2:** `uv run python scratch/mcp_probe.py http`
- [ ] Same structure as stdio, with **`streamable_http_client(url)`**
      (`mcp.client.streamable_http`) instead of `stdio_client`.
      Check what it yields **before** unpacking it: still exactly `(read, write)`?
- [ ] Compare: is `probe()`'s output identical to the stdio run?

---

## Step 6: wrap up
- [ ] Check your 4 predictions: which were right, which were wrong, and why.
- [ ] Answer: **which field should the item 11 wrapper read, and when should it raise?**
- [ ] Bring the results to Claude so they go into `docs/sandbox/`.

## Done when
- both transports run `probe()` and print the same thing;
- the question in step 6 has an answer;
- the 4 predictions are checked.

---

## Side notes (not part of the probe)
- **Tell the team:** the subject launches `python mcp_tools_mbpp.py` **with no
  argument**, and their `main()` raises `McpError` without one → it should default to
  stdio.
- **Their `McpClient`** opens a new session (and, over stdio, a new server process)
  on **every** call, takes only `"mbpp"`/`"swebench"`, has a hardcoded HTTP URL, and
  returns `structured_content`. It's a reference for using the SDK, not our client.
- **Next (item 10), option A chosen:** one long-running async function in its own
  thread + event loop holds the `async with` and serves requests; sentinel to stop.
  The anyio task groups in the SDK must be closed by the task that opened them.
  Open questions: how does `__init__` learn that startup failed? Does "one tool call at
  a time" simplify the request/reply channel?
