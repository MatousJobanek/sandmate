from mcp.server.fastmcp import FastMCP

mcp = FastMCP("StatelessOCMCPServer", stateless_http=True, port=8001)


@mcp.tool(name="run_oc", title="Run OC command",
          description="Run oc command, the kubeconfig is already properly set.")
async def oc(command: str) -> str:
    print(f"command to run {command}")
    return ""


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
