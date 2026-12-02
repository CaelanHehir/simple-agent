# Variables
SRC		= src
DEBUG	= pdb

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

# Linux test container: the repo is shared live at /app; the Linux venv lives
# in /tmp/venv (never in ./.venv, which holds the macOS one)
LINUX_IMAGE	= ghcr.io/astral-sh/uv:python3.10-bookworm-slim
# run at container start: git is missing from the image, and the exam script
# (set -e) dies silently on `git init` / `git commit` before test 7; identity
# for the commit; the mounted repo isn't owned by the container's user
LINUX_SETUP	= apt-get update -qq > /dev/null && apt-get install -y -qq git > /dev/null \
	&& git config --global user.name test \
	&& git config --global user.email test@test \
	&& git config --global --add safe.directory '*'

# Rules
all:
	@printf "\n$(BLUE)===== AGENT SMITH =====$(RES)\n\n"
	@printf "Here is the list of allowed commands:\n"
	@printf "  - $(CYAN)make install$(RES): install all the dependencies of the project.\n"
	@printf "  - $(CYAN)make clean$(RES): clean temp files and cache.\n"
	@printf "  - $(CYAN)make lint$(RES): run flake8 and mypy.\n"
	@printf "  - $(CYAN)make lint-strict$(RES): same as lint but with --strict flag for mypy.\n"
	@printf "  - $(CYAN)make tests$(RES): run the pytest unit and integration test suite.\n"
	@printf "  - $(CYAN)make linux_test_container$(RES): open a Linux shell (Docker) with the repo in /app.\n\n"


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

linux_test_container:
	@docker info > /dev/null 2>&1 || { printf "Docker is not running: start Docker Desktop first.\n"; exit 1; }
	@printf "$(GREEN)--> Linux shell, repo in /app. Run 'uv sync' first, then e.g.:$(RES)\n"
	@printf "    cat exams/sandbox_tests/test_memory.py | uv run sandbox exams/sandbox_tests/sandbox_config_resources.json\n"
	@docker run --rm -it -v "$(CURDIR)":/app -w /app -e UV_PROJECT_ENVIRONMENT=/tmp/venv $(LINUX_IMAGE) \
		bash -c "$(LINUX_SETUP) && exec bash"

.PHONY: all install clean lint lint-strict tests linux_test_container
