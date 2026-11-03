"""
"""

import signal
import sys
import traceback
from src.sandbox.models import SandboxConfig, ToolSpecs
from src.sandbox.channel import Channel
from src.sandbox.protocol import Code, Ready, CODE_ADAPTER
from src.sandbox.child.worker import SandboxWorker


def main() -> None:
    """
    """

    # setup: the parent waits for Ready before sending any code
    channel = Channel(sys.stdin, sys.stdout)
    try:
        config = SandboxConfig.model_validate_json(sys.argv[1])
        tools = ToolSpecs.model_validate_json(sys.argv[2]).tools
        worker = SandboxWorker(config, tools, channel)
        signal.signal(signal.SIGALRM, worker.sigalrm_handler)
        signal.signal(signal.SIGINT, worker.sigint_handler)
        signal.signal(signal.SIGTERM, worker.sigterm_handler)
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
