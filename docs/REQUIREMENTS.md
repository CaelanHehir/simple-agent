# Requirements
Because this project required a great deal of research into a new and rapidly evolving technology, it became easy to confuse the industry standard with what was actually being asked of us. This file contains a checklist of everything we **need** to implement in order to submit the project, and nothing more.


## General Constraints
- [x] Python 3.10
- [x] `uv` as the package manager
- [x] No hardcoded API keys anywhere in the source (flagged as a security failure). Keys should be put in the `.env`
- [x] All execution happens in a sandboxed environment
- [x] All errors handled gracefully


## The Basics
- [x] An agentic framework for coding (Thought -> Code -> Observation -> Repeat)
- [x] Multi-format function calling (python code, json, xml, ReAct format)
- [x] A sandboxed environment used to execute function calls
- [x] Design the system prompt (instructions, tool docs, example reasoning and responses, etc...)
- [x] Dedicated agents for MBPP and SWE-bench
- [x] The Agent should be able to solve SWE Benchmark tasks autonomously
- [x] Usage tracking (tokens, retries, latency, requests).


## Sandbox
- [x] Configurable using Pydantic models and JSON config files (allowed imports, filesystem access, etc...)
- [x] Security implemented with the standard library and builtins only (no RestrictedPython or similar)
- [x] Import restrictions
- [x] Restricted builtins
- [x] Filesystem restrictions
- [x] Blocked network access
- [x] Execution timeout
- [x] Memory use limits
- [x] `KeyboardInterrupt` and `SystemExit` are not silently caught by the sandbox; they reach the agent loop
- [x] A `final_answer` tool provided by the sandbox rather than the MCP server
- [x] A manual for the agent, that explains how each tool works
- [x] Mandatory command-line-interface
- [x] A REPL-style user interface allowing the user to prompt the agent, with a working `exit` command


## MCP Server
- [x] Both stdio and streamable HTTP transports must be supported for MCP server connections
- [x] MCP tools, resources, and prompts must be exposed
- [x] Mandatory tools must be integrated into the agent
- [x] MCP tools must be callable as Python functions from the sandbox
- [x] The MCP tool files (mcp_tools_mbpp.py, mcp_tools_swebench.py) should be located at the root of your repository
- [x] The system will be tested with an unknown MCP server


## Tools
Mandatory tools to make available to the agent. All tools must work independently of the agent loop.

### File System Tools
- [x] `list_files(directory, pattern)`
- [x] `read_file(filepath, start_line, end_line)`
- [x] `edit_file(filepath, old_str, new_str)`

### Code Search Tools
- [x] `search_code(pattern, file_pattern)`
- [x] `search_function_or_class_definition_in_code(name)`
- [x] `find_references(name, filepath, line)`

### Execution tools
- [x] `run_command(command, workdir)`
- [x] `run_tests() -> for SWE-bench`
- [x] `run_tests(code, test_list) -> for MBPP`
- [x] `get_patch()`

Implementing additional tools is allowed.


## LLM providers and models
- [x] The system must rely entirely on free models. No paid plans are allowed.
- [x] Multiple LLM providers and models must be supported
- [x] The implementation must be sufficiently abstract to allow switching providers without major refactoring
- [x] The system must support multiple API tokens per provider
- [x] Token rotation must be implemented to handle rate limits and quota exhaustion
- [x] Provider fallback is recommended (not mandatory)


## Hard Limits (exceeding any = task failure)
Token limits are cumulative over all iterations of a task; reasoning/thinking tokens count.
 
|       Metric      |  MBPP | SWE-bench |
|-------------------|-------|-----------|
| Max iterations    | 10    | 30        |
| Max input tokens  | 6,000 | 300,000   |
| Max output tokens | 1,500 | 10,000    |
| Timeout           | 120s  | 900s      |
 
- [x] Timeout is enforced externally by force-killing the agent process (and children) with `SIGTERM` then `SIGKILL`


## Errors
The LLM should never be left guessing about what happened. Silent failures lead to hallucinated observations and wasted iterations. The sandbox must provide explicit feedback to the LLM in all of these situations:

- [x] No valid code block was found in the model’s response
- [x] A code block was malformed but was interpreted anyway (explain how)
- [x] An edit introduced a syntax error or lint violation
- [x] Tool output was truncated due to size limits
- [x] Execution hit the timeout and output is partial
