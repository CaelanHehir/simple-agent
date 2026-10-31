"""
"""

import signal
import sys
from .models import SandboxConfig, ToolSpecs
from .channel import Channel
from .protocol import Code, CODE_ADAPTER
from .worker import SandboxWorker


def main() -> None:
    """
    """

    # setup
    channel = Channel(sys.stdin, sys.stdout)
    config = SandboxConfig.model_validate_json(sys.argv[1])
    tools = ToolSpecs.model_validate_json(sys.argv[2]).tools
    worker = SandboxWorker(config, tools, channel)
    signal.signal(signal.SIGALRM, worker.sigalrm_handler)
    signal.signal(signal.SIGINT, worker.sigint_handler)
    signal.signal(signal.SIGTERM, worker.sigterm_handler)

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
