# Simple Agent

An autonomous coding agent built from scratch with a custom stdlib Python sandbox (PEP 578 audit hooks + AST checks), an MCP tool server, and evaluation harnesses for **MBPP** and **SWE-bench Verified**. Evaluated across 10 free-tier models (70 SWE-bench runs, reaching **7/7** on `ernie-5.5-flash`, `qwen3.8-27b`, and `gpt-oss-120b` — see [BENCHMARK_REPORT.md](BENCHMARK_REPORT.md)).

## Quickstart

**Prerequisites:** Python 3.10, `uv`, Docker (for SWE-bench), and an API key for Groq, OpenRouter, or Gemini.

```bash
make install
cp .env.example .env   # add your API key(s)
uv run simple-agent agent_mbpp \
    --task_file=example_mbpp_task.json \
    --output=solution_mbpp.json \
    --model_name="openai/gpt-oss-120b" \
    --provider_url="https://api.groq.com/openai/v1"
```

See [Instructions](#instructions) below for SWE-bench usage, key rotation, and full CLI flags.

---

## Introduction
We've all heard about the bleak possibility of humanity creating an AI that ends up going rogue and trying to kill us all. We've read the books, we've watched the movies, we know that artificial intelligence is a potentially dangerous technology and that we should tread with caution.

Today, when people talk about AI, they're usually referring to a *specific type* of AI called Large Language Models, or LLMs for short, which are neural networks that (more or less) predict the next word in a given context. This may not sound like much, but an LLM with a good set of instructions can do all sorts of handy things, like answer questions, do people's homework, or count how many 'r's are in the word "strawberry" with 90% accuracy.

What's more is that on top of being super useful, they're also relatively safe! There is no risk of LLMs taking over the world or sending evil robots back in time to kill us, because they have no way of interacting with the outside world.

... It'd be pretty cool if they did though, wouldn't it?


## Table of Contents
- [Introduction](#introduction)
- [Description](#description)
- [Instructions](#instructions)
- [Details](#details)
  - [System Architecture](#system-architecture)
  - [Agent Loop Explanation](#agent-loop-explanation)
  - [Sandbox Design](#sandbox-design)
  - [Tool Implementation Details](#tool-implementation-details)
    - [Shared behaviour](#shared-behaviour)
    - [File tools](#file-tools)
    - [Code navigation tools](#code-navigation-tools)
    - [Execution tools (SWE-bench)](#execution-tools-swe-bench)
    - [Execution tools (MBPP)](#execution-tools-mbpp)
  - [Benchmark Results & Analysis](#benchmark-results--analysis)
- [Resources](#resources)
  - [Research](#research)
  - [Documentation](#documentation)
  - [AI Usage](#ai-usage)



## Description
> "For science. You monster." - GLaDOS, *Portal 2*

Our goal for this project is to build an autonomous AI agent capable of reasoning, generating, executing, and iterating on code to solve programming challenges in a secure, sandboxed environment. That's a whole lot of technical jargon just to say that we're giving an LLM access to our computer, but *safely*. We need to create a system that allows an LLM to interact with the outside world, and this system is called an Agent.

For this to work, we will need three super special ingredients:
- An **LLM**, to generate responses, code, and tool calls
- An **MCP server**, to provide tools for the LLM
- A **sandbox**, to impose restrictions on the LLM (limited filesystem and commands, memory use limits, etc...)

These three components are used to create the agentic loop:
- **Thought**: The LLM thinks about the task it's been given, and what it needs to do next
- **Code**: It outputs a code block that it would like to run
- **Observation**: The code is executed by the sandbox, and the output is fed back into the LLM's context

This repeats until the task is solved, or the model exceeds the time (or token) limit.

Put all of this together and the result is an AI trapped in a controlled environment from which it can't escape, while we freely use it for our benefit. Sounds kind of familiar...



## Instructions

### Prerequisites
- **Python 3.10** (`==3.10.*`)
- uv (package manager)
- **Docker** (required for running SWE-bench tasks and the Linux test container)
- An API key for a supported LLM provider (**Groq** or **OpenRouter**)


### Installation
Clone the repository and install all dependencies:
```bash
make install
```

This runs `uv sync` and creates the local virtual environment with all required packages and CLI entry points (`simple-agent` and `sandbox`).


### Configuration
Create a `.env` file at the root of the repository with your API key(s) (see `.env.example`):
```env
GROQ_API_KEY=your_groq_key_1,your_groq_key_2
OPENROUTER_API_KEY=your_openrouter_key_1,your_openrouter_key_2
GEMINI_API_KEY=your_gemini_key
MISTRAL_API_KEY=your_mistral_key
```

- Keys are matched automatically from `--provider_url` (`groq`, `openrouter`, `googleapis`/`gemini`, `mistral`, `cerebras`, or generic `LLM_API_KEY`). `OPEN_API_KEY` is also accepted as a fallback for OpenRouter.
- Multiple keys can be separated by commas to enable automatic key rotation on rate limits or authentication errors.


### Running the Agent
You can run the agent using either the unified `simple-agent` CLI or the benchmark-specific scripts (`agent_mbpp.py` / `agent_swebench.py`).

#### Required Arguments
Both hyphenated (`--task-file`, `--model-name`, `--provider-url`) and underscored (`--task_file`, `--model_name`, `--provider_url`) flag forms are accepted (via `python-fire`).

| Argument | Description |
|---|---|
| `--task-file` | Path to the input task JSON file (`MBPPTaskInput` or `SWEBenchTaskInput` format) |
| `--output` | Path where the resulting `SolutionOutput` JSON file will be written |
| `--model-name` | LLM model identifier (e.g. `openai/gpt-oss-120b`, `qwen/qwen3-235b-a22b-2507`) |
| `--provider-url` | Base URL of the LLM API provider (`https://api.groq.com/openai/v1` or `https://openrouter.ai/api/v1`) |
| `--max-iterations` | *(Optional)* Override the maximum agent iterations (clamped to the benchmark limit) |

#### MBPP Benchmark
```bash
uv run python agent_mbpp.py \
    --task_file=example_mbpp_task.json \
    --output=solution_mbpp.json \
    --model_name="openai/gpt-oss-120b" \
    --provider_url="https://api.groq.com/openai/v1"
```
Or via the unified CLI:
```bash
uv run simple-agent agent_mbpp \
    --task_file=example_mbpp_task.json \
    --output=solution_mbpp.json \
    --model_name="openai/gpt-oss-120b" \
    --provider_url="https://api.groq.com/openai/v1"
```


#### SWE-bench Benchmark
Make sure Docker is running before launching a SWE-bench task:
```bash
uv run python agent_swebench.py \
    --task_file=example_swebench_task.json \
    --output=solution_swe.json \
    --model_name="qwen/qwen3-235b-a22b-2507" \
    --provider_url="https://openrouter.ai/api/v1"
```
Or via the unified CLI:
```bash
uv run simple-agent agent_swebench \
    --task_file=example_swebench_task.json \
    --output=solution_swe.json \
    --model_name="qwen/qwen3-235b-a22b-2507" \
    --provider_url="https://openrouter.ai/api/v1"
```

### Running the Sandbox & MCP Servers Standalone
The sandbox can be launched directly in interactive REPL mode (or fed a script via `stdin`) with an optional configuration template (`sandbox_template.json`, `configs/mbpp.json`, or `configs/swebench.json`):
```bash
# Launch interactive sandbox with defaults
uv run sandbox

# With custom configuration
uv run sandbox sandbox_template.json

# With MBPP tools (stdio)
uv run sandbox --mcp-stdio "python mcp_tools_mbpp.py" configs/mbpp.json

# With an MCP server over streamable HTTP
uv run sandbox --mcp-server http://127.0.0.1:8000/mcp
```

For SWE-bench tools, replace `mcp_tools_mbpp.py` with `mcp_tools_swebench.py` (optionally setting `TESTBED_PATH` to the target repository directory).


### Useful Make Commands
- `make install` - Install project dependencies via `uv sync`
- `make lint` - Run `flake8` and `mypy`
- `make lint-strict` - Run `flake8` and `mypy --strict`
- `make tests` - Run the full `pytest` security, error-feedback, timeout, and integration test suite
- `make clean` - Remove `.venv`, `.mypy_cache`, `.pytest_cache`, and `__pycache__` directories
- `make lima_vm` - Launch a Lima VM with the repository mounted at `/app` (to run the agent on MacOS).


## Details
This is where the fun part ends, and the technical explanation begins. In the following sections, we'll break down how each part of our agent works, the design decisions we made, and what trade-offs we accepted along the way.

### System Architecture
We gave a brief explanation of the system architecture in the description, but this section will go deeper into the technical side of things.

The Agent is built from four pieces. The LLM decides what to do, the agent loop drives the conversation, the sandbox runs whatever code the LLM writes, and the MCP server runs the tools. The sandbox is the only door to the tools: the LLM never talks to the MCP server directly.

| Component | Role |
|---|---|
| **LLM** | Reads the task and the history so far, then outputs a thought followed by either a code block or an MCP tool call. It has no direct access to anything. |
| **Agent loop** | Builds the prompt, calls the LLM, hands the LLM's output to the sandbox, and feeds the resulting observation back into the LLM's context. It also enforces the time and token limits. |
| **Sandbox** | A restricted environment (limited filesystem and commands, memory limits, timeouts) that executes the LLM's code. It is also where MCP tool calls originate: it sends the request to the MCP server and returns the response. |
| **MCP server** | A FastMCP server exposing the tools as plain Python functions. A tool's docstring becomes its description and its type hints become its input schema. It runs **outside** the sandbox. |

```mermaid
flowchart LR
    LLM["LLM"] <-->|"thought + code / tool call"| Agent["Agent loop"]
    Agent <-->|"code / tool call, observation"| Sandbox["Sandbox"]
    Sandbox <-->|"tool request, result (MCP)"| Server["MCP server<br/>(outside the sandbox)"]
    Server --> Env[("Testbed<br/>repo or code")]
```

The orchestator fits all of these pieces together:
1. The agent loop sends the task and the list of available tools to the LLM.
2. The LLM answers with a thought and one of two things: a code block, an MCP tool call (for example `read_file` or `run_tests`). The code block can also contain MCP tool calls in python code format.
3. The agent loop passes this to the sandbox. A code block is executed inside the sandbox, under its restrictions. A tool call makes the sandbox send a request to the MCP server.
4. For a tool call, the MCP server runs the matching Python function outside the sandbox and returns the result, or an error, to the sandbox.
5. The sandbox returns the output to the agent loop, which adds it to the LLM's context as the observation. The cycle repeats until the task is solved or a limit is hit.

The details of each step are in [Agent Loop Explanation](#agent-loop-explanation) and [Sandbox Design](#sandbox-design). Since the tools run outside the sandbox, the sandbox's restrictions do not apply to them. Each tool therefore carries its own safeguards, and the server is built to keep the model informed. You can more read about how this is done in the [Tool Implementation Details](#tool-implementation-details) section.


### Agent Loop Explanation
The agent loop lives in `LLM_Manager` (`src/llm/base_llm.py`). Once initialized with a model name, provider URL, system prompt, and task prompt, `agent_loop(bench, sandbox)` drives the Thought -> Code -> Observation cycle until the task is solved or a limit is reached.

Each iteration follows the same steps:
1. **Budget check:** Before sending a request, `stop()` checks the benchmark's hard limits (max iterations, cumulative input/output tokens, and wall-clock time, with a small safety margin on output tokens and time so the agent stops cleanly before exceeding them).
2. **LLM call and key rotation:** `generate_response()` sends the system prompt, task prompt, and conversation history to the provider with stop sequences (`<end_code>` and `Observation:`) so the model stops once its code block ends. If a key hits a rate limit or error, the manager rotates to the next API key in `.env` and applies bounded backoff if all keys are temporarily limited.
3. **Code extraction:** The raw reply is passed to `multi_formatter()` (`src/llm/formatting.py`), which supports Python code blocks, JSON `<tool_call>` blocks, and XML `<invoke>` blocks, converting non-Python formats into executable Python calls. If no valid block is found, the sandbox is skipped and an explicit formatting error is sent back to the model. If a block is malformed (for example, missing a closing fence or wrapped in a nested fence), it is still executed and a short note is appended to the observation telling the model how to format future replies.
4. **Sandbox execution:** The extracted code is passed to `Sandbox.execute()`. If `final_answer()` is called, the loop checks that the answer is valid (on SWE-bench it must start with `diff --git` so the agent cannot exit early with no changes) and then terminates.
5. **Observation and history compaction:** Standard output and any sandbox feedback are combined into the next `Observation:` message. Individual observations are capped at 2,500 characters (preserving the head and tail with a truncation marker), and only the last four turns are kept in full while older observations are compacted to stay within per-minute provider limits.

When the loop finishes (or is interrupted by an external `SIGTERM`), a `finally` block records all per-step metrics into `SolutionOutput`. On SWE-bench, if the budget ran out before `final_answer()` was called, it also checks `get_patch()` and submits the patch if one exists.


### Sandbox Design
The sandbox executes LLM-generated Python code inside an isolated environment built purely from Python's standard library and builtins (no third-party sandboxing packages). It is split across two processes on our side plus the external MCP server:

```mermaid
flowchart LR
    Parent["Parent Process<br/>(Sandbox + McpClient)"] <-->|"JSON over pipe"| Child["Child Worker<br/>(RLIMIT_AS + AST + Audit Hook)"]
    Parent <-->|"MCP (stdio / streamable-http)"| MCP["MCP Server<br/>(runs outside sandbox)"]
```

The parent manages the lifecycle, talks to the MCP server, and relays tool calls. The child runs the untrusted code in a persistent namespace so variables survive across turns, while keeping the parent safe from crashes, infinite loops, or memory exhaustion.

The child enforces several layers of restrictions, configured via `SandboxConfig`:
- **Restricted builtins:** `__builtins__` is replaced with an explicit allowlist of safe builtins. Functions like `eval`, `exec`, `compile`, `open`, and `globals` are omitted by default.
- **Import allowlist:** A custom `__import__` only permits modules listed in `authorized_imports` (with `module.*` wildcard support). Imported modules are wrapped to hide internal module leaks (such as `random._os` or `typing.sys`) and disallow `from module import *`.
- **AST check:** Before code is executed, its AST is inspected to reject dunder attribute access (such as `__subclasses__`, `__bases__`, `__globals__`, `__closure__`) and frame or traceback attributes (`gi_frame`, `tb_frame`, `f_globals`, etc.).
- **Audit hook:** During execution, a `sys.addaudithook` guard (`src/sandbox/child/audit.py`) blocks network operations (sockets, urllib, http.client, etc.), process spawning (`os.system`, `fork`, `exec`, `subprocess`), and filesystem access outside `allowed_directories` (read/write) and `read_only_directories` (read-only). Paths are resolved with `os.path.realpath` before checking, which blocks `../` traversal and escaping symlinks.
- **Memory limit:** On Linux, `resource.setrlimit(RLIMIT_AS, ...)` caps the child process's virtual memory to `max_memory_mb`. If the child hits the limit, it fails cleanly without affecting the parent.
- **Execution timeout:** A `SIGALRM` soft timeout stops runaway code after `max_execution_time_seconds` and preserves any stdout printed before the interruption. If user code blocks or ignores the soft timeout, the parent enforces a hard timeout (`SIGTERM`, then `SIGKILL`) and transparently restarts the worker for the next step.
- **MCP tools and manual:** The parent discovers tools dynamically from whatever MCP server is connected (over stdio or streamable-http), injects Python wrappers for them into the child namespace, and generates `sandbox_manual` from their schemas. `final_answer` is always injected by the sandbox itself rather than by an MCP server.

These guarantees are covered by our test suite (`make tests`), including 29 dedicated security tests in `tests/test_sandbox_security.py`.


### Tool Implementation Details
The tools are plain Python functions exposed through a FastMCP server. Each module ends with a `register(mcp)` function that adds its functions with `mcp.tool()`. FastMCP builds each tool's description from the function's docstring and its input schema from the type hints, so a tool's docstring is what the model sees as its documentation.

| Module | Tools |
|---|---|
| `file_tools.py` | `list_files`, `read_file`, `edit_file` |
| `code_tools.py` | `search_code`, `search_function_or_class_definition_in_code`, `find_references` |
| `exec_tools_swebench.py` | `run_command`, `run_tests`, `get_patch` |
| `exec_tools_mbpp.py` | `run_tests` (MBPP version) |
| `helpers.py` | helper functions for the tools |

#### Shared behaviour
**Output truncation:** Some tools can return very large chunks of text. To reduce token usage, we implemented a custom wrapper function `@truncate_output` for these tools. Whenever a wrapped function outputs a string that exceeds `MAX_FUNCTION_OUTPUT_LENGTH`, it is cut and a notice saying how many characters were removed is appended, so the model knows the output is incomplete. The decorator uses `functools.wraps`, which keeps the wrapped function's signature and docstring, so FastMCP still generates the right schema.

**Errors:** Failures raise `McpToolError`, built from a string reproducing the call that failed (for example `edit_file('a.py', 'old', 'new')`) plus the reason. The model therefore sees which call went wrong and why.

**Command execution:** All subprocesses go through one helper (`helpers.execute`):
- Strings are split with `shlex.split` and run with `shell=False`. Pipes, redirects, globs and variables are therefore not interpreted.
- `stdin` is `/dev/null`, so a command that waits for input cannot hang.
- The child runs in its own session. On timeout the whole process group is killed with `SIGKILL`, which also takes down anything the command spawned.
- Output is decoded as UTF-8 with `errors="replace"`, so binary output cannot crash the decode.
- The default working directory is `$TESTBED_PATH`, falling back to `.`.

#### File tools
##### `list_files(directory, pattern)`
- Uses `glob.glob(pattern, root_dir=directory)`, so the pattern is relative to `directory`.
- The glob is non-recursive, so `**` behaves like `*`. `**/*.py` matches only files exactly one directory down.
- Returns paths prefixed with `directory`.

##### `read_file(filepath, start_line, end_line)`
- Line numbers are 1-based and `end_line` is inclusive. Out-of-range values are clamped.
- Every line is prefixed with its number (`12: content`), so the model can refer to exact lines when editing.
- A range entirely past the end of the file returns an empty string.

##### `edit_file(filepath, old_str, new_str)`
- Exact-match replacement. It refuses an empty `old_str`, zero matches, or more than one match, and the error reports the match count. Requiring a unique match stops the model from silently editing the wrong place.
- The new content is written to a temporary file in the same directory, the original file's permission bits are copied onto it with `shutil.copymode`, and it is swapped in with `os.replace` only after validation. A rejected edit never touches the original, and an edited script keeps its executable bit.
- For `.py` files, validation has two stages: `ast.parse` (syntax errors are reported with the line number, the offending line and a `^` pointer) and then `flake8` restricted to serious errors (`--select=E9,F63,F7,F82`: syntax errors, misused `assert`/`is`/`return`/`yield`, and undefined names). Style issues such as line length or unused imports therefore never block an edit. Other file types are not validated.

#### Code navigation tools
##### `search_code(pattern, file_pattern)`
- `file_pattern` is a glob evaluated from the current working directory with `recursive=True`, so the directory goes inside the pattern (for example `src/**/*.py`).
- `pattern` is a case-sensitive substring, not a regex. Results look like `path:line<tab>stripped line`.
- Raises if nothing matches.

##### `search_function_or_class_definition_in_code(name)`
- Parses every `**/*.py` file under the working directory (skipping `__pycache__`) and walks the AST for `FunctionDef`, `AsyncFunctionDef` and `ClassDef` nodes with an exact name match.
- Because it uses the AST, mentions in comments or strings are never matched. Methods and nested definitions are matched.
- Files that fail to parse or decode are skipped silently.
- Returns only the `def`/`class` line and its location, not the body. Pair it with `read_file` to see the body.

##### `find_references(name, filepath, line)`
- Uses Jedi, with the project rooted at the working directory, to find real references to a symbol rather than text matches.
- The symbol's column is found by locating `name` on the given line, which is why the tool takes a line number.
- The reference at the query line itself is dropped, and paths are returned relative to the repo root. Builtins are excluded.

#### Execution tools (SWE-bench)
##### `run_command(command, workdir=None)`
- Runs through `execute` with `TOOL_TIMEOUT` (see above for the execution model).
- Returns `exit_code`, `stdout`, and `stderr`.
- A timeout raises `McpToolError`.

##### `run_tests()`
- Runs `bash /eval.sh` inside the container (or `bash eval.sh` inside `$TESTBED_PATH` without Docker) and returns its `stderr` and `stdout`, reverting any test-file changes made by `eval.sh` afterward so `get_patch()` stays clean.

##### `get_patch()`
- Runs `git add -N -- .` (intent-to-add) so that newly created files appear in the diff, then `git -c core.fileMode=false diff`. The `core.fileMode=false` option stops permission-bit changes from polluting the patch.
- Intent-to-add modifies the git index, so the call is not strictly read-only.
- The result is not passed through `@truncate_output`, so the full diff is returned.

#### Execution tools (MBPP)
##### `run_tests(code, test_list)`
- Takes the candidate solution as a string and a list of assertion strings. Returns a JSON string `{"success": bool, "output": str}`.
- Runs in a separate process with a timeout. The process is started with the `spawn` start method, not `fork`: FastMCP calls tools from a worker thread, `fork` copies only the calling thread, and any lock held by another thread stays locked forever in the child, which hangs until the timeout. `spawn` starts a fresh interpreter instead, which costs roughly 0.1 s.
- The child redirects stdout and stderr to `/dev/null` at the file-descriptor level, so anything the submitted code prints is discarded.
- The solution is executed once into a namespace, then each assertion is executed in that same namespace.
- Every test is run and all failures are reported together, in the form `Test #2 failed: assert f(1)==3`. An `AssertionError` is a failure. Any other exception (including `SystemExit`) is reported as an error with its type, for example `Test #3 raised NameError: ...`.
- Error handling in the parent:
  - A single timeout covers the whole run, not each test. It reports `Timed out after Ns.` and kills the process.
  - A child that dies without sending a result (for example `os._exit`) reports `No output received. The code may have resulted in a crash.`
  - An empty `test_list` is reported as a failure.


### Benchmark Results & Analysis
We evaluated the agent on both MBPP and SWE-bench Verified tasks. The full multi-model, multi-provider comparison and backing `solution.json` traces are documented in `BENCHMARK_REPORT.md` (with traces stored under `docs/benchmarks/`).

#### Summary (`openai/gpt-oss-120b` on Groq free tier)
| Benchmark | Result | Required Threshold | Notes |
|---|---|---|---|
| MBPP (5 random tasks) | 5 / 5 PASS | 4 / 5 | Completed in ~50s total, well under all token and iteration limits |
| SWE-bench (7 verified tasks) | 7 / 7 PASS | 2 / 3 | All patches validated with clean Docker container cleanup (`qwen/qwen3.8-27b` and `baidu/ernie-5.5-flash-preview:free` also scored 7 / 7) |

#### SWE-bench runs (`openai/gpt-oss-120b` on Groq — matching `docs/benchmarks/groq__openai_gpt-oss-120b/`)
| Task ID | Status | Iterations (<= 30) | Input Tokens (<= 300k) | Output Tokens (<= 10k) | Time (<= 900s) |
|---|---|---:|---:|---:|---:|
| `sympy__sympy-13480` | PASS | 4 | 15,016 | 321 | 15.2s |
| `sympy__sympy-14711` | PASS | 5 | 21,425 | 794 | 18.4s |
| `django__django-11066` | PASS | 8 | 42,189 | 3,837 | 43.6s |
| `pydata__xarray-4629` | PASS | 8 | 42,527 | 3,681 | 57.5s |
| `scikit-learn__scikit-learn-13439` | PASS | 10 | 48,938 | 5,315 | 49.4s |
| `sympy__sympy-23534` | PASS | 14 | 69,551 | 3,455 | 57.6s |
| `scikit-learn__scikit-learn-11310` | PASS | 25 | 148,293 | 9,058 | 205.0s |

#### Impactful updates
- **Nested code fences:** Earlier tuning runs on `scikit-learn__scikit-learn-13439` took 29 iterations (152k input tokens, 165.2s) because the model sometimes wrapped its thought and inner Python block inside an outer Python code fence, causing 10 repeated syntax errors. Updating `format_python` in `src/llm/formatting.py` to unwrap nested fences brought the same task down to 5 iterations (19.4k input tokens, 13.5s) in our Ablation 1 test (see `BENCHMARK_REPORT.md`).
- **Context size vs. free-tier TPM:** Groq's free tier enforces an 8,000 TPM per-key limit. Keeping the last four turns verbatim, compacting older observations to ~260 characters, capping individual observations at 2,500 characters, and rotating keys in round-robin kept requests under the per-key ceiling.
- **Line-number formatting:** Switching `read_file` prefixes from `N.<tab>` to `N: ` stopped models from miscounting indentation when copying lines into `edit_file`.
- **Submission guard:** Rejecting SWE-bench `final_answer()` calls that do not start with `diff --git` prevented premature empty submissions on the first turn, while the `finally` fallback submits `get_patch()` if the budget expires after a valid edit has already been made.



## Resources

### Research
Creating an AI agent from scratch was quite the undertaking. None of us had worked on a project on this scale before, and there were a lot of moving parts we needed to incorporate into the finished product. On top of that, we're working with a very new and complex technology. All of this meant that we initally had no idea what we were doing, and a lot of research was needed before we understood the subject enough to start working on our implementation.

#### AI Agents & LLM:
- [Building Effective AI Agents \ Anthropic](https://www.anthropic.com/engineering/building-effective-agents)
- [A survey on large language model based autonomous agents | Frontiers of Computer Science | Springer Nature Link](https://link.springer.com/article/10.1007/s11704-024-40231-1)
- [ReAct: Synergizing Reasoning and Acting in Language Models](https://arxiv.org/pdf/2210.03629)
- [Python: Create a ReAct Agent from Scratch · YouTube](https://www.youtube.com/watch?v=hKVhRA9kfeM)
- [A practical guide to building agents | OpenAI](https://openai.com/business/guides-and-resources/a-practical-guide-to-building-ai-agents/)
- [Agent Harness explained in 8min · YouTube](https://www.youtube.com/watch?v=1a1VXDdIyrk)
- [Generative Agents: Interactive Simulacra of Human Behavior](https://arxiv.org/pdf/2304.03442)

#### MCP:
- [What is the Model Context Protocol (MCP)?](https://modelcontextprotocol.io/docs/2026-07-28/getting-started/intro)
- [How Model Context Protocol (MCP) actually works · YouTube](https://www.youtube.com/watch?v=cGuyrANVi4A)
- [Build an MCP server - Model Context Protocol](https://modelcontextprotocol.io/docs/2026-07-28/develop/build-server)
- [FastMCP](https://gofastmcp.com/getting-started/welcome)

#### Tool use:
- [Writing effective tools for AI agents—using AI agents \ Anthropic](https://www.anthropic.com/engineering/writing-tools-for-agents)
- [JSON-RPC Client · YouTube](https://www.youtube.com/watch?v=FmeyLUKHI4Q&t=22s)
- [Toolformer: Language Models Can Teach Themselves to Use Tools](https://arxiv.org/pdf/2302.04761)

#### Benchmarks:
- [[2310.06770] SWE-bench: Can Language Models Resolve Real-World GitHub Issues?](https://arxiv.org/abs/2310.06770)
- [Raising the bar on SWE-bench Verified with Claude 3.5 Sonnet](https://www.anthropic.com/news/swe-bench-sonnet)
- [SWE-bench Leaderboards](https://www.swebench.com/)

#### Sandbox:
- [Secure code execution · Hugging Face](https://huggingface.co/docs/smolagents/tutorials/secure_code_execution)
- [openedx/codejail: Secure code execution · GitHub (open source sandbox example)](https://github.com/openedx/codejail)
- [Sandboxing Untrusted Python Code: Secure Execution Strategies and UBOS Solutions](https://ubos.tech/news/sandboxing-untrusted-python-code-secure-execution-strategies-and-ubos-solutions/)
- [Introducing LangSmith Sandboxes: Secure Code Execution for Agents](https://www.langchain.com/blog/introducing-langsmith-sandboxes-secure-code-execution-for-agents#why-sandboxes)
- [Notes on sandboxing untrusted code - why Python can't be sandboxed · GitHub](https://gist.github.com/mavdol/2c68acb408686f1e038bf89e5705b28c)

#### Miscellaneous:
- [Introducing smolagents: simple agents that write actions in code](https://huggingface.co/blog/smolagents)
- [agents.py - huggingface/smolagents · GitHub (an example of a sandboxed agent)](https://github.com/huggingface/smolagents/blob/main/src/smolagents/agents.py)

---

### Documentation

#### Project Management
Given the large scale of the assignment, we deemed it important to focus on team management before writing any code. Using GitHub Projects, we separated the work into 9 Milestones and 58 issues. We then created a layout with a Kanban board and a roadmap containing these issues, assigned at least one team member to each task, and set estimated dates and durations for each issue.

The goal here was not necessarily to set deadlines, but rather show the general order in which tasks needed to be completed. The dates were updated as we worked to reflect the real start and end dates, rather than estimations. The initial management drafts are in the `docs` folder:
- [GitHub issues draft](docs/management/ISSUES.md)
- [Project requirements](docs/management/REQUIREMENTS.md)


#### Technical Documentation
- [Agent benchmark report](BENCHMARK_REPORT.md)
- [Concepts touched on in the sandbox](docs/sandbox/CONCEPTS.md)
- [Decisions made for the sandbox implementation](docs/sandbox/DECISIONS.md)

---

### AI Usage
Throughout our work on this project, we tried to maintain a mature use of AI in order to work faster without compromising our understanding of the subjects at hand. Our use cases for AI included:
- Asking for exaplanations for complicated topics
- Getting usage examples for unfamiliar libraries
- Advice on how to fix certain bugs
- Having it evaluate our plans
- Drafting documentation files
- Benchmarking and running various tests
