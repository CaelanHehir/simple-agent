import os
from dotenv import load_dotenv
from openai import OpenAI
import openai
from datetime import datetime
from src.llm.data_class import StepMetrics
import time
from src.formatting import multi_formatter
from src.sandbox.models import ExecutionResult


class LLM_Manager:
    def __init__(self, name: str, base_url: str, solution_out, pr_sys, pr_us):
        self.base_url = base_url
        self.so_out = solution_out
        self.pr_sys = pr_sys
        self.pr_us = pr_us
        self.context = ""
        self.list_step = []
        self.step = 1
        self.retries = 0
        self.in_tk = 0
        self.ou_tk = 0
        self.key_try = 0
        self.clock = datetime.now()
        self.current_idx = 0
        self.get_keys_from_url()
        if len(self.api_keys) == 0:
            raise (ValueError("No api key found for this provider"))
        self._init_client()
        self.name = name
        self.current = [self.step, self.in_tk, self.ou_tk, self.clock]

    def get_keys_from_url(self):
        load_dotenv(override=True)
        if "groq" in self.base_url:
            raw = os.getenv("GROQ_API_KEY")
        elif "openrouter" in self.base_url:
            raw = os.getenv("OPEN_API_KEY")
        else:
            raise ValueError("No api key found for this provider")
        self.api_keys = [k.strip() for k in raw.split(",") if k.strip()] if raw else []

    def _init_client(self):
        if self.key_try == len(self.api_keys):
            raise KeyError()
        try:
            self.client = OpenAI(
                base_url=self.base_url,
                api_key=self.api_keys[self.current_idx],
                max_retries=0
            )
        except openai.AuthenticationError:
            self.rotate_key()

    def rotate_key(self):
        # rotate la clee api et re initialise le client
        self.key_try += 1
        self.current_idx = (self.current_idx + 1) % len(self.api_keys)
        self._init_client()

    def generate_response(self, context, bench):
        if self.stop(bench) or self.key_try == len(self.api_keys):
            raise KeyError()
        try:
            start_time = time.perf_counter()
            if context:
                mess = [
                                {"role": "system", "content": self.pr_sys},
                                {
                                 "role": "user",
                                 "content": self.pr_us + "context: " + context
                                }
                            ]
            else:
                mess = [
                                {"role": "system", "content": self.pr_sys},
                                {
                                 "role": "user",
                                 "content": self.pr_us
                                }
                            ]
            response = self.client.chat.completions.create(
                model=self.name,
                messages=mess,
                reasoning_effort="low"
                )
            self.in_tk += response.usage.prompt_tokens
            self.ou_tk += response.usage.completion_tokens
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
            self.step += 1
            self.key_try = 0
            return response.choices[0].message.content
        except (
                openai.RateLimitError,
                ) as e:
            print(
                f"[Rotation] Clé #{self.current_idx + 1}/{len(self.api_keys)} "
                f"a échoué ({type(e).__name__}: {e}), passage à la suivante..."
            )
            time.sleep(5)
            self.rotate_key()
            return self.generate_response(context, bench)
        except (
                openai.BadRequestError,
                openai.APIConnectionError,
                openai.APIStatusError,
                ) as e:
            print(
                f"[Rotation] Clé #{self.current_idx + 1}/{len(self.api_keys)} "
                f"a échoué ({type(e).__name__}: {e}), passage à la suivante..."
            )
            if getattr(e, "status_code", None) == 413 and context:
                context = context[len(context) // 2:]
                self.context = context
            self.rotate_key()
            self.retries += 1
            return self.generate_response(context, bench)

    def stop(self, bench):
        llm_stat = (self.step,
                    self.in_tk,
                    self.ou_tk,
                    (datetime.now() - self.clock).total_seconds() * 1000)
        lst = [i > j for i, j in zip(llm_stat, bench)]
        if True in lst:
            return True
        return False

    def build_context_prompt(self, raw_output: str,
                             sandbox_res: ExecutionResult) -> str:
        obs_parts = []
        if sandbox_res.stdout:
            obs_parts.append(sandbox_res.stdout.rstrip("\n"))
        if sandbox_res.llm_feedback:
            obs_parts.append(sandbox_res.llm_feedback.rstrip("\n"))
        observation = "\n".join(obs_parts) if obs_parts else "(no output)"
        if len(observation) > 2500:
            observation = (
                observation[:1200]
                + "\n...[truncated]...\n"
                + observation[-1200:]
            )

        step_block = (
            f"\n\n--- Step {self.step - 1} ---\n"
            f"{raw_output.strip()}\n"
            f"Observation:\n{observation}"
        )
        self.context += step_block
        if len(self.context) > 10000:
            self.context = "...[earlier steps truncated]...\n" + self.context[-10000:]
        return self.context

    def agent_loop(self, bench, sandbox):
        sandbox_res = None
        try:
            while not self.stop(bench):
                try:
                    raw = self.generate_response(self.context, bench)
                except KeyError:
                    break
                print('\n' + f"output llm: {raw}")
                res = multi_formatter(raw)
                if "final_answer("")" in str(res):
                    str(res).replace("final_answer("")", "final_answer(get_patch())")
                sandbox_res = sandbox(str(res))
                self.build_context_prompt(raw, sandbox_res)
                if self.list_step:
                    self.list_step[-1].sandbox_input = str(res)
                    self.list_step[-1].sandbox_output = (
                        sandbox_res.stdout + sandbox_res.llm_feedback
                    )
                if sandbox_res.final_answer:
                    print("finished")
                    break
        finally:
            self.record_solution(sandbox_res)

    def record_solution(self, sandbox_res=None):
        if sandbox_res and sandbox_res.final_answer is not None:
            self.so_out.success = True
            self.so_out.solution = str(sandbox_res.final_answer)
        else:
            self.so_out.success = False
            self.so_out.solution = ""

        self.so_out.iterations = len(self.list_step)
        self.so_out.total_requests = len(self.list_step) + self.retries
        self.so_out.total_input_tokens = self.in_tk
        self.so_out.total_output_tokens = self.ou_tk
        self.so_out.total_time_seconds = (datetime.now() - self.clock).total_seconds()
        self.so_out.steps = self.list_step
        self.so_out.system_prompt = self.pr_sys
        return self.so_out
