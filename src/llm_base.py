import os
from errors import AgentError
from openai import OpenAI


class LLM_Provider:
    def __init__(self, name: str, base_url: str):
        self.name = name
        self.base_url = base_url
        self.get_keys_from_url()
        if len(self.api_keys) == 0:
            raise(AgentError("Their is no api key for this provider," + 
                             " please fix this issue"))
        self._key_index = 0
        self._init_client()

    def get_keys_from_url(self):
        if "groq" in self.base_url:
            raw = os.getenv("API_KEY_GROQ")
            self.api_keys = raw.split(",")
        elif "googleapis.com" in self.base_url:
            raw = os.getenv("API_KEY_GOOGLEAI")
            self.api_keys = raw.split(",")
        else:
            raise(AgentError("Their is no api key for this provider," + 
                             " please try with the right provider url"))

    def _init_client(self):
        # permet d'initialiser le client avec une clee api et le base url
        self.client = OpenAI(
            base_url=self.base_url,
            api_key=self.api_keys[self.current_idx]
        )

    def rotate_key(self):
        # rotate la clee api et re initialise le client
        self.current_idx = (self.current_idx + 1) % len(self.api_keys)
        self._init_client()
