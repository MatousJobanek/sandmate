import subprocess
import shlex
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("StatelessOCMCPServer", stateless_http=True, port=8001)


@mcp.tool(name="run_oc", title="Run oc command", description="Run oc command, the kubeconfig is already properly set. The provided command should be complete including the oc command itself.")
async def oc(command: str) -> str:
    """Execute an oc command and return its output."""
    try:
        # Parse the command safely using shlex
        cmd_args = ["oc"] + shlex.split(command)
        
        print(f"Executing command: {' '.join(cmd_args)}")
        
        # Run the command and capture output
        result = subprocess.run(
            cmd_args,
            capture_output=True,
            text=True,
            timeout=30  # 30 second timeout
        )
        
        # Return both stdout and stderr if there's an error
        if result.returncode != 0:
            error_msg = f"Command failed with exit code {result.returncode}"
            if result.stderr:
                error_msg += f"\nError: {result.stderr.strip()}"
            if result.stdout:
                error_msg += f"\nOutput: {result.stdout.strip()}"
            return error_msg
        
        return result.stdout.strip() if result.stdout else "Command executed successfully (no output)"
        
    except subprocess.TimeoutExpired:
        return "Error: Command timed out after 30 seconds"
    except Exception as e:
        return f"Error executing command: {str(e)}"


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
