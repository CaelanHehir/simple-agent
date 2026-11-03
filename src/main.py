import json
import os
import sys
from typing import Optional
from dotenv import load_dotenv
import fire
from pydantic import ValidationError
from llm.base_llm import LLM_Manager
from sandbox.models import SandboxConfig
from sandbox.sandbox import Sandbox
from constants import (
                       DEFAULT_STDIO_MBPP_SERVER,
                       DEFAULT_STDIO_SWE_SERVER,
                       MBPP_REQUIRED_TOOLS,
                       SWEBENCH_REQUIRED_TOOLS
                      )
from llm.data_class import MBPPTaskInput, SolutionOutput, SWEBenchTaskInput


HELP_TEXT = """Usage:
  python -m src <command> --task_file=<path> --output=<path> \\
      --model_name=<model> --provider_url=<url>

Commands:
  agent_swebench    Run the agent on a SWE-bench task
  agent_mbpp        Run the agent on an MBPP task

Required Arguments:
  --task_file       Path to the input task JSON file
                    (e.g., task_mbpp.json or task_swebench.json)
  --output          Path where the SolutionOutput JSON will be saved
                    (e.g., solution.json)
  --model_name      LLM model identifier
                    (e.g., openai/gpt-oss-120b)
  --provider_url    Base URL of the LLM API provider
                    (e.g., https://api.groq.com/openai/v1)

Examples:
  python -m src agent_mbpp \\
      --task_file=task_mbpp.json \\
      --output=solution_mbpp.json \\
      --model_name="openai/gpt-oss-120b" \\
      --provider_url="https://api.groq.com/openai/v1"

  python -m src agent_swebench \\
      --task_file=task_swebench.json \\
      --output=solution_swe.json \\
      --model_name="qwen/qwen3-235b-a22b-2507" \\
      --provider_url="https://openrouter.ai/api/v1"
"""


class AgentCLI:
    """CLI for running Agent Smith on MBPP and SWE-bench tasks."""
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

    def _load_task(self, task_file: str, model_cls):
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

    def agent_swebench(
        self,
        task_file: Optional[str] = None,
        output: Optional[str] = None,
        model_name: Optional[str] = None,
        provider_url: Optional[str] = None,
    ):
        """Run the agent on a SWE-bench task.

        Example:
            python -m src agent_swebench --task_file=task_swebench.json \\
                --output=solution.json --model_name="openai/gpt-oss-120b" \\
                --provider_url="https://api.groq.com/openai/v1"
        """
        try:
            self._validate_args(task_file, output, model_name, provider_url)
            bench = (30, 300000, 10000, 900000)
            task = self._load_task(task_file, SWEBenchTaskInput)
            solution_out = SolutionOutput(
                task_id=task.instance_id,
                benchmark="swebench",
                success=False,
                solution="",
                iterations=0,
                total_requests=0,
                total_input_tokens=0,
                total_output_tokens=0,
                total_time_seconds=0.0,
            )
            sandbox = Sandbox(
                SandboxConfig=SandboxConfig(),
                required_tools=SWEBENCH_REQUIRED_TOOLS,
                mcp_server=DEFAULT_STDIO_SWE_SERVER
            )
            llm = LLM_Manager(model_name, provider_url, solution_out)
            with open(output, "w", encoding="utf-8") as f:
                json.dump(
                    llm.so_out.model_dump(),
                    f,
                    indent=4,
                    ensure_ascii=False,
                )
        except (ValueError, FileNotFoundError, OSError) as e:
            print(f"[Argument Error] {e}", file=sys.stderr)
            sys.exit(1)

    def agent_mbpp(
        self,
        task_file: Optional[str] = None,
        output: Optional[str] = None,
        model_name: Optional[str] = None,
        provider_url: Optional[str] = None,
    ):
        """Run the agent on an MBPP task.

        Example:
            python -m src agent_mbpp --task_file=task_mbpp.json \\
                --output=solution.json --model_name="openai/gpt-oss-120b" \\
                --provider_url="https://api.groq.com/openai/v1"
        """
        try:
            self._validate_args(task_file, output, model_name, provider_url)
            bench = (10, 6000, 1500, 120000)
            task = self._load_task(task_file, MBPPTaskInput)
            solution_out = SolutionOutput(
                task_id=str(task.task_id),
                benchmark="mbpp",
                success=False,
                solution="",
                iterations=0,
                total_requests=0,
                total_input_tokens=0,
                total_output_tokens=0,
                total_time_seconds=0.0,
                steps=[],
            )
            sandbox = Sandbox(
                SandboxConfig=SandboxConfig(),
                required_tools=MBPP_REQUIRED_TOOLS,
                mcp_server=DEFAULT_STDIO_MBPP_SERVER
            )
            llm = LLM_Manager(model_name, provider_url, solution_out)67
            with open(output, "w", encoding="utf-8") as f:
                json.dump(
                    llm.so_out.model_dump(),
                    f,
                    indent=4,
                    ensure_ascii=False,
                )
        except (ValueError, FileNotFoundError, OSError) as e:
            print(f"[Argument Error] {e}", file=sys.stderr)
            sys.exit(1)


def main() -> None:
    load_dotenv()
    if "-h" in sys.argv or "--help" in sys.argv or len(sys.argv) == 1:
        print(HELP_TEXT)
        sys.exit(0)
    try:
        fire.Fire(AgentCLI)
    except (TypeError, fire.core.FireError) as e:
        print(
            f"[CLI Error] Invalid command or arguments: {e}\n"
            "Run with --help to see usage and examples.",
            file=sys.stderr,
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
