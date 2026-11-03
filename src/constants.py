# MCP SERVER CONFIG
TOOL_TIMEOUT = 5
HTTP_CONNECT_TIMEOUT = 3.0
MAX_FUNCTION_OUTPUT_LENGTH = 10000

# TOOL CONFIG
TOOL_CALL_TIMEOUT = 10  # must be strictly > TOOL_TIMEOUT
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
DEFAULT_STDIO_SWE_SERVER = "python mcp_tools_swe.py"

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
