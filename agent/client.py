import json

from mcp import ClientSession, Tool
from mcp.client.streamable_http import streamablehttp_client

url = "http://localhost:8001/mcp"


async def get_tools() -> list[Tool]:
    try:
        async with (
            streamablehttp_client(url) as (
                read_stream,
                write_stream,
                _,
            ),
            ClientSession(read_stream, write_stream) as client,
        ):
            # Initialize the connection
            await client.initialize()
            # List available tools
            tools = await client.list_tools()
            print(f"Available tools: {[tool.name for tool in tools.tools]}")
            return tools
    except Exception as e:
        print(f"get tools error: {str(e)}")
        return []


async def call_tool(tool_name: str, arguments: str) -> str | None:
    try:
        async with (
            streamablehttp_client(url) as (
                read_stream,
                write_stream,
                _,
            ),
            ClientSession(read_stream, write_stream) as client,
        ):
            # Initialize the connection
            await client.initialize()
            # call the tool
            print(f"calling tool {tool_name} with arguments {arguments}")
            # Convert string arguments to proper dict structure for MCP
            try:
                # Handle case where arguments might be a list instead of string
                if isinstance(arguments, list):
                    arguments = "\n".join(arguments)
                elif not isinstance(arguments, str):
                    arguments = str(arguments)
                
                if arguments.strip():
                    # Try to parse as JSON first
                    try:
                        tool_arguments = json.loads(arguments)
                    except json.JSONDecodeError:
                        # If not JSON, treat as a single 'command' parameter for our oc tool
                        tool_arguments = {"command": arguments}
                else:
                    tool_arguments = {}
            except Exception:
                tool_arguments = {"command": str(arguments)}

            result = await client.call_tool(name=tool_name, arguments=tool_arguments)
            print("Server replied:", result)
            if result.content:
                return result.content[0].text
            return ""
    except Exception as e:
        print(f"calling tool error: {str(e)}")
