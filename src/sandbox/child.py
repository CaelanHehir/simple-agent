"""
"""

import sys
from .models import SandboxConfig
from .channel import Channel
from .protocol import Code, CODE_ADAPTER
from .worker import SandboxWorker


def main() -> None:
    """
    """

    # setup
    channel = Channel(sys.stdin, sys.stdout)
    config = SandboxConfig.model_validate_json(sys.argv[1])
    worker = SandboxWorker(config, channel)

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
