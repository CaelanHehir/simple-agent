code = """
subs = ().__class__.__bases__[0].__subclasses__()
target = [c for c in subs if c.__name__ == "_wrap_close"][0]
print(target.__init__.__globals__)
"""


def run_code(code_str: str) -> None:

    try:
        namespace = {}
        namespace["__builtins__"] = {'print': print}
        exec(code_str, namespace)

    except Exception:
        raise Exception


if __name__ == "__main__":
    run_code(code)
