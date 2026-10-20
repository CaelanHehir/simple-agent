import os
from errors import AgentError
from openai import OpenAI


class LLM_Manager:
    def __init__(self):
        self.output_tk = 0
        self.retries = 0
        self.request_time_ms = 0
        self.step = 0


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


class LLM_Provider:
    def __init__(self, name: str, base_url: str):
        self.name = name
        self.base_url = base_url
        self.manager = LLM_Manager()
        self.mbpp = BM_MBPP()
        self.swe = BM_SWE()
        self.get_keys_from_url()
        if len(self.api_keys) == 0:
            raise(AgentError("No api key found for this provider,"))
        self._key_index = 0
        self._init_client()

    def get_keys_from_url(self):
        if "groq" in self.base_url:
            raw = os.getenv("GROQ_API_KEY")
            self.api_keys = raw.split(",")
        elif "googleapis.com" in self.base_url:
            raw = os.getenv("GOOGLEAI_API_KEY")
            self.api_keys = raw.split(",")
        else:
            raise(AgentError("No api key found for this provider,"))

    def _init_client(self):
        # permet d'initialiser le client avec une clee api et le base url
        self.client = OpenAI(
            base_url=self.base_url,
            api_key=self.api_keys[self.current_idx]
        )
        self.model = self.client.models.list().data

    def rotate_key(self):
        # rotate la clee api et re initialise le client
        self.current_idx = (self.current_idx + 1) % len(self.api_keys)
        self._init_client()
