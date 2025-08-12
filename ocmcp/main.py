from mcp.server.fastmcp import FastMCP

mcp = FastMCP("StatelessOCMCPServer", stateless_http=True)


@mcp.tool(name="run_oc", title="Run OC command",
          description="Run oc command, the kubeconfig is already properly set.")
async def oc(command: str) -> str:
    print(f"command to run {command}")
    return ""


# class MCPSteamableServer:
#     def __init__(self):
#         self.app = FastAPI(title="OC MCP server", version="1.0.0")
#         self.setup_middleware()
#         self.setup_routers()
#         self.setup_tools()
#
#     def setup_middleware(self):
#         self.app.add_middleware(
#             CORSMiddleware,
#             allow_origins=["*"],
#             # TODO: change to only allow the frontend domain
#             allow_credentials=True,
#             allow_methods=["POST", "DELETE"],
#             allow_headers=["*"],
#         )
#
#     def setup_routers(self):
#         self.app.post("/mcp")(self.handle_post)
#         self.app.delete("/mcp")(self.handle_delete)
#
#     def setup_tools(self):
#         self.available_tools = [
#             Tool(
#                 name="run_oc",
#                 description="Run oc command, the kubeconfig is already properly set.",
#                 inputSchema={
#                     "type": "object",
#                     "properties": {
#                         "command": {"type": "string", "description": "the whole command to execute without --kubeconfig parameter"}
#                     },
#                 },
#             ),
#         ]
#
#
#
# def create_app():
#     server = MCPSteamableServer()
#     return server.app


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
