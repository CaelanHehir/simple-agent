import asyncio
from server import server_setup


async def main():
    mcp = server_setup()

    tools = await mcp.list_tools()

    for tool in tools:
        print(tool.name)


if __name__ == "__main__":
    asyncio.run(main())
