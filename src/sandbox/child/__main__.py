"""
"""

import signal
import sys
import traceback
import resource
from src.sandbox.models import SandboxConfig, ToolSpecs
from src.sandbox.channel import Channel
from src.sandbox.protocol import Code, Ready, CODE_ADAPTER
from src.sandbox.child.audit import SandboxAudit
from src.sandbox.child.worker import SandboxWorker


def _set_memory_restrictions(max_memory_mb: int) -> None:
    """
    """

    if sys.platform != 'linux':
        print(
            "[WARNING] Sandbox memory usage restrictions are not "
            "active on this platform.", file=sys.stderr
        )
        return
    path = "/proc/self/status"
    prefix = "cannot set the memory limit: "
    try:
        with open(path, 'r') as f:
            for line in f:
                if line.startswith("VmSize:"):
                    try:
                        baseline_kib = int(line.split()[1])
                    except (ValueError, IndexError):
                        raise ValueError(
                            prefix + f"unreadable VmSize value in {path!r}"
                            f": {line!r}"
                        ) from None
                    break
            else:
                raise ValueError(prefix + f"no VmSize in {path!r}")
    except OSError:
        raise OSError(prefix + f"cannot open {path!r}") from None
    limit = (baseline_kib + max_memory_mb * 1024) * 1024
    # print(f"baseline: {baseline_kib} kb")
    resource.setrlimit(resource.RLIMIT_AS, (limit, limit))


def main() -> None:
    """
    """

    # setup: the parent waits for Ready before sending any code
    channel = Channel(sys.stdin, sys.stdout)
    try:
        config = SandboxConfig.model_validate_json(sys.argv[1])
        tools = ToolSpecs.model_validate_json(sys.argv[2]).tools
        audit = SandboxAudit(config)
        worker = SandboxWorker(config, tools, channel, audit=audit)
        signal.signal(signal.SIGALRM, worker.sigalrm_handler)
        signal.signal(signal.SIGINT, worker.sigint_handler)
        signal.signal(signal.SIGTERM, worker.sigterm_handler)
        # memory restrictions
        _set_memory_restrictions(config.max_memory_mb)
        # network and filesystem audit hook (installed last, after setup)
        audit.install()
    except Exception:
        channel.send(Ready(error=traceback.format_exc()))
        sys.exit(1)
    channel.send(Ready())

    # main worker loop
    while True:
        code: Code | None = channel.receive(CODE_ADAPTER)
        if code is None:
            sys.exit(0)
        exec_res = worker.execute(
            source=code.source, step=code.step, mode=code.mode
        )
        channel.send(exec_res)


if __name__ == "__main__":
    main()
