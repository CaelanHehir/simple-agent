import os
from dotenv import load_dotenv
from openai import OpenAI
import openai
from pydantic import BaseModel, Field


class Step(BaseModel):
    step: int = Field(..., ge=1, description="Numéro de l'étape")
    llm_output: str = Field(..., description="Sortie brute générée par le LLM")
    sandbox_input: str = Field(..., description="Commande ou code envoyé au sandbox")
    sandbox_output: str = Field(..., description="Résultat retourné par le sandbox")
    retries: int = Field(default=0, ge=0, description="Nombre de tentatives")
    input_tokens: int = Field(..., ge=0, description="Tokens consommés en entrée")
    output_tokens: int = Field(..., ge=0, description="Tokens générés en sortie")


class BM_MBPP:
    def __init__(self):
        self.max_iter = 10
        self.max_in_tk = 6000
        self.max_out_tk = 1500
        self.timeout_ms = 120000


class BM_SWE:
    def __init__(self):
        self.max_iter = 30
        self.max_in_tk = 300000
        self.max_out_tk = 10000
        self.timeout_ms = 900000


class LLM_Manager:
    def __init__(self, name: str, base_url: str):
        self.base_url = base_url
        self.list_step = []
        self.step = 1
        self.prompt_sys = "repond a la question"
        self.retries = 0
        self.mbpp = BM_MBPP()
        self.swe = BM_SWE()
        self.current_idx = 0
        self.get_keys_from_url()
        if len(self.api_keys) == 0:
            raise(ValueError("No api key found for this provider"))
        self._init_client()
        self.name = name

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
            response = self.client.chat.completions.create(
                model = self.name,
                messages = [
                            {"role": "system", "content": self.prompt_sys},
                            {
                             "role": "user",
                             "content": context
                            },
                        ],
            )
            self.step += 1
            self.list_step.append(
                Step(
                     step=self.step,
                     retries=self.retries,
                     llm_output=response.choices[0].message.content,
                     sandbox_input=context,
                     sandbox_output=context,
                     input_tokens=response.usage.prompt_tokens,
                     output_tokens=response.usage.completion_tokens
                     )
            )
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
