# Design note: where the SWE-bench tools act (`/testbed`)

Status: proposal for the team (bturro → chehir). 2026-11-04.

## Problem
The SWE-bench tools (`read_file`, `edit_file`, `list_files`, `search_*`,
`find_references`, `run_command`, `run_tests`, `get_patch`) call `open()`, `glob` and
`subprocess` directly on the host, with the path exactly as received.

- **`exam_sandbox.sh`, test 7:** the repository is a host folder; the script exports
  `TESTBED_PATH=exams/sandbox_tests/testbed`, and the test calls the tools with
  `/testbed/...` paths (`list_files(directory="/testbed")`,
  `read_file(filepath="/testbed/utils.py")`, `run_command(workdir="/testbed")`).
  `/testbed` doesn't exist on the host → every call fails. `TESTBED_PATH` does reach
  the server (checked), but is only used as a default `workdir` when none is given.
- **`exam_swebench.sh`, real run:** the task gives a `docker_image`; the repository
  is at `/testbed` **inside a container our agent starts** (the script checks we
  remove it after). Host `open()` / `subprocess` can't reach it at all.

The LLM, the prompts and the tests all speak in `/testbed/...`. That path is the
contract; *where it really is* changes between the two runs.

## Proposal: one environment layer under the tools
The tools never touch the filesystem or `subprocess` directly. They call a small
interface; where `/testbed` lives is decided **once, at server startup**.

**Interface** (names to agree on), every path in the LLM's view (`/testbed/...`):
- `run(command, workdir="/testbed", timeout) -> (stdout, stderr, return_code)`
- `read_text(path) -> str`
- `write_text(path, content)`
- `list(directory, pattern) -> list[str]` (or built on `run` + `find`)

Every tool is rewritten on top of it, once. `get_patch` / `run_tests` are just `run`.

**Implementation 1: local folder** (sandbox exam, development)
- `/testbed` is a mount of `TESTBED_PATH`. The mapping lives **only here**:
  - `to_real(path)`: relative → from the root; absolute → must be inside `/testbed`
    (`PurePosixPath.relative_to`, not a string prefix: `/testbedX` is outside), then
    joined onto `TESTBED_PATH`, `resolve()`d, and checked to be still inside
    `TESTBED_PATH` (`..`, symlinks). Anything else → clear error;
  - `to_virtual(real)`: the reverse, applied to every path a tool returns, so the
    LLM only ever sees `/testbed/...`.
- Confinement for free: `read_file("/etc/passwd")` is refused instead of read on the
  host (today it works).

**Implementation 2: Docker container** (real SWE-bench run)
- Every operation is a `docker exec <container> ...` (files read / written through it
  too). `/testbed` is real in the container: no mapping.

**Selection at startup** (environment variables passed by `McpClient`, already on its
allowlist: `TESTBED_PATH`, `DOCKER_HOST`, `DOCKER_CONFIG`):
- a container id / name given (variable to add, e.g. `TESTBED_CONTAINER`) → Docker;
- else `TESTBED_PATH` set → local folder;
- else → **fail at startup with a clear message**. No silent fallback to `"."`: today
  a missing `TESTBED_PATH` makes `run_command` / `edit_file` act on whatever directory
  the server started in (our own repo, with `.env`).

## Why this shape
- Tools are written once, against `/testbed`; adding Docker is a second
  implementation, not a change to every tool.
- The path mapping and the confinement check exist in one place (rejected:
  patching each tool; a decorator rewriting arguments by parameter name: works
  locally, does nothing for Docker).
- The LLM sees the same world in the exam and in the real run.

## Related fixes already applied (branch `sandbox_mcp_fastmcp`)
- `list_files` returns `[]` when nothing matches (was an error; the test could never
  reach its own check).
- `run_tests` (MBPP) uses `multiprocessing` `"spawn"` instead of `"fork"` (fork from
  FastMCP's worker thread hung until the 5 s timeout).
- `McpClient.connect`: no `asyncio.wait_for` around entering the HTTP transport
  (`close()` raised "cancel scope in a different task"); timeout kept on
  `initialize()`.
- Servers at `log_level="WARNING"`.

## Open questions
- Who starts / stops the container: the agent (it has the `task.json`) or the server?
  The server needs its id either way.
- Interface granularity: a few file primitives, or everything through `run`
  (`cat`, `find`, `grep`)? Fewer primitives = less to port, but quoting / binary
  output to handle.
- `edit_file` in Docker: write the whole file back, or apply the edit with a script
  run in the container?
