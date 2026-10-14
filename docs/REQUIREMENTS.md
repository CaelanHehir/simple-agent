# Requirements
Because this project required a great deal of research into a new and rapidly evolving technology, it became easy to confuse the industry standard with what was actually being asked of us. This file contains a checklist of everything we **need** to implement in order to submit the project, and nothing more.


## General Constraints
- [ ] Python 3.10
- [ ] `uv` as the package manager
- [ ] No hardcoded API keys anywhere in the source (flagged as a security failure). Keys should be put in the `.env`
- [ ] All execution happens in a sandboxed environment
- [ ] All errors handled gracefully


## The Basics
- [ ] An agentic framework for coding (Thought -> Code -> Observation -> Repeat)
- [ ] Multi-format function calling (python code, json, xml, ReAct format)
- [ ] A sandboxed environment used to execute function calls
- [ ] Design the system prompt (instructions, tool docs, example reasoning and responses, etc...)
- [ ] Dedicated agents for MBPP and SWE-bench
- [ ] The Agent should be able to solve SWE Benchmark tasks autonomously
- [ ] Usage tracking (tokens, retries, latency, requests).


## Sandbox
- [ ] Configurable using Pydantic models and JSON config files (allowed imports, filesystem access, etc...)
- [ ] Security implemented with the standard library and builtins only (no RestrictedPython or similar)
- [ ] Import restrictions
- [ ] Restricted builtins
- [ ] Filesystem restrictions
- [ ] Blocked network access
- [ ] Execution timeout
- [ ] Memory use limits
- [ ] `KeyboardInterrupt` and `SystemExit` are not silently caught by the sandbox; they reach the agent loop
- [ ] A `final_answer` tool provided by the sandbox rather than the MCP server
- [ ] A manual for the agent, that explains how each tool works
- [ ] Mandatory command-line-interface
- [ ] A REPL-style user interface allowing the user to prompt the agent, with a working `exit` command


## MCP Server
- [ ] Both stdio and streamable HTTP transports must be supported for MCP server connections
- [ ] MCP tools, resources, and prompts must be exposed
- [ ] Mandatory tools must be integrated into the agent
- [ ] MCP tools must be callable as Python functions from the sandbox
- [ ] The MCP tool files (mcp_tools_mbpp.py, mcp_tools_swebench.py) should be located at the root of your repository
- [ ] The system will be tested with an unknown MCP server


## Tools
Mandatory tools to make available to the agent. All tools must work independently of the agent loop.

### File System Tools
- [ ] `list_files(directory, pattern)`
- [ ] `read_file(filepath, start_line, end_line)`
- [ ] `edit_file(filepath, old_str, new_str)`

### Code Search Tools
- [ ] `search_code(pattern, file_pattern)`
- [ ] `search_function_or_class_definition_in_code(name)`
- [ ] `find_references(name, filepath, line)`

### Execution tools
- [ ] `run_command(command, workdir)`
- [ ] `run_tests() -> for SWE-bench`
- [ ] `run_tests(code, test_list) -> for MBPP`
- [ ] `get_patch()`

Implementing additional tools is allowed.


## LLM providers and models
- [ ] The system must rely entirely on free models. No paid plans are allowed.
- [ ] Multiple LLM providers and models must be supported
- [ ] The implementation must be sufficiently abstract to allow switching providers without major refactoring
- [ ] The system must support multiple API tokens per provider
- [ ] Token rotation must be implemented to handle rate limits and quota exhaustion
- [ ] Provider fallback is recommended (not mandatory)


## Hard Limits (exceeding any = task failure)
Token limits are cumulative over all iterations of a task; reasoning/thinking tokens count.
 
|       Metric      |  MBPP | SWE-bench |
|-------------------|-------|-----------|
| Max iterations    | 10    | 30        |
| Max input tokens  | 6,000 | 300,000   |
| Max output tokens | 1,500 | 10,000    |
| Timeout           | 120s  | 900s      |
 
- [ ] Timeout is enforced externally by force-killing the agent process (and children) with `SIGTERM` then `SIGKILL`


## Errors
The LLM should never be left guessing about what happened. Silent failures lead to hallucinated observations and wasted iterations. The sandbox must provide explicit feedback to the LLM in all of these situations:

- [ ] No valid code block was found in the model’s response
- [ ] A code block was malformed but was interpreted anyway (explain how)
- [ ] An edit introduced a syntax error or lint violation
- [ ] Tool output was truncated due to size limits
- [ ] Execution hit the timeout and output is partial
