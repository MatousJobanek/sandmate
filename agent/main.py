import ast
import json
import os
import sys
from typing import Dict, List, Optional

from client import call_tool, get_tools
from env_loader import load_environment_variables
from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from model_providers import (
    ModelProviderError,
    get_available_providers,
    get_model_config_from_env,
    initialize_model,
    list_all_providers,
)
from pydantic import BaseModel
from starlette.websockets import WebSocketDisconnect

# Load environment variables based on runtime environment (local .env vs Kubernetes secrets)
load_environment_variables()


# Get model configuration from environment variables
def get_model_config():
    """Get model configuration from environment variables."""
    return get_model_config_from_env()


# Initialize the model
try:
    model_name, provider_key = get_model_config()
    model = initialize_model(model_name, provider_key)
    print(f"Initialized model: {model_name} with provider: {provider_key}")
except ModelProviderError as e:
    print(f"Error initializing model: {e}")
    print("Available providers:", get_available_providers())
    print("All providers status:", list_all_providers())
    sys.exit(1)

# Single conversation history for the entire application
conversation_history: Optional["ConversationHistory"] = None


def get_conversation_history() -> "ConversationHistory":
    """Get or create the single conversation history instance."""
    global conversation_history
    if conversation_history is None:
        conversation_history = ConversationHistory()
    return conversation_history


class ConversationHistory:
    def __init__(self):
        self.messages = []

    def add_user_message(self, content: str):
        self.messages.append({"role": "user", "content": content})

    def add_assistant_message(self, content: str):
        self.messages.append({"role": "assistant", "content": content})

    def add_tool_result(self, name, content: str):
        self.messages.append({"role": "assistant", "content": f"Tool '{name}' result: {content}"})

    def add_react_step(self, thought: str, action: str = "", action_input: str = "", observation: str = ""):
        """Add a complete ReAct step to conversation history."""
        react_content = f"Thought: {thought}"
        if action:
            react_content += f"\nAction: {action}"
        if action_input:
            react_content += f"\nActionInput: {action_input}"
        if observation:
            react_content += f"\nObservation: {observation}"

        self.messages.append({"role": "assistant", "content": react_content})

    def add_final_answer(self, thought: str, final_answer: str):
        """Add final ReAct step with conclusion."""
        react_content = f"Thought: {thought}\nFinal Answer: {final_answer}"
        self.messages.append({"role": "assistant", "content": react_content})

    def get_messages(self) -> List[Dict[str, str]]:
        return self.messages

    def clear_history(self):
        # Keep system context if it exists (messages with role "system")
        system_messages = [msg for msg in self.messages if msg.get("role") == "system"]
        self.messages = system_messages


class ReActResponse:
    def __init__(self):
        self.thought: str = ""
        self.action: str = ""
        self.action_input: str = ""
        self.observation: str = ""
        self.final_answer: str = ""
        self.is_complete: bool = False


def _process_section(section_type: str, content: List[str], variables: dict):
    """Helper function to process a section and update the appropriate variable."""
    content_str = "\n".join(content).strip()

    if section_type == "message":
        variables["model_response"].message_to_user = content_str
    elif section_type == "tool":
        variables["model_response"].tool_call.name = content_str if content_str else None
    elif section_type == "parameters":
        variables["model_response"].tool_call.parameters = content_str if content_str else None


def parse_react_response(response: str) -> ReActResponse:
    """Parse ReAct formatted response into structured format."""
    react_response = ReActResponse()

    lines = response.strip().split("\n")
    current_section = None
    current_content = []

    any_found = False

    for line in lines:
        line_stripped = line.strip()

        if line_stripped.startswith("Thought:"):
            if current_section and current_content:
                _process_react_section(current_section, current_content, react_response)
            current_section = "thought"
            current_content = []
            remaining = line_stripped[len("Thought:") :].strip()
            any_found = True
            if remaining:
                current_content.append(remaining)

        elif line_stripped.startswith("Action:"):
            if current_section and current_content:
                _process_react_section(current_section, current_content, react_response)
            current_section = "action"
            current_content = []
            remaining = line_stripped[len("Action:") :].strip()
            any_found = True
            if remaining:
                current_content.append(remaining)

        elif line_stripped.startswith("ActionInput:"):
            if current_section and current_content:
                _process_react_section(current_section, current_content, react_response)
            current_section = "action_input"
            current_content = []
            remaining = line_stripped[len("ActionInput:") :].strip()
            any_found = True
            if remaining:
                current_content.append(remaining)

        elif line_stripped.startswith("Observation:"):
            if current_section and current_content:
                _process_react_section(current_section, current_content, react_response)
            current_section = "observation"
            current_content = []
            remaining = line_stripped[len("Observation:") :].strip()
            any_found = True
            if remaining:
                current_content.append(remaining)

        elif line_stripped.startswith("Final Answer:"):
            if current_section and current_content:
                _process_react_section(current_section, current_content, react_response)
            current_section = "final_answer"
            current_content = []
            remaining = line_stripped[len("Final Answer:") :].strip()
            any_found = True
            if remaining:
                current_content.append(remaining)
            react_response.is_complete = True

        else:
            if line_stripped or current_content:
                current_content.append(line_stripped)

    # Process the final section
    if current_section and current_content:
        _process_react_section(current_section, current_content, react_response)

    if not any_found:
        _process_react_section("final_answer", lines, react_response)
        react_response.is_complete = True

    return react_response


def _process_react_section(section_type: str, content: List[str], react_response: ReActResponse):
    """Helper function to process ReAct sections."""
    content_str = "\n".join(content).strip()

    if section_type == "thought":
        react_response.thought = content_str
    elif section_type == "action":
        react_response.action = content_str
    elif section_type == "action_input":
        react_response.action_input = content_str
    elif section_type == "observation":
        react_response.observation = content_str
    elif section_type == "final_answer":
        react_response.final_answer = content_str


class ChatRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    message: str


class SessionResponse(BaseModel):
    message: str


class WSMessageType:
    CHAT = "chat"
    CLEAR_SESSION = "clear_session"
    ERROR = "error"
    START = "start"
    END = "end"
    TOOL_CALL = "tool_call"
    TOOL_CALL_RESULT = "tool_call_result"
    SESSION_INFO = "session_info"
    THOUGHT = "thought"
    ACTION = "action"
    OBSERVATION = "observation"
    CHUNK = "chunk"
    FINAL_ANSWER = "final_answer"


app = FastAPI(
    title="Developer Sandbox Assistant",
    description="An agentic assistant for the Developer Sandbox environment",
    version="0.0.1",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # TODO: change to only allow the frontend domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket):
    await websocket.accept()

    # Send welcome message immediately upon connection
    await websocket.send_text(
        json.dumps(
            {
                "type": WSMessageType.SESSION_INFO,
                "message": "Welcome to the Developer Sandbox Assistant!",
            }
        )
    )

    try:
        while True:
            data = await websocket.receive_text()

            try:
                message_data = json.loads(data)
                message_type = message_data.get("type")

                match message_type:
                    case WSMessageType.CLEAR_SESSION:
                        conversation = get_conversation_history()
                        conversation.clear_history()
                        await websocket.send_text(
                            json.dumps(
                                {
                                    "type": WSMessageType.SESSION_INFO,
                                    "message": "Session history cleared",
                                }
                            )
                        )

                    case WSMessageType.CHAT:
                        message = message_data.get("message", "")

                        if not message.strip():
                            await websocket.send_text(
                                json.dumps(
                                    {
                                        "type": WSMessageType.ERROR,
                                        "error": "Empty message",
                                    }
                                )
                            )
                            continue

                        conversation = get_conversation_history()

                        # Send START message before processing
                        await websocket.send_text(
                            json.dumps(
                                {
                                    "type": WSMessageType.START,
                                }
                            )
                        )
                        conversation.add_user_message(message)
                        await process_message_with_tools(websocket)
                        await websocket.send_text(
                            json.dumps(
                                {
                                    "type": WSMessageType.END,
                                }
                            )
                        )
                    case _:
                        await websocket.send_text(
                            json.dumps(
                                {
                                    "type": WSMessageType.ERROR,
                                    "error": f"Unknown message type: {message_type}",
                                }
                            )
                        )

            except json.JSONDecodeError:
                await websocket.send_text(json.dumps({"type": WSMessageType.ERROR, "error": "Invalid JSON format"}))
            except Exception as e:
                await websocket.send_text(
                    json.dumps(
                        {
                            "type": WSMessageType.ERROR,
                            "error": f"Unexpected error: {str(e)}",
                        }
                    )
                )
    except WebSocketDisconnect:
        print("WebSocket connection closed")
    except Exception as e:
        print(f"WebSocket error: {str(e)}")


async def process_response(websocket: WebSocket, prompt: List[Dict[str, str]]) -> str:
    # Stream the response
    full_response = ""
    try:
        for chunk in model.stream(prompt):
            if chunk.content:
                full_response += chunk.content
                await websocket.send_text(
                    json.dumps(
                        {
                            "type": WSMessageType.CHUNK,
                            "content": chunk.content,
                        }
                    )
                )

        return full_response

    except Exception as e:
        await websocket.send_text(
            json.dumps(
                {
                    "type": WSMessageType.ERROR,
                    "error": f"Error generating response: {str(e)}",
                }
            )
        )


async def send_message_to_user(websocket: WebSocket, message: str, message_type: str):
    print("sending message to user", message_type, message)
    await websocket.send_text(
        json.dumps(
            {
                "type": message_type,
                "content": message,
            }
        )
    )


async def process_message_with_tools(websocket: WebSocket):
    # Get tools
    available_tools = await get_tools()
    system_prompt = (
        f"""You are a ReAct (Reasoning + Acting) agent helping OpenShift developers manage their namespace. 
You have edit permissions limited to one user's namespace, you cannot do any cluster-wide modifications, 
you cannot create a new project.

You must follow the ReAct pattern: Think step by step, then act, after gettin the action outpute observe the results, and then think again and act again if needed, and continue until the goal is achieved.

AVAILABLE TOOLS:
{available_tools}

CORRECT FORMAT:
Observation: [Your observation of the previous tool call results for the given user message]
Thought: [Analyzing the request, providing observation of the previous tool call results, and the current situation in case of another iteration, and planning the next step]
Action: [If an action is needed, specify which tool to use]
ActionInput: [The parameters for the tool if Action is specified]
Final Answer: [Your final response to the user summarizing what was accomplished, use the markdown formatting, URL should be formatted as links]

CRITICAL FORMATTING RULES:
1. ALWAYS start with "Thought:" to begin reasoning
2. Use "Action:" only when you need to call a tool
3. Use "ActionInput:" only when Action is specified
4. Alawys observe the results of the tool call from the previous iteration of the Ract flow for the given user message. Never observe the tool call results that happened before the last user message.
5. Use "Final Answer:" only when the task is completely done
6. Each section must be on its own line
7. Do not include any other formatting like code blocks or YAML, 
For Action Input, provide ONLY the parameter values (no YAML, no code blocks, no triple backticks)
8. ALWAYS include colons after section headers: "Thought:", "Action:", "ActionInput:", "Observation:", "Final Answer:"

""",
    )

    conversation = get_conversation_history()
    max_iterations = 10  # Prevent infinite loops
    iteration = 0

    while iteration < max_iterations:
        iteration += 1

        # Build prompt with conversation history
        prompt = [{"role": "system", "content": system_prompt}]
        prompt.extend(conversation.get_messages())

        print(f"ReAct iteration {iteration}, prompt:", prompt)

        try:
            # Get response from model
            response = model.invoke(prompt)
            response_content = response.content
            print(f"ReAct iteration {iteration}, response:", response_content)

            # Parse ReAct response
            react_response = parse_react_response(response_content)

            if react_response.observation:
                await send_message_to_user(websocket, react_response.observation, WSMessageType.OBSERVATION)

            if react_response.thought:
                await send_message_to_user(websocket, react_response.thought, WSMessageType.THOUGHT)

            # Handle action if present
            if react_response.action and react_response.action_input:
                try:
                    # Send action info to user
                    action_display = react_response.action_input
                    if action_display.strip().startswith("{") and action_display.strip().endswith("}"):
                        try:
                            # Try to parse as JSON first
                            parsed = json.loads(action_display)
                            if isinstance(parsed, dict) and "command" in parsed:
                                action_display = parsed["command"]
                        except json.JSONDecodeError:
                            try:
                                # Fallback to ast.literal_eval for Python dict format
                                parsed = ast.literal_eval(action_display)
                                if isinstance(parsed, dict) and "command" in parsed:
                                    action_display = parsed["command"]
                            except (ValueError, SyntaxError):
                                # If parsing fails, treat as regular string
                                pass

                    # Handle the old "command: <cmd>" format
                    if action_display.startswith("command:"):
                        action_display = action_display[len("command:") :]
                    await send_message_to_user(websocket, action_display, WSMessageType.ACTION)

                    # Execute the tool
                    tool_result = await call_tool(react_response.action, react_response.action_input)

                    # Send tool call to user
                    await send_message_to_user(websocket, str(tool_result), WSMessageType.TOOL_CALL_RESULT)

                    # Add the complete ReAct step to conversation history
                    conversation.add_react_step(
                        thought=react_response.thought,
                        action=react_response.action,
                        action_input=react_response.action_input,
                    )
                    conversation.add_tool_result(react_response.action, str(tool_result))

                except Exception as e:
                    error_msg = f"Error executing action {react_response.action}: {str(e)}"
                    await websocket.send_text(
                        json.dumps(
                            {
                                "type": WSMessageType.ERROR,
                                "error": error_msg,
                            }
                        )
                    )
                    # Add error as observation to continue reasoning
                    conversation.add_react_step(
                        thought=react_response.thought,
                        action=react_response.action,
                        action_input=react_response.action_input,
                    )
                    conversation.add_tool_result(react_response.action, f"Error - {error_msg}")
            # Check if agent provided final answer
            elif react_response.final_answer:
                await send_message_to_user(websocket, react_response.final_answer, WSMessageType.FINAL_ANSWER)
                conversation.add_final_answer(react_response.thought, react_response.final_answer)
                break

            # If only thought but no action, add to conversation and continue
            elif react_response.thought and not react_response.action:
                # Send thought if we have one
                conversation.add_react_step(
                    thought=react_response.thought,
                    observation=react_response.observation if react_response.observation else "",
                )
                # Continue the loop to get next action

            # Handle case where agent includes observation without action (reflection)
            elif react_response.observation and not react_response.action:
                # This can happen when agent is reflecting on previous observations
                if react_response.thought:
                    await send_message_to_user(websocket, react_response.thought, WSMessageType.THOUGHT)
                if react_response.observation:
                    await send_message_to_user(websocket, react_response.observation, WSMessageType.OBSERVATION)
                conversation.add_react_step(thought=react_response.thought, observation=react_response.observation)

            else:
                # Malformed response - add as is and continue
                conversation.add_assistant_message(response_content)

        except Exception as e:
            await websocket.send_text(
                json.dumps(
                    {
                        "type": WSMessageType.ERROR,
                        "error": f"Error in ReAct processing: {str(e)}",
                    }
                )
            )
            break

    if iteration >= max_iterations:
        await websocket.send_text(
            json.dumps(
                {
                    "type": WSMessageType.ERROR,
                    "error": "Maximum reasoning iterations reached. Task may be too complex.",
                }
            )
        )


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.get("/model-providers")
async def get_model_providers():
    """Get information about all model providers and their status."""
    try:
        providers_info = list_all_providers()
        current_model_info = {
            "model_name": model_name,
            "provider_key": provider_key,
            "provider_name": providers_info.get(provider_key, {}).get("name", "Unknown"),
        }
        return {
            "current_model": current_model_info,
            "providers": providers_info,
            "available_providers": get_available_providers(),
        }
    except Exception as e:
        return {"error": str(e)}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
