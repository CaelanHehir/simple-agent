"""
"""

import sys
from .models import SandboxConfig, ExecutionResult
from .channel import Channel
from .protocol import Code, CODE_ADAPTER
from .worker import SandboxWorker


def main() -> None:
    """
    """

    # setup
    channel: Channel = Channel(sys.stdin, sys.stdout)
    config: SandboxConfig = SandboxConfig.model_validate_json(sys.argv[1])
    worker: SandboxWorker = SandboxWorker(config, channel)

    # main worker loop
    while True:
        # read Code from input channel
        code: Code | None = channel.receive(CODE_ADAPTER)
        if code is None:
            sys.exit(0)

        # execute the code
        exec_res: ExecutionResult = worker.execute(
            source=code.source,
            mode=code.mode
        )

        # send the execution result to the output channel
        channel.send(exec_res)


if __name__ == "__main__":
    main()
