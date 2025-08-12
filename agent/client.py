from mcp import Tool
from mcp.client.streamable_http import streamablehttp_client

url = "http://localhost:8001/mcp"


async def get_tools() -> list[Tool]:
    async with streamablehttp_client(url) as client:
        await client.initialize()
        # List available tools
        tools = await client.list_tools()

        print("Server replied:", tools)
        return tools


async def call_tool(tool_name: str, arguments: str) -> str:
    async with streamablehttp_client(url) as client:
        await client.initialize()
        result = await client.call_tool(tool_name, arguments)
        print("Server replied:", result)
        return result
