import os
from dotenv import load_dotenv


def main() -> None:
    load_dotenv()

    name = os.getenv("P1_NAME")
    print(name)


if __name__ == "__main__":
    main()
