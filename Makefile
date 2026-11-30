# Variables
SRC		= src
DEBUG	= pdb
GREEN	= \033[32m
BOLD	= \033[1m
BLUE	= \033[34m
CYAN	= \033[36m
RES		= \033[0m

# Rules
all:
	@printf "\n$(BLUE)===== AGENT SMITH =====$(RES)\n\n"
	@printf "Here is the list of allowed commands:\n"
	@printf "  - $(CYAN)make install$(RES): install all the dependencies of the project.\n"
	@printf "  - $(CYAN)make clean$(RES): clean temp files and cache.\n"
	@printf "  - $(CYAN)make lint$(RES): run flake8 and mypy.\n"
	@printf "  - $(CYAN)make lint-strict$(RES): same as lint but with --strict flag for mypy.\n\n"


install:
	@printf "$(GREEN)--> Installing all dependencies...$(RES)\n"
	@uv sync
	@printf "$(GREEN)--> All dependencies successfully installed !$(RES)\n"

clean:
	@rm -rf ./src/__pycache__
	@rm -rf ./src/**/__pycache__
	@rm -rf .venv
	@rm -rf .mypy_cache
	@printf "$(GREEN)--> Successfully deleted .venv$(RES)\n"
	@printf "$(GREEN)--> Successfully deleted .mypy_cache$(RES)\n"
	@printf "$(GREEN)--> Successfully deleted ./src/__pycache__$(RES)\n"
	@printf "$(GREEN)--> Successfully deleted ./src/**/__pycache__$(RES)\n"

lint:
	@printf "Starting flake8 and mypy tests...\n"
	@uv run flake8 .
	@uv run mypy . --warn-return-any --warn-unused-ignores --ignore-missing-imports --disallow-untyped-defs --check-untyped-defs

lint-strict:
	@printf "Starting flake8 and mypy strict tests...\n"
	@uv run flake8 .
	@uv run mypy . --strict

.PHONY:
	install clean lint lint-strict
