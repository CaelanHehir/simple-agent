# MCP SERVER CONFIG
TOOL_TIMEOUT = 20
HTTP_CONNECT_TIMEOUT = 3.0
MAX_FUNCTION_OUTPUT_LENGTH = 10000

# TOOL CONFIG
TOOL_CALL_TIMEOUT = 25  # must be strictly > TOOL_TIMEOUT
SANITIZED_TOOL_PREFIX = "tool_"

# mandatory server tools per benchmark (subject › Tools), server names
MBPP_REQUIRED_TOOLS = frozenset({"run_tests"})
SWEBENCH_REQUIRED_TOOLS = frozenset({
    "list_files", "read_file", "edit_file",
    "search_code", "search_function_or_class_definition_in_code",
    "find_references",
    "run_command", "run_tests", "get_patch",
})

# SANDBOX CONFIG
MIN_EXECUTION_TIME_SECONDS = 3
DEFAULT_EXECUTION_TIME_SECONDS = 30
MAX_EXECUTION_TIME_SECONDS = 120
MIN_MEMORY_MB = 64
DEFAULT_MEMORY_MB = 512
MAX_MEMORY_MB = 1024

DEFAULT_STDIO_MBPP_SERVER = "python mcp_tools_mbpp.py"
DEFAULT_STDIO_SWE_SERVER = "python mcp_tools_swebench.py"

# SANDBOX PROCESS
CHILD_CLOSE_TIMEOUT_SECONDS = 2
# hard timer = max_execution_time_seconds + this: lets the soft timeout report
HARD_TIMEOUT_GRACE_SECONDS = 1.5
# hard timeout: time between terminate() (child sends its partial stdout) and
# kill()
SIGTERM_GRACE_SECONDS = 0.5
# child exit code when the protocol is out of sync (EX_SOFTWARE, sysexits.h)
PROTOCOL_ERROR_EXIT_CODE = 70

# names build_namespace installs itself: no MCP tool may take them
RESERVED_BUILTIN_NAMES = frozenset({"final_answer", "__import__", "ToolError"})

# SANDBOX AST CHECK (item 16): a speed bump, the process limits are the wall
# exceptions to the "no attribute starting with `_`" rule: each returns data,
# or an object whose next step towards an escape is still blocked
ALLOWED_DUNDER_ATTRIBUTES = frozenset({
    "__init__",      # super().__init__(...)
    "__name__",
    "__qualname__",
    "__doc__",
    "__module__",
})
# attributes without a leading `_` that reach a frame (and from it the
# trusted code's globals), or move along the stack once there
FORBIDDEN_ATTRIBUTES = frozenset({
    # generators, coroutines, async generators: entry points
    "gi_frame", "gi_code", "gi_yieldfrom",
    "cr_frame", "cr_code", "cr_await",
    "ag_frame", "ag_code", "ag_await",
    # tracebacks: entry points
    "tb_frame", "tb_next",
    # frames: moving along the stack, and what they hold
    "f_back", "f_globals", "f_locals", "f_builtins", "f_code",
    # closure cells (reached through __closure__, blocked twice)
    "cell_contents",
})

HELP_TEXT_CLI = """Usage:
  python main.py <command> --task_file=<path> --output=<path> \\
      --model_name=<model> --provider_url=<url>

Commands:
  agent_swebench    Run the agent on a SWE-bench task
  agent_mbpp        Run the agent on an MBPP task

Required Arguments:
  --task_file       Path to the input task JSON file
                    (e.g., task_mbpp.json or task_swebench.json)
  --output          Path where the SolutionOutput JSON will be saved
                    (e.g., solution.json)
  --model_name      LLM model identifier
                    (e.g., openai/gpt-oss-120b)
  --provider_url    Base URL of the LLM API provider
                    (e.g., https://api.groq.com/openai/v1)

Examples:
  python main.py agent_mbpp \\
      --task_file=task_mbpp.json \\
      --output=solution_mbpp.json \\
      --model_name="openai/gpt-oss-120b" \\
      --provider_url="https://api.groq.com/openai/v1"

  python main.py agent_swebench \\
      --task_file=task_swebench.json \\
      --output=solution_swe.json \\
      --model_name="qwen/qwen3-235b-a22b-2507" \\
      --provider_url="https://openrouter.ai/api/v1"
"""

BENCH_MBPP = (10, 6000, 1500, 120000)
BENCH_SWE = (30, 300000, 10000, 900000)

TESTBED_PATH = "/tmp/test_bed"
