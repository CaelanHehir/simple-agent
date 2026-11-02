import json
import os
from dotenv import load_dotenv
from openai import OpenAI
import openai
from datetime import datetime
from data_class import StepMetrics, SolutionOutput
import time


class LLM_Manager:
    def __init__(self, name: str, base_url: str, solution_out):
        self.base_url = base_url
        self.sol_out = solution_out
        self.list_step = []
        self.step = 1
        self.prompt_sys = "repond a la question"
        self.retries = 0
        self.in_tk = 0
        self.ou_tk = 0
        self.clock = datetime.now()
        self.current_idx = 0
        self.get_keys_from_url()
        if len(self.api_keys) == 0:
            raise (ValueError("No api key found for this provider"))
        self._init_client()
        self.name = name
        self.current = [self.step, self.in_tk, self.ou_tk, self.clock]

    def get_keys_from_url(self):
        load_dotenv()
        if "groq" in self.base_url:
            raw = os.getenv("GROQ_API_KEY")
        elif "openrouter" in self.base_url:
            raw = os.getenv("OPEN_API_KEY")
        else:
            raise ValueError("No api key found for this provider")
        self.api_keys = [k.strip() for k in raw.split(",") if k.strip()] if raw else []

    def _init_client(self):
        try:
            self.client = OpenAI(
                base_url=self.base_url,
                api_key=self.api_keys[self.current_idx]
            )
        except openai.AuthenticationError as e:
            self.rotate_key()
            self._init_client()

    def rotate_key(self):
        # rotate la clee api et re initialise le client
        self.current_idx = (self.current_idx + 1) % len(self.api_keys)
        self._init_client()

    def generate_response(self, context):
        try:
            start_time = time.perf_counter()
            response = self.client.chat.completions.create(
                model=self.name,
                messages=[
                            {"role": "system", "content": self.prompt_sys},
                            {
                             "role": "user",
                             "content": context
                            },
                        ],
            )
            end_time = time.perf_counter()
            self.list_step.append(
                StepMetrics(
                     step=self.step,
                     retries=self.retries,
                     llm_output=response.choices[0].message.content,
                     sandbox_input=context,
                     sandbox_output=context,
                     input_tokens=response.usage.prompt_tokens,
                     output_tokens=response.usage.completion_tokens,
                     api_url=self.base_url,
                     model_name=self.name,
                     request_time_ms=(end_time - start_time) * 1000
                     )
            )
            with open("steps.json", "w", encoding="utf-8") as f:
                json.dump(
                    [s.model_dump() for s in self.list_step],
                    f,
                    indent=4,
                    ensure_ascii=False,
                )
            self.step += 1
            return response
        except (
                openai.RateLimitError,
                openai.BadRequestError,
                openai.APIConnectionError
                ):
            self.rotate_key()
            self._init_client()
            self.generate_response()
            self.retries += 1

    def stop(self, bench):
        llm_stat = (self.step,
                    self.in_tk,
                    self.ou_tk,
                    self.clock - datetime.now())
        lst = [i > j for i, j in zip(llm_stat, bench)]
        if True in lst:
            return True
        return False

    def agent_loop(self, bench):
        while not self.stop(bench):
            pass
