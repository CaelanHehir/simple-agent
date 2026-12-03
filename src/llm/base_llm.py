import os
from typing import Any, Callable, Sequence
from dotenv import load_dotenv
from openai import OpenAI
import openai
from datetime import datetime
from src.llm.data_class import SolutionOutput, StepMetrics
import time
from src.llm.formatting import multi_formatter
from src.sandbox.models import ExecutionResult, Outcome


class LLM_Manager:
    def __init__(
        self,
        name: str,
        base_url: str,
        solution_out: SolutionOutput,
        pr_sys: str,
        pr_us: str,
    ) -> None:
        self.base_url = base_url
        self.so_out = solution_out
        self.pr_sys = pr_sys
        self.pr_us = pr_us
        self.context = ""
        self.history: list[dict[str, str]] = []
        self.list_step: list[StepMetrics] = []
        self.step = 1
        self.retries = 0
        self.step_retries = 0
        self.last_error: str | None = None
        self.in_tk = 0
        self.ou_tk = 0
        self.key_try = 0
        self.backoff_rounds = 0
        self.clock = datetime.now()
        self.current_idx = 0
        self.get_keys_from_url()
        if len(self.api_keys) == 0:
            raise (ValueError("No api key found for this provider"))
        self._init_client()
        self.name = name
        self.current = [self.step, self.in_tk, self.ou_tk, self.clock]

    def get_keys_from_url(self) -> None:
        load_dotenv(override=True)
        url = self.base_url.lower()
        if "groq" in url:
            raw = os.getenv("GROQ_API_KEY")
        elif "openrouter" in url:
            raw = os.getenv("OPENROUTER_API_KEY") or os.getenv("OPEN_API_KEY")
        elif "googleapis" in url or "gemini" in url:
            raw = os.getenv("GEMINI_API_KEY")
        elif "mistral" in url:
            raw = os.getenv("MISTRAL_API_KEY")
        elif "cerebras" in url:
            raw = os.getenv("CEREBRAS_API_KEY")
        elif "github" in url or "inference.ai.azure" in url:
            raw = os.getenv("GITHUB_API_KEY")
        else:
            raw = os.getenv("LLM_API_KEY")
        if not raw:
            raise ValueError("No api key found for this provider")
        self.api_keys = [k.strip() for k in raw.split(",") if k.strip()]

    def _init_client(self) -> None:
        if self.key_try == len(self.api_keys):
            raise KeyError()
        try:
            self.client = OpenAI(
                base_url=self.base_url,
                api_key=self.api_keys[self.current_idx],
                max_retries=0,
                timeout=60.0,
            )
        except openai.AuthenticationError:
            self.rotate_key()

    def rotate_key(self) -> None:
        # rotate la clee api et re initialise le client
        self.key_try += 1
        self.current_idx = (self.current_idx + 1) % len(self.api_keys)
        self._init_client()

    def _remaining_seconds(self, bench: Sequence[int]) -> float:
        elapsed_ms = (datetime.now() - self.clock).total_seconds() * 1000
        return max(0.0, (float(bench[3]) - elapsed_ms) / 1000.0)

    def _build_messages(self) -> list[dict[str, str]]:
        messages: list[dict[str, str]] = [
            {"role": "system", "content": self.pr_sys},
            {"role": "user", "content": self.pr_us},
        ]
        # Keep the last 4 turns (8 messages) verbatim; compact older obs
        keep_full_from = max(0, len(self.history) - 8)
        for idx, msg in enumerate(self.history):
            if idx < keep_full_from and msg["role"] == "user":
                text = msg["content"]
                if len(text) > 300:
                    text = text[:260].rstrip() + "\n...[older obs compacted]"
                messages.append({"role": "user", "content": text})
            else:
                messages.append(msg)
        return messages

    def _is_reasoning_model(self) -> bool:
        name = self.name.lower()
        markers = (
            "gpt-oss", "qwen3", "deepseek-r1", "qwq", "ernie", "o1", "o3", "o4"
        )
        return any(m in name for m in markers)

    def generate_response(self, context: str, bench: Sequence[int]) -> str:
        if self.stop(bench) or self.key_try == len(self.api_keys):
            raise KeyError()
        try:
            start_time = time.perf_counter()
            mess: Any = self._build_messages()
            remaining_out = max(1, bench[2] - self.ou_tk)
            req_kwargs: dict[str, Any] = {
                "model": self.name,
                "messages": mess,
                "max_tokens": min(1500, remaining_out),
                "stop": ["<end_code>", "Observation:"],
            }
            if self._is_reasoning_model():
                req_kwargs["reasoning_effort"] = "low"
            response = self.client.chat.completions.create(**req_kwargs)
            content = response.choices[0].message.content or ""
            in_tok = response.usage.prompt_tokens if response.usage else 0
            out_tok = (
                response.usage.completion_tokens if response.usage else 0
            )
            self.in_tk += in_tok
            self.ou_tk += out_tok
            end_time = time.perf_counter()
            self.list_step.append(
                StepMetrics(
                    step=self.step,
                    retries=self.step_retries,
                    llm_output=content,
                    sandbox_input=context,
                    sandbox_output=context,
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    api_url=self.base_url,
                    model_name=self.name,
                    request_time_ms=(end_time - start_time) * 1000
                )
            )
            self.step += 1
            self.step_retries = 0
            self.key_try = 0
            self.backoff_rounds = 0
            if len(self.api_keys) > 1:
                self.current_idx = (self.current_idx + 1) % len(self.api_keys)
                self._init_client()
            return content
        except openai.RateLimitError as e:
            self.retries += 1
            self.step_retries += 1
            self.last_error = f"{type(e).__name__}: {e}"
            print(
                f"[Rotation] Key #{self.current_idx + 1}/{len(self.api_keys)} "
                f"rate-limited ({type(e).__name__}: {e})"
            )
            if (
                self.key_try + 1 >= len(self.api_keys)
                and self.backoff_rounds < 3
            ):
                rem = self._remaining_seconds(bench)
                wait = min(15.0 * (self.backoff_rounds + 1), rem - 5.0)
                if wait > 1.0:
                    self.backoff_rounds += 1
                    print(f"[Backoff] All keys limited; waiting {wait:.0f}s")
                    time.sleep(wait)
                    self.key_try = 0
                    self.current_idx = (
                        (self.current_idx + 1) % len(self.api_keys)
                    )
                    self._init_client()
                    return self.generate_response(context, bench)
            time.sleep(1.5)
            self.rotate_key()
            return self.generate_response(context, bench)
        except (
            openai.BadRequestError,
            openai.APIConnectionError,
            openai.APITimeoutError,
            openai.APIStatusError,
        ) as e:
            self.last_error = f"{type(e).__name__}: {e}"
            print(
                f"[Rotation] Key #{self.current_idx + 1}/{len(self.api_keys)} "
                f"failed ({type(e).__name__}: {e}), rotating..."
            )
            if getattr(e, "status_code", None) == 413 and self.history:
                del self.history[:2]
            self.rotate_key()
            self.retries += 1
            self.step_retries += 1
            return self.generate_response(context, bench)

    def stop(self, bench: Sequence[int]) -> bool:
        elapsed_ms = (datetime.now() - self.clock).total_seconds() * 1000
        return (
            self.step > bench[0]
            or self.in_tk >= bench[1]
            or self.ou_tk >= bench[2] - 50
            or elapsed_ms >= bench[3] - 5000
        )

    def build_context_prompt(
        self,
        raw_output: str,
        sandbox_res: ExecutionResult,
        bench: Sequence[int] | None = None,
    ) -> str:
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
        if bench is not None and (
            self.step >= bench[0] - 2
            or self.ou_tk >= int(bench[2] * 0.8)
        ):
            observation += (
                "\n[Budget low: few turns or output tokens left. "
                "Verify and call final_answer() now.]"
            )

        assistant_text = raw_output.strip() or "(empty response)"
        self.history.append({"role": "assistant", "content": assistant_text})
        self.history.append({
            "role": "user",
            "content": f"Observation:\n{observation}",
        })
        return observation

    def agent_loop(
        self,
        bench: Sequence[int],
        sandbox: Callable[[str], ExecutionResult],
        max_iterations: int | None = None,
    ) -> None:
        if max_iterations is not None:
            if max_iterations < 1:
                raise ValueError("max_iterations must be >= 1")
            bench = (min(max_iterations, bench[0]), bench[1], bench[2],
                     bench[3])
        sandbox_res = None
        try:
            while not self.stop(bench):
                try:
                    raw = self.generate_response(self.context, bench)
                except KeyError:
                    if not self.last_error:
                        self.last_error = "All API keys exhausted"
                    break
                print('\n' + f"LLM output: {raw}")
                res = multi_formatter(raw)
                if not res.interpreted:
                    code_str = ""
                    sandbox_res = ExecutionResult(
                        outcome=Outcome.COMPILE,
                        llm_feedback=(
                            "No valid code block was found in your response. "
                            "Reply with a ```python ... ```<end_code> block."
                        ),
                    )
                else:
                    code_str = str(res)
                    if 'final_answer("")' in code_str:
                        code_str = code_str.replace(
                            'final_answer("")', 'final_answer(get_patch())'
                        )
                    if self.list_step:
                        self.list_step[-1].sandbox_input = code_str
                    sandbox_res = sandbox(code_str)
                    if res.malformed_input:
                        note = (
                            "\n[Note: your code block was malformed "
                            "(e.g. missing <end_code> or fence) but was "
                            "interpreted anyway. Use ```python ... "
                            "```<end_code>.]"
                        )
                        sandbox_res = sandbox_res.model_copy(
                            update={
                                "llm_feedback": (
                                    sandbox_res.llm_feedback + note
                                )
                            }
                        )
                if sandbox_res.final_answer:
                    if (
                        self.so_out.benchmark == "swebench"
                        and not sandbox_res.final_answer.lstrip().startswith(
                            "diff --git"
                        )
                    ):
                        sandbox_res = ExecutionResult(
                            outcome=Outcome.RUNTIME,
                            llm_feedback=(
                                "Rejected final_answer: no git diff found. "
                                "Edit the source files first before calling "
                                "final_answer(get_patch())."
                            ),
                        )
                    else:
                        self.build_context_prompt(raw, sandbox_res, bench)
                        if self.list_step:
                            self.list_step[-1].sandbox_input = code_str
                            self.list_step[-1].sandbox_output = (
                                sandbox_res.stdout + sandbox_res.llm_feedback
                            )
                        print("finished")
                        break
                self.build_context_prompt(raw, sandbox_res, bench)
                if self.list_step:
                    self.list_step[-1].sandbox_input = code_str
                    self.list_step[-1].sandbox_output = (
                        sandbox_res.stdout + sandbox_res.llm_feedback
                    )
        finally:
            if (
                (sandbox_res is None or sandbox_res.final_answer is None)
                and self.so_out.benchmark == "swebench"
            ):
                fallback = sandbox("print(get_patch())")
                patch = fallback.stdout.strip()
                if patch.startswith("diff --git"):
                    sandbox_res = fallback.model_copy(
                        update={"final_answer": fallback.stdout}
                    )
            self.record_solution(sandbox_res)

    def record_solution(
        self,
        sandbox_res: ExecutionResult | None = None,
    ) -> SolutionOutput:
        if sandbox_res and sandbox_res.final_answer is not None:
            self.so_out.success = True
            self.so_out.solution = str(sandbox_res.final_answer)
            self.so_out.error = None
        else:
            self.so_out.success = False
            self.so_out.solution = ""
            self.so_out.error = (
                self.last_error
                or "Stopped before final_answer() (budget or limit reached)"
            )

        self.so_out.iterations = len(self.list_step)
        self.so_out.total_requests = len(self.list_step) + self.retries
        self.so_out.total_input_tokens = self.in_tk
        self.so_out.total_output_tokens = self.ou_tk
        elapsed = (datetime.now() - self.clock).total_seconds()
        self.so_out.total_time_seconds = elapsed
        self.so_out.steps = self.list_step
        self.so_out.system_prompt = self.pr_sys
        return self.so_out
