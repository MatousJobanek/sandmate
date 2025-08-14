import ast
import json
from typing import Dict, List, Optional

from client import call_tool, get_tools
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from langchain.chat_models import init_chat_model
from pydantic import BaseModel
from starlette.websockets import WebSocketDisconnect

load_dotenv()

base_url = ("https://generativelanguage.googleapis.com/v1beta/",)
model = "gemini-2.0-flash"
model_provider = "google_genai"

# Initialize the model
model = init_chat_model(model, model_provider=model_provider)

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


class ToolCall:
    def __init__(self):
        self.name: str | None = None
        self.parameters: str | None = None


class ModelResponse:
    def __init__(self):
        self.message_to_user: str = ""
        self.tool_call: ToolCall | None = ToolCall()


class ReActResponse:
    def __init__(self):
        self.thought: str = ""
        self.action: str = ""
        self.action_input: str = ""
        self.observation: str = ""
        self.final_answer: str = ""
        self.is_complete: bool = False


def parse_assistant_response(response: str) -> ModelResponse:
    model_response = ModelResponse()

    # Split the response into lines for easier processing
    lines = response.strip().split("\n")

    current_section = None
    current_content = []

    for line in lines:
        line = line.strip()

        # Check for section headers
        if line.startswith("MessageToUser:"):
            if current_section and current_content:
                # Process previous section
                _process_section(current_section, current_content, locals())
            current_section = "message"
            current_content = []
            # Add any content after the colon on the same line
            remaining = line[len("MessageToUser:") :].strip()
            if remaining:
                current_content.append(remaining)

        elif line.startswith("ToolCall:"):
            if current_section and current_content:
                # Process previous section
                _process_section(current_section, current_content, locals())
            current_section = "tool"
            current_content = []
            # Add any content after the colon on the same line
            remaining = line[len("ToolCall:") :].strip()
            if remaining:
                current_content.append(remaining)

        elif line.startswith("ToolParameters:"):
            if current_section and current_content:
                # Process previous section
                _process_section(current_section, current_content, locals())
            current_section = "parameters"
            current_content = []
            # Add any content after the colon on the same line
            remaining = line[len("ToolParameters:") :].strip()
            if remaining:
                current_content.append(remaining)

        else:
            # Add line to current section content
            if line or current_content:  # Include empty lines only if we already have content
                current_content.append(line)

    # Process the final section
    if current_section and current_content:
        _process_section(current_section, current_content, locals())

    # If no sections were found, treat the entire response as message to user
    if (
        not model_response.message_to_user
        and not model_response.tool_call.name
        and not model_response.tool_call.parameters
    ):
        model_response.message_to_user = response.strip()

    if not model_response.tool_call.name or not model_response.tool_call.parameters:
        model_response.tool_call = None

    return model_response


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
    
    for line in lines:
        line_stripped = line.strip()
        
        if line_stripped.startswith("Thought:"):
            if current_section and current_content:
                _process_react_section(current_section, current_content, react_response)
            current_section = "thought"
            current_content = []
            remaining = line_stripped[len("Thought:"):].strip()
            if remaining:
                current_content.append(remaining)
                
        elif line_stripped.startswith("Action:"):
            if current_section and current_content:
                _process_react_section(current_section, current_content, react_response)
            current_section = "action"
            current_content = []
            remaining = line_stripped[len("Action:"):].strip()
            if remaining:
                current_content.append(remaining)
                
        elif line_stripped.startswith("ActionInput:"):
            if current_section and current_content:
                _process_react_section(current_section, current_content, react_response)
            current_section = "action_input"
            current_content = []
            remaining = line_stripped[len("ActionInput:"):].strip()
            if remaining:
                current_content.append(remaining)
                
        elif line_stripped.startswith("Observation:"):
            if current_section and current_content:
                _process_react_section(current_section, current_content, react_response)
            current_section = "observation"
            current_content = []
            remaining = line_stripped[len("Observation:"):].strip()
            if remaining:
                current_content.append(remaining)
                
        elif line_stripped.startswith("Final Answer:"):
            if current_section and current_content:
                _process_react_section(current_section, current_content, react_response)
            current_section = "final_answer"
            current_content = []
            remaining = line_stripped[len("Final Answer:"):].strip()
            if remaining:
                current_content.append(remaining)
            react_response.is_complete = True
            
        else:
            if line_stripped or current_content:
                current_content.append(line_stripped)
    
    # Process the final section
    if current_section and current_content:
        _process_react_section(current_section, current_content, react_response)
    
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

You must follow the ReAct pattern: Think step by step, then act, then observe the results, and continue until the goal is achieved.

AVAILABLE TOOLS:
{available_tools}

CORRECT FORMAT:
Thought: [Analyzing the request, and the current situation in case of another iteration, and planning the next step]
Action: [If an action is needed, specify which tool to use]
ActionInput: [The parameters for the tool if Action is specified]
Observation: [This will be filled automatically with the tool result]
Final Answer: [Your final response to the user summarizing what was accomplished, use the markdown formatting, URL should be formatted as links]

CRITICAL FORMATTING RULES:
1. ALWAYS start with "Thought:" to begin reasoning
2. Use "Action:" only when you need to call a tool
3. Use "ActionInput:" only when Action is specified
4. Wait for "Observation:" to be provided before continuing
5. Use "Final Answer:" only when the task is completely done
6. Each section must be on its own line
7. Do not include any other formatting like code blocks or YAML, For Action Input, provide ONLY the parameter values (no YAML, no code blocks, no triple backticks)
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
            
            # Send thought to user if present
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
                            if isinstance(parsed, dict) and 'command' in parsed:
                                action_display = parsed['command']
                        except json.JSONDecodeError:
                            try:
                                # Fallback to ast.literal_eval for Python dict format
                                parsed = ast.literal_eval(action_display)
                                if isinstance(parsed, dict) and 'command' in parsed:
                                    action_display = parsed['command']
                            except (ValueError, SyntaxError):
                                # If parsing fails, treat as regular string
                                pass

                    # Handle the old "command: <cmd>" format
                    if action_display.startswith("command:"):
                        action_display = action_display[len("command:") :]
                    await send_message_to_user(websocket, action_display, WSMessageType.ACTION)
                    
                    # Execute the tool
                    tool_result = await call_tool(react_response.action, react_response.action_input)
                    
                    # Send observation to user
                    await send_message_to_user(websocket, str(tool_result), WSMessageType.OBSERVATION)
                    
                    # Add the complete ReAct step to conversation history
                    conversation.add_react_step(
                        thought=react_response.thought,
                        action=react_response.action,
                        action_input=react_response.action_input,
                        observation=str(tool_result)
                    )
                    
                except Exception as e:
                    error_msg = f"Error executing action {react_response.action}: {str(e)}"
                    await websocket.send_text(
                        json.dumps({
                            "type": WSMessageType.ERROR,
                            "error": error_msg,
                        })
                    )
                    # Add error as observation to continue reasoning
                    conversation.add_react_step(
                        thought=react_response.thought,
                        action=react_response.action,
                        action_input=react_response.action_input,
                        observation=f"Error - {error_msg}"
                    )
                    
            # Check if agent provided final answer
            elif react_response.final_answer:
                await send_message_to_user(websocket, react_response.final_answer, WSMessageType.CHAT)
                conversation.add_final_answer(react_response.thought, react_response.final_answer)
                break
                
            # If only thought but no action, add to conversation and continue
            elif react_response.thought and not react_response.action:
                # Send thought if we have one
                conversation.add_react_step(
                    thought=react_response.thought,
                    observation=react_response.observation if react_response.observation else ""
                )
                # Continue the loop to get next action
                
            # Handle case where agent includes observation without action (reflection)
            elif react_response.observation and not react_response.action:
                # This can happen when agent is reflecting on previous observations
                if react_response.thought:
                    await send_message_to_user(websocket, react_response.thought, WSMessageType.THOUGHT)
                if react_response.observation:
                    await send_message_to_user(websocket, react_response.observation, WSMessageType.OBSERVATION)
                conversation.add_react_step(
                    thought=react_response.thought,
                    observation=react_response.observation
                )
                
            else:
                # Malformed response - add as is and continue
                conversation.add_assistant_message(response_content)
                
        except Exception as e:
            await websocket.send_text(
                json.dumps({
                    "type": WSMessageType.ERROR,
                    "error": f"Error in ReAct processing: {str(e)}",
                })
            )
            break
    
    if iteration >= max_iterations:
        await websocket.send_text(
            json.dumps({
                "type": WSMessageType.ERROR,
                "error": "Maximum reasoning iterations reached. Task may be too complex.",
            })
        )


@app.post("/chat", response_model=ChatResponse)
async def chat_with_model(request: ChatRequest):
    try:
        conversation = get_conversation_history()
        conversation.add_user_message(request.message)

        response = model.invoke(conversation.get_messages())
        conversation.add_assistant_message(response.content)

        return ChatResponse(message=response.content)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Something went wrong, an error occurred: {str(e)}") from e


@app.post("/session/new", response_model=SessionResponse)
async def new_chat_session():
    # In single conversation mode, just return welcome message
    return SessionResponse(
        message="Welcome to the Developer Sandbox Assistant!",
    )


@app.delete("/session/clear", response_model=SessionResponse)
async def clear_session():
    conversation = get_conversation_history()
    conversation.clear_history()
    return SessionResponse(message="Session history cleared")


@app.get("/health")
async def health():
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
