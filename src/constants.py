# MCP SERVER CONFIG
TOOL_TIMEOUT = 5
HTTP_CONNECT_TIMEOUT = 3.0
MAX_FUNCTION_OUTPUT_LENGTH = 10000

# SANDBOX CONFIG
MIN_EXECUTION_TIME_SECONDS = 3
DEFAULT_EXECUTION_TIME_SECONDS = 30
MAX_EXECUTION_TIME_SECONDS = 120
MIN_MEMORY_MB = 64
DEFAULT_MEMORY_MB = 512
MAX_MEMORY_MB = 1024

# SANDBOX PROCESS
CHILD_CLOSE_TIMEOUT_SECONDS = 2
# hard timer = max_execution_time_seconds + this: lets the soft timeout report
HARD_TIMEOUT_GRACE_SECONDS = 1.5
# hard timeout: time between terminate() (child sends its partial stdout) and
# kill()
SIGTERM_GRACE_SECONDS = 0.5
# child exit code when the protocol is out of sync (EX_SOFTWARE, sysexits.h)
PROTOCOL_ERROR_EXIT_CODE = 70

# TOOLS
# a failed tool call returns a string starting with this, it never raises
TOOL_ERROR_PREFIX = "[TOOL ERROR] "
# names build_namespace installs itself: no MCP tool may take them
RESERVED_BUILTIN_NAMES = frozenset({"final_answer", "__import__"})
