import json
from typing import Dict, List, Optional
from uuid import uuid4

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

conversation_sessions: Dict[str, "ConversationHistory"] = {}


class ConversationHistory:
    def __init__(
        self,
    ):
        self.messages = []
        self.session_id = str(uuid4())

    def add_user_message(self, content: str):
        self.messages.append({"role": "user", "content": content})

    def add_assistant_message(self, content: str):
        self.messages.append({"role": "assistant", "content": content})

    def add_tool_result(self, name, content: str, tool_call_id: str):
        self.messages.append({"role": "tool", "name": name, "content": content, "tool_call_id": tool_call_id})

    def get_messages(self) -> List[Dict[str, str]]:
        return self.messages

    def clear_history(self):
        system_context = self.messages[0]
        self.messages = [system_context]


class ToolCall:
    def __init__(self):
        self.name: str | None = None
        self.parameters: str | None = None
        self.id: str | None = None


class ModelResponse:
    def __init__(self):
        self.message_to_user: str = ""
        self.tool_call: ToolCall | None = ToolCall()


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
    if not model_response.message_to_user and not model_response.tool_call.name and not model_response.tool_call.parameters:
        model_response.message_to_user = response.strip()

    if not model_response.tool_call.name or not model_response.tool_call.parameters:
        model_response.tool_call = None
    elif model_response.tool_call.name and model_response.tool_call.parameters:
        # Generate a unique tool call ID
        model_response.tool_call.id = str(uuid4())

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


class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None


class ChatResponse(BaseModel):
    message: str
    session_id: str


class SessionResponse(BaseModel):
    message: str
    session_id: str


class WSMessageType:
    CHAT = "chat"
    NEW_SESSION = "new_session"
    CLEAR_SESSION = "clear_session"
    ERROR = "error"
    START = "start"
    END = "end"
    TOOL_CALL = "tool_call"
    TOOL_CALL_RESULT = "tool_call_result"
    SESSION_INFO = "session_info"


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
    try:
        while True:
            data = await websocket.receive_text()

            try:
                message_data = json.loads(data)
                message_type = message_data.get("type")

                match message_type:
                    case WSMessageType.NEW_SESSION:
                        conversation = ConversationHistory()
                        conversation_sessions[conversation.session_id] = conversation

                        await websocket.send_text(
                            json.dumps(
                                {
                                    "type": WSMessageType.SESSION_INFO,
                                    "session_id": conversation.session_id,
                                    "message": "Welcome to the Developer Sandbox Assistant!",
                                }
                            )
                        )

                    case WSMessageType.CLEAR_SESSION:
                        session_id = message_data.get("session_id")
                        if session_id and session_id in conversation_sessions:
                            conversation_sessions[session_id].clear_history()
                            await websocket.send_text(
                                json.dumps(
                                    {
                                        "type": WSMessageType.SESSION_INFO,
                                        "session_id": session_id,
                                        "message": "Session history cleared",
                                    }
                                )
                            )

                        else:
                            await websocket.send_text(
                                json.dumps(
                                    {
                                        "type": WSMessageType.ERROR,
                                        "error": "Session not found",
                                    }
                                )
                            )

                    case WSMessageType.CHAT:
                        message = message_data.get("message", "")
                        session_id = message_data.get("session_id")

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

                        if session_id and session_id in conversation_sessions:
                            conversation = conversation_sessions[session_id]
                        else:
                            conversation = ConversationHistory()
                            conversation_sessions[conversation.session_id] = conversation

                        # Send START message before processing
                        await websocket.send_text(
                            json.dumps(
                                {
                                    "type": WSMessageType.START,
                                    "session_id": conversation.session_id,
                                }
                            )
                        )
                        conversation.add_user_message(message)
                        await process_message_with_tools(websocket, conversation)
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


async def send_message_to_user(
    websocket: WebSocket, conversation: ConversationHistory, message: str, message_type: str
):
    await websocket.send_text(
        json.dumps(
            {
                "type": message_type,
                "content": message,
                "session_id": conversation.session_id,
            }
        )
    )


async def process_message_with_tools(websocket: WebSocket, conversation: ConversationHistory):
    print("processing messages")
    # Get tools
    available_tools = await get_tools()
    system_prompt = (
        f"""You are helpful assistant helping OpenShift developer managing his or her own namespace.

You can use the available tools
{available_tools}
When a tool is used, then the output will be provided with the whole history of the conversation for additional analysis.
CRITICAL FORMATTING RULES:
1. ALWAYS include colons after section headers: "MessageToUser:", "ToolCall:", "ToolParameters:"
2. For ToolCall and ToolParameters, provide ONLY the pure string (no YAML, no code blocks, no triple backticks)
3. STOP immediately after "ToolParameters:" section

MessageToUser: 
<message to be printed to the user>

ToolCall:
<the name of the tool to be called. The section is missing if no tool call is needed>

ToolParameters:  
<parameter values only>

""",
    )
    prompt = [{"role": "system", "content": system_prompt}]
    # Only include user and assistant messages, exclude tool messages to avoid format conflicts
    for message in conversation.get_messages():
        if message["role"] in ["user", "assistant"]:
            prompt.append(message)

    print(prompt)

    print("calling LLM")
    response = model.invoke(prompt)
    print("LLM called")
    response_content = response.content
    print(response_content)
    conversation.add_assistant_message(response_content)

    # Parse the response to extract message and potential tool call
    model_response = parse_assistant_response(response_content)
    print(f"parsed: {model_response.message_to_user}")

    # Send the message to user
    if model_response.message_to_user:
        await send_message_to_user(websocket, conversation, model_response.message_to_user, WSMessageType.CHAT)

    # Handle tool call if present
    tool_call = model_response.tool_call
    if tool_call:
        try:
            to_print = tool_call.parameters.replace("command: ", "$ ")
            await send_message_to_user(websocket, conversation, to_print, WSMessageType.TOOL_CALL)

            # Call the tool
            tool_result = await call_tool(tool_call.name, tool_call.parameters)

            conversation.add_tool_result(tool_call.name, str(tool_result), tool_call.id)
            # Send tool result
            await send_message_to_user(websocket, conversation, str(tool_result), WSMessageType.TOOL_CALL_RESULT)

            await process_message_with_tools(websocket, conversation)

        except Exception as e:
            # Send error notification
            await websocket.send_text(
                json.dumps(
                    {
                        "type": WSMessageType.ERROR,
                        "error": f"Error calling tool {tool_call.name}: {str(e)}",
                        "session_id": conversation.session_id,
                    }
                )
            )




@app.post("/chat", response_model=ChatResponse)
async def chat_with_model(request: ChatRequest):
    try:
        if request.session_id and request.session_id in conversation_sessions:
            conversation = conversation_sessions[request.session_id]
        else:
            conversation = ConversationHistory()
            conversation_sessions[conversation.session_id] = conversation

        conversation.add_user_message(request.message)

        response = model.invoke(conversation.get_messages())
        conversation.add_assistant_message(response.content)

        return ChatResponse(message=response.content, session_id=conversation.session_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Something went wrong, an error occurred: {str(e)}") from e


@app.post("/session/new", response_model=SessionResponse)
async def new_chat_session():
    conversation = ConversationHistory()
    conversation_sessions[conversation.session_id] = conversation
    return SessionResponse(
        session_id=conversation.session_id,
        message="Welcome to the Developer Sandbox Assistant!",
    )


@app.delete("/session/{session_id}", response_model=SessionResponse)
async def clear_session(session_id: str):
    if session_id not in conversation_sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    conversation_sessions[session_id].clear_history()

    return SessionResponse(session_id=session_id, message="Session history cleared")


@app.get("/health")
async def health():
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
