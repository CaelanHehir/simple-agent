import os
import shutil
import docker
from src.constants import TESTBED_PATH


class Docker:
    def __init__(self, dck_img: str, eval_script: str):
        self.client = docker.from_env()
        self.container = None
        self.init_docker(dck_img, eval_script)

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
            container.exec_run(["bash", "-c", setup_cmd])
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
