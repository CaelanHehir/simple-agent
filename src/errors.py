class AgentError(Exception):
    pass


class TimeoutError(Exception):
    pass


class FunctionCallError(AgentError):
    pass
