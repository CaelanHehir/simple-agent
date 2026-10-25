"""
Experiment #10: parent Popens a child, waits with a deadline, stops it.
"""

import subprocess
import sys

# child that just loops
SIMPLE_CHILD = "while True: pass"

# child that ignores SIGTERM and swallows every exception (shape B)
RESISTANT_CHILD = """
import signal
signal.signal(signal.SIGTERM, signal.SIG_IGN)
while True:
    try:
        while True:
            pass
    except BaseException:
        pass
"""


def run(label: str, child_code: str, stop: str) -> None:
    """Start a child, wait 1s, then stop it with terminate() or kill()."""

    proc = subprocess.Popen([sys.executable, "-c", child_code])
    try:
        try:
            proc.wait(timeout=1)
        except subprocess.TimeoutExpired:
            print(f"[{label}] timeout, poll() = {proc.poll()}")
            getattr(proc, stop)()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                print(f"[{label}] still alive 2s after {stop}()")
        print(f"[{label}] after {stop}(), poll() = {proc.poll()}")
    finally:
        # never leave an orphan behind
        if proc.poll() is None:
            proc.kill()
            proc.wait()
            print(f"[{label}] cleanup kill(), poll() = {proc.poll()}")


if __name__ == "__main__":
    run("simple", SIMPLE_CHILD, "terminate")
    run("simple", SIMPLE_CHILD, "kill")
    run("resistant", RESISTANT_CHILD, "terminate")
    run("resistant", RESISTANT_CHILD, "kill")
