import sys
from dotenv import load_dotenv
import fire
from src.agent_cli import AgentCLI
from src.constants import HELP_TEXT_CLI


def main() -> None:
    load_dotenv(override=True)
    if "-h" in sys.argv or "--help" in sys.argv or len(sys.argv) == 1:
        print(HELP_TEXT_CLI)
        sys.exit(0)
    try:
        fire.Fire(AgentCLI)
    except (TypeError, fire.core.FireError) as e:
        print(
            f"[CLI Error] Invalid command or arguments: {e}\n"
            "Run with --help to see usage and examples.",
            file=sys.stderr,
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
