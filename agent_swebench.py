import fire
from dotenv import load_dotenv
from src.main import AgentCLI


def main() -> None:
    load_dotenv(override=True)
    fire.Fire(AgentCLI().agent_swebench)


if __name__ == "__main__":
    main()
