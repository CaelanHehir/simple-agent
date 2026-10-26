"""
"""

import sys
from .models import SandboxConfig, ExecutionResult
from .protocol import Code
from .worker import SandboxWorker


def main() -> None:
    """
    """

    # read the SandboxConfig and create the worker
    config: SandboxConfig = SandboxConfig.model_validate_json(sys.argv[1])
    worker: SandboxWorker = SandboxWorker(config)

    # save the reference to sys.stdout
    real_stdout = sys.stdout

    while True:
        # read source code from stdin and create Code object
        source: str = sys.stdin.readline()
        if not source:
            sys.exit(1)

        # de-serialize the code object
        code: Code = Code.model_validate_json(source)

        # execute the code
        exec_res: ExecutionResult = worker.execute(
            source=code.source,
            mode=code.mode
        )

        # serialize the ExecutionResult and send to parent
        exec_str: str = exec_res.model_dump_json() + "\n"
        real_stdout.write(exec_str)
        real_stdout.flush()


if __name__ == "__main__":
    main()
