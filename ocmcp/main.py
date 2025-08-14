import shlex
import subprocess
import json
import ast

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("StatelessOCMCPServer", stateless_http=True, port=8001, json_response=False)


@mcp.tool(
    name="run_oc",
    title="Run oc command",
    description="Run oc command, the kubeconfig is already properly set."
    + " The provided command should be complete including the oc command itself."
    + " Use ALWAYS the format 'command: <the whole oc command>.'",
)
async def oc(command: str) -> str:
    """Execute an oc command and return its output."""
    print(f"MCP Server: Received command parameter: '{command}'")
    try:
        # Parse the command - handle different input formats
        actual_command = command
        
        # Check if command is a string representation of a dictionary
        if command.strip().startswith("{") and command.strip().endswith("}"):
            try:
                # Try to parse as JSON first
                parsed = json.loads(command)
                if isinstance(parsed, dict) and 'command' in parsed:
                    actual_command = parsed['command']
            except json.JSONDecodeError:
                try:
                    # Fallback to ast.literal_eval for Python dict format
                    parsed = ast.literal_eval(command)
                    if isinstance(parsed, dict) and 'command' in parsed:
                        actual_command = parsed['command']
                except (ValueError, SyntaxError):
                    # If parsing fails, treat as regular string
                    pass
        
        # Handle the old "command: <cmd>" format
        if actual_command.startswith("command:"):
            actual_command = actual_command[len("command:") :]
        
        cmd_args = shlex.split(actual_command.strip())

        # If the command doesn't start with 'oc', prepend it
        if not cmd_args or cmd_args[0] != "oc":
            cmd_args = ["oc"] + cmd_args

        print(f"MCP Server: Parsed command: '{actual_command}'")
        print(f"MCP Server: Executing command: {' '.join(cmd_args)}")

        # Run the command and capture output
        result = subprocess.run(
            cmd_args,
            capture_output=True,
            text=True,
            timeout=30,  # 30 second timeout
        )

        # Return both stdout and stderr if there's an error
        if result.returncode != 0:
            error_msg = f"Command failed with exit code {result.returncode}"
            if result.stderr:
                error_msg += f"\nError: {result.stderr.strip()}"
            if result.stdout:
                error_msg += f"\nOutput: {result.stdout.strip()}"
            print(f"MCP Server: Command failed, returning: {error_msg}")
            return error_msg

        output = result.stdout.strip()
        if output:
            output += "\n"
        output += result.stderr.strip()
        print(f"MCP Server: Command succeeded, returning: {output}")
        return output

    except subprocess.TimeoutExpired:
        error_msg = "Error: Command timed out after 30 seconds"
        print(f"MCP Server: Timeout error, returning: {error_msg}")
        return error_msg
    except Exception as e:
        error_msg = f"Error executing command: {str(e)}"
        print(f"MCP Server: Exception error, returning: {error_msg}")
        return error_msg


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
