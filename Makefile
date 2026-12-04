# Variables
GREEN	= \033[32m
YELLOW	= \033[33m
RED		= \033[31m
BOLD	= \033[1m
BLUE	= \033[34m
CYAN	= \033[36m
RES		= \033[0m
RESET	= $(RES)
SUCCESS	= $(BOLD)$(GREEN)
TRASH	= .venv .mypy_cache .pytest_cache ./src/__pycache__ ./src/*/__pycache__ ./src/*/*/__pycache__ ./tests/__pycache__

# Lima test VM for macOS
LIMA_VM		= agent-smith
LIMA_CONFIG	= configs/lima_test_vm.yaml
RANK_DIR	= $(abspath $(CURDIR)/..)
LIMA_MOUNTS	= [{"location": "$(CURDIR)", "mountPoint": "/app", "writable": true}, \
	{"location": "$(RANK_DIR)/moulinette", "mountPoint": "/moulinette", "writable": true}, \
	{"location": "$(RANK_DIR)/exams", "mountPoint": "/exams", "writable": true}, \
	{"location": "$(RANK_DIR)/evaluations", "mountPoint": "/evaluations", "writable": true}]

# Rules
all:
	@printf "\n$(BLUE)===== AGENT SMITH =====$(RES)\n\n"
	@printf "Here is the list of allowed commands:\n"
	@printf "  - $(CYAN)make install$(RES): install all the dependencies of the project.\n"
	@printf "  - $(CYAN)make clean$(RES): clean temp files and cache.\n"
	@printf "  - $(CYAN)make lint$(RES): run flake8 and mypy.\n"
	@printf "  - $(CYAN)make lint-strict$(RES): same as lint but with --strict flag for mypy.\n"
	@printf "  - $(CYAN)make tests$(RES): run the pytest unit and integration test suite.\n"
	@printf "  - $(CYAN)make lima_test_vm$(RES): open a shell in a Linux VM (Lima) to run the exam scripts.\n\n"


install:
	@printf "$(GREEN)--> Installing all dependencies...$(RES)\n"
	@uv sync
	@printf "$(GREEN)--> All dependencies successfully installed !$(RES)\n"

clean:
	@printf "$(YELLOW)Initiating cleanup operation...$(RESET)\n"
	@found=0; \
	for i in $(TRASH); do \
		if [ -d "$$i" ]; then \
			printf " - Removed directory $(RED)'%s'$(RESET)\n" "$$i"; \
			found=1; \
		elif [ -e "$$i" ]; then \
			printf " - Removed file $(RED)'%s'$(RESET)\n" "$$i"; \
			found=1; \
		fi; \
	done; \
	if [ $$found -eq 0 ]; then \
		printf "$(GREEN)Nothing to clean :)$(RESET)\n"; \
	fi
	@rm -rf $(TRASH)
	@printf "$(SUCCESS)\nCleanup complete!$(RESET)\n"

lint:
	@printf "Running flake8 and mypy tests...\n"
	@uv run flake8 .
	@uv run mypy . --warn-return-any --warn-unused-ignores --ignore-missing-imports --disallow-untyped-defs --check-untyped-defs

lint-strict:
	@printf "Starting flake8 and strict mypy tests...\n"
	@uv run flake8 .
	@uv run mypy . --strict

tests:
	@printf "$(GREEN)Running test suite...$(RES)\n"
	@uv run pytest -v

# first run creates the VM (downloads Ubuntu, installs docker: a few minutes);
# mounts are fixed at creation: `limactl delete -f $(LIMA_VM)` to apply changes
lima_vm:
	@command -v limactl > /dev/null || { printf "Lima is not installed: brew install lima\n"; exit 1; }
	@limactl list -q 2>/dev/null | grep -qx "$(LIMA_VM)" \
		|| limactl create --name=$(LIMA_VM) --tty=false --set '.mounts = $(LIMA_MOUNTS)' $(LIMA_CONFIG)
	@[ "$$(limactl list --format '{{.Status}}' $(LIMA_VM))" = Running ] || limactl start $(LIMA_VM)
	@printf "$(GREEN)--> Linux VM, repo in /app, ../moulinette in /moulinette, ../exams in /exams.$(RES)\n"
	@printf "$(GREEN)    Venvs persist across restarts. First time: 'uv sync' in /app, 'uv sync --python 3.12' in /moulinette. Then e.g.:$(RES)\n"
	@printf "    /exams/exam_mbpp.sh --student-path . --moulinette-path /moulinette --env-file .env\n"
	@printf "$(GREEN)    Stop the VM with 'limactl stop $(LIMA_VM)'.$(RES)\n"
	@limactl shell --workdir /app $(LIMA_VM)

.PHONY: all install clean lint lint-strict tests lima_test_vm
