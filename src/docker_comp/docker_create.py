import os
import shutil
import subprocess
import sys
import docker
from src.constants import TESTBED_PATH

_WATCHDOG_SCRIPT = (
    "import subprocess, sys; "
    "sys.stdin.read(); "
    "subprocess.run(['docker', 'rm', '-f', sys.argv[1]], "
    "stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)"
)


class Docker:
    def __init__(self, dck_img: str, eval_script: str):
        self.client = docker.from_env()
        self.container = None
        self._watchdog: subprocess.Popen[bytes] | None = None
        self.init_docker(dck_img, eval_script)

    def _start_watchdog(self, container_id: str) -> None:
        """Spawn a detached watchdog that removes the container on pipe EOF
        (e.g. if this process receives SIGKILL)."""
        self._watchdog = subprocess.Popen(
            [sys.executable, "-c", _WATCHDOG_SCRIPT, container_id],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )

    def _stop_watchdog(self) -> None:
        if self._watchdog is not None:
            try:
                self._watchdog.terminate()
                if self._watchdog.stdin is not None:
                    self._watchdog.stdin.close()
                self._watchdog.wait(timeout=3)
            except Exception:
                try:
                    self._watchdog.kill()
                except Exception:
                    pass
            self._watchdog = None

    def init_docker(self, dck_img: str, eval_script: str) -> None:
        if os.path.isdir(TESTBED_PATH):
            shutil.rmtree(TESTBED_PATH)
        os.makedirs(TESTBED_PATH)
        with open(f"{TESTBED_PATH}/eval.sh", "w", encoding="utf-8") as f:
            f.write(
                eval_script.replace("set -uxo pipefail", "set -uo pipefail")
            )
        # Run container in background with a no-op keepalive command
        container = self.client.containers.run(
            image=dck_img,
            detach=True,
            platform="linux/amd64",
            command="tail -f /dev/null",
            volumes={TESTBED_PATH: {"bind": "/tnc/testbed", "mode": "rw"}}
        )
        self.container = container
        self._start_watchdog(container.id)
        setup_cmd = (
            "owner=$(stat -c '%u:%g' /tnc/testbed) && "
            "mv /tnc/testbed/eval.sh /eval.sh && "
            "chmod +x /eval.sh && "
            "cp -a /testbed/. /tnc/testbed/ && "
            "chown -R \"$owner\" /tnc/testbed && "
            "rm -rf /testbed && "
            "ln -s /tnc/testbed /testbed && "
            "git config --global --add safe.directory /tnc/testbed && "
            "git config --global --add safe.directory /testbed && "
            "git -C /testbed config core.fileMode false"
        )
        try:
            # run from / : setup_cmd deletes /testbed, the image's workdir
            exit_code, out = container.exec_run(
                ["bash", "-c", setup_cmd], workdir="/"
            )
            if exit_code != 0:
                raise OSError(
                    f"testbed setup failed (exit {exit_code}): "
                    f"{out.decode(errors='replace').strip()[-500:]}"
                )
        except BaseException:
            self.exit_docker()
            raise
        os.environ["DOCKER_CONTAINER_ID"] = container.id
        os.environ["TESTBED_PATH"] = TESTBED_PATH

    def exit_docker(self) -> None:
        if self.container is not None:
            try:
                self.container.exec_run([
                    "bash", "-c",
                    "chown -R \"$(stat -c '%u:%g' /tnc/testbed)\" /tnc/testbed"
                ])
            except Exception:
                pass
            try:
                self.container.remove(force=True)
            except Exception:
                pass
            self.container = None
        self._stop_watchdog()
