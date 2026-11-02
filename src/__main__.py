import json
import os
from dotenv import load_dotenv
import fire
from llm.base_llm import LLM_Manager
from llm.data_class import MBPPTaskInput, SolutionOutput, SWEBenchTaskInput
from llm.solution_output import SO_filler


class AgentCLI:
    def agent_swebench(
                       self,
                       task_file: str,
                       output: str,
                       model_name: str,
                       provider_url: str
                       ):
        bench = (30, 300000, 10000, 900000)
        with open(task_file, "r", encoding="utf-8") as f:
            task = SWEBenchTaskInput(**json.load(f))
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
        llm = LLM_Manager(model_name, provider_url, solution_out)

    def agent_mbpp(
                        self,
                        task_file: str,
                        output: str,
                        model_name: str,
                        provider_url: str
                        ):
        bench = (10, 6000, 1500, 120000)
        with open(task_file, "r", encoding="utf-8") as f:
            task = MBPPTaskInput(**json.load(f))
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
        )
        llm = LLM_Manager(model_name, provider_url, solution_out)


def main():
    load_dotenv()
    fire.Fire(AgentCLI)


if __name__ == "__main__":
    main()
