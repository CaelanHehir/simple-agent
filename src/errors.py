import openai


class TimeoutError(Exception):
    pass


class FunctionCallError(AgentError):
    pass
