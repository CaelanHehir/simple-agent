import docker
import os
from src.constants import TESTBED_PATH
import shutil


class Docker:
    def __init__(self, dck_img: str, eval_script: str):
        self.client = docker.from_env()
        self.container = None
        self.init_docker(dck_img, eval_script)

    def init_docker(self, dck_img, eval_script):
        if os.path.isdir(TESTBED_PATH):
            shutil.rmtree(TESTBED_PATH)
        os.makedirs(TESTBED_PATH)
        with open(f"{TESTBED_PATH}/eval.sh", "w", encoding="utf-8") as f:
            f.write(eval_script.replace("set -uxo pipefail", "set -uo pipefail"))
        # detache permet de lancer le cont en tache de fond et on lui met une commande qui while True
        self.container = self.client.containers.run(
            image=dck_img,
            detach=True,
            platform="linux/amd64",
            command="tail -f /dev/null",
            volumes={TESTBED_PATH: {"bind": "/tnc/testbed", "mode": "rw"}}
        )
        try:
            self.container.exec_run(["bash", "-c",
                                     "mv /tnc/testbed/eval.sh /eval.sh && chmod +x /eval.sh && cp -a /testbed/. /tnc/testbed/ && "
                                     "rm -rf /testbed && ln -s /tnc/testbed /testbed && "
                                     "git -C /testbed config core.fileMode false"])
        except BaseException:
            self.exit_docker()
            raise
        os.environ["DOCKER_CONTAINER_ID"] = self.container.id
        os.environ["TESTBED_PATH"] = TESTBED_PATH

    def exit_docker(self):
        if self.container is not None:
            try:
                self.container.remove(force=True)
            except Exception:
                pass
            self.container = None
