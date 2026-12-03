import json
import os
import shlex
import signal
import sys
from types import FrameType
from typing import Any, Optional
from pydantic import ValidationError
from src.llm.base_llm import LLM_Manager
from src.sandbox.loader import load_sandbox_config
from src.sandbox.parent.sandbox import Sandbox
from src.constants import (
    DEFAULT_STDIO_MBPP_SERVER,
    DEFAULT_STDIO_SWE_SERVER,
    BENCH_MBPP,
    BENCH_SWE,
)
from src.llm.prompts import (
    MBPP_SYSTEM_PROMPT,
    MBPP_USER_PROMPT_TEMPLATE,
    SWEBENCH_SYSTEM_PROMPT,
    SWEBENCH_USER_PROMPT,
)
from src.llm.data_class import MBPPTaskInput, SolutionOutput, SWEBenchTaskInput
from src.docker_comp.docker_create import Docker

MBPP_CONFIG_PATH = "configs/mbpp.json"
SWEBENCH_CONFIG_PATH = "configs/swebench.json"


def _handle_sigterm(signum: int, _frame: FrameType | None) -> None:
    """Convert SIGTERM into SystemExit so finally/context cleanups run."""
    raise SystemExit(128 + signum)


def install_sigterm_handler() -> None:
    """Register the graceful SIGTERM handler for external timeouts."""
    signal.signal(signal.SIGTERM, _handle_sigterm)


class AgentCLI:
    """CLI for running Agent Smith on MBPP and SWE-bench tasks."""

    def _resolve_model_and_provider(
        self,
        model_name: Optional[str],
        provider_url: Optional[str],
    ) -> tuple[str, str]:
        """Resolve model_name and provider_url from args, env, or defaults."""
        url = (
            provider_url
            or os.getenv("PROVIDER_URL")
            or os.getenv("LLM_PROVIDER_URL")
        )
        model = (
            model_name
            or os.getenv("MODEL_NAME")
            or os.getenv("LLM_MODEL")
        )
        if not url:
            if os.getenv("OPENROUTER_API_KEY") or os.getenv("OPEN_API_KEY"):
                url = "https://openrouter.ai/api/v1"
            elif os.getenv("GROQ_API_KEY"):
                url = "https://api.groq.com/openai/v1"
            elif os.getenv("GEMINI_API_KEY"):
                url = (
                    "https://generativelanguage.googleapis.com/v1beta/openai/"
                )
            else:
                url = "https://openrouter.ai/api/v1"
        if not model:
            low = url.lower()
            if "groq" in low:
                model = "qwen/qwen3.8-27b"
            elif "googleapis" in low or "gemini" in low:
                model = "gemini-3.5-flash-lite"
            else:
                model = "baidu/ernie-5.5-flash-preview:free"
        return model, url

    def _validate_args(
        self,
        task_file: Optional[str],
        output: Optional[str],
        model_name: Optional[str],
        provider_url: Optional[str],
    ) -> None:
        missing = [
            name
            for name, val in [
                ("task_file", task_file),
                ("output", output),
                ("model_name", model_name),
                ("provider_url", provider_url),
            ]
            if not isinstance(val, str) or not val.strip()
        ]
        if missing:
            missing_str = ", ".join(missing)
            raise ValueError(
                f"Missing or invalid required argument(s): {missing_str}"
            )

        assert task_file is not None
        assert output is not None
        assert provider_url is not None

        if not os.path.exists(task_file):
            raise FileNotFoundError(f"Task file not found: '{task_file}'")
        if not os.path.isfile(task_file):
            raise ValueError(f"Task path is not a file: '{task_file}'")

        if os.path.isdir(output):
            raise ValueError(
                f"Output path '{output}' is a directory, expected a file path"
            )
        output_dir = os.path.dirname(os.path.abspath(output))
        if not os.path.exists(output_dir):
            raise FileNotFoundError(
                f"Output directory does not exist: '{output_dir}'"
            )

        if not provider_url.startswith(("http://", "https://")):
            raise ValueError(
                f"Invalid provider_url '{provider_url}': "
                "must start with 'http://' or 'https://'"
            )

    def _load_task(self, task_file: str, model_cls: type[Any]) -> Any:
        try:
            with open(task_file, "r", encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            raise ValueError(
                f"Invalid JSON in task file '{task_file}': "
                f"{e.msg} (line {e.lineno})"
            ) from e
        except OSError as e:
            raise OSError(f"Cannot read task file '{task_file}': {e}") from e

        if not isinstance(data, dict):
            raise ValueError(
                f"Task file '{task_file}' must contain a JSON object"
            )

        try:
            return model_cls(**data)
        except ValidationError as e:
            errors = "; ".join(
                f"{'.'.join(str(loc) for loc in err['loc'])}: {err['msg']}"
                for err in e.errors()
            )
            raise ValueError(
                f"Invalid task format in '{task_file}' "
                f"for {model_cls.__name__}: {errors}"
            ) from e

    def prompt(self, bench: str) -> None:
        if bench == "mbpp":
            self.prompt_sys = MBPP_SYSTEM_PROMPT.replace(
                "{{TOOLS_MANUAL}}", self.sandbox.manual
            )
            self.prompt_user = MBPP_USER_PROMPT_TEMPLATE.format(
                task_description=self.task.task_definition,
                test_list=self.task.test_list,
            )
        elif bench == "swebench":
            self.prompt_sys = SWEBENCH_SYSTEM_PROMPT.replace(
                "{{TOOLS_MANUAL}}", self.sandbox.manual
            )
            self.prompt_user = SWEBENCH_USER_PROMPT.format(
                problem_statement=self.task.problem_statement,
                eval_script=self.task.eval_script,
                hints_text=self.task.hints_text,
            )

    def agent_swebench(
        self,
        task_file: Optional[str] = None,
        output: Optional[str] = None,
        model_name: Optional[str] = None,
        provider_url: Optional[str] = None,
        max_iterations: Optional[int] = None,
    ) -> None:
        """Run the agent on a SWE-bench task.

        Example:
            python -m src.main agent_swebench --task_file=task_swebench.json \\
                --output=solution.json --model_name="openai/gpt-oss-120b" \\
                --provider_url="https://api.groq.com/openai/v1"
        """
        install_sigterm_handler()
        try:
            self.init_agent(
                task_file,
                output,
                model_name,
                provider_url,
                SWEBenchTaskInput,
                "swebench",
                SWEBENCH_CONFIG_PATH,
                DEFAULT_STDIO_SWE_SERVER,
            )
            try:
                with self.sandbox:
                    self.llm.agent_loop(
                        BENCH_SWE,
                        self.sandbox.execute,
                        max_iterations=max_iterations,
                    )
            finally:
                if output and hasattr(self, "llm"):
                    self.output(self.llm, output)
                self.docker.exit_docker()
        except (ValueError, FileNotFoundError, OSError) as e:
            print(f"[Argument Error] {e}", file=sys.stderr)
            sys.exit(1)

    def agent_mbpp(
        self,
        task_file: Optional[str] = None,
        output: Optional[str] = None,
        model_name: Optional[str] = None,
        provider_url: Optional[str] = None,
        max_iterations: Optional[int] = None,
    ) -> None:
        """Run the agent on an MBPP task.

        Example:
            python -m src.main agent_mbpp --task_file=task_mbpp.json \\
                --output=solution.json --model_name="openai/gpt-oss-120b" \\
                --provider_url="https://api.groq.com/openai/v1"
        """
        install_sigterm_handler()
        try:
            self.init_agent(
                task_file,
                output,
                model_name,
                provider_url,
                MBPPTaskInput,
                "mbpp",
                MBPP_CONFIG_PATH,
                DEFAULT_STDIO_MBPP_SERVER,
            )
            try:
                with self.sandbox:
                    self.llm.agent_loop(
                        BENCH_MBPP,
                        self.sandbox.execute,
                        max_iterations=max_iterations,
                    )
            finally:
                if output and hasattr(self, "llm"):
                    self.output(self.llm, output)

        except (ValueError, FileNotFoundError, OSError) as e:
            print(f"[Argument Error] {e}", file=sys.stderr)
            sys.exit(1)

    def output(self, llm: LLM_Manager, output: str) -> None:
        with open(output, "w", encoding="utf-8") as f:
            json.dump(
                llm.so_out.model_dump(),
                f,
                indent=4,
                ensure_ascii=False,
            )

    def init_agent(
        self,
        task_file: Optional[str],
        output: Optional[str],
        model_name: Optional[str],
        provider_url: Optional[str],
        taskinput: type[Any],
        bench: str,
        config_path: str,
        server: str,
    ) -> None:
        model_name, provider_url = self._resolve_model_and_provider(
            model_name, provider_url
        )
        self._validate_args(task_file, output, model_name, provider_url)
        assert task_file is not None
        assert model_name is not None
        assert provider_url is not None
        self.task = self._load_task(task_file, taskinput)
        if bench == "mbpp":
            self.solution_out = SolutionOutput(
                task_id=str(self.task.task_id),
                benchmark=bench,
                success=False,
                solution="",
                iterations=0,
                total_requests=0,
                total_input_tokens=0,
                total_output_tokens=0,
                total_time_seconds=0.0,
                steps=[],
            )
        else:
            self.solution_out = SolutionOutput(
                task_id=str(self.task.instance_id),
                benchmark=bench,
                success=False,
                solution="",
                iterations=0,
                total_requests=0,
                total_input_tokens=0,
                total_output_tokens=0,
                total_time_seconds=0.0,
                steps=[],
            )
            self.docker = Docker(self.task.docker_image, self.task.eval_script)
        try:
            config = load_sandbox_config(config_path)
            self.sandbox = Sandbox(
                config=config,
                mcp_server=shlex.split(server),
            )
            self.prompt(bench)
            self.llm = LLM_Manager(
                model_name,
                provider_url,
                self.solution_out,
                self.prompt_sys,
                self.prompt_user,
            )
        except BaseException:
            if hasattr(self, "sandbox"):
                self.sandbox.close()
            if bench != "mbpp" and hasattr(self, "docker"):
                self.docker.exit_docker()
            raise
