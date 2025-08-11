import asyncio
import json
import time
from typing import Dict, List, Optional
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from langchain.chat_models import init_chat_model
from pydantic import BaseModel
from starlette.websockets import WebSocketDisconnect

load_dotenv()

base_url = "https://generativelanguage.googleapis.com/v1beta/",
model = "gemini-2.0-flash"
model_provider = "google_genai"

# Initialize the model
model = init_chat_model(model, model_provider=model_provider)

conversation_sessions: Dict[str, "ConversationHistory"] = {}


class ConversationHistory:
    def __init__(self,
                 system_prompt="You are helpful assistant helping OpenShift developer managing his or her own namespace."):
        self.messages = [{"role": "system", "content": system_prompt}]
        self.session_id = str(uuid4())

    def add_user_message(self, content: str):
        self.messages.append({"role": "user", "content": content})

    def add_assistant_message(self, content: str):
        self.messages.append({"role": "assistant", "content": content})

    def get_messages(self) -> List[Dict[str, str]]:
        return self.messages

    def clear_history(self):
        system_context = self.messages[0]
        self.messages = [system_context]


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
    CHUNK = "chunk"
    START = "start"
    END = "end"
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
                        conversation_sessions[
                            conversation.session_id] = conversation

                        await websocket.send_text(json.dumps({
                            "type": WSMessageType.SESSION_INFO,
                            "session_id": conversation.session_id,
                            "message": "Welcome to the Developer Sandbox Assistant!"
                        }))

                    case WSMessageType.CLEAR_SESSION:
                        session_id = message_data.get("session_id")
                        if session_id and session_id in conversation_sessions:
                            conversation_sessions[session_id].clear_history()
                            await websocket.send_text(json.dumps({
                                "type": WSMessageType.SESSION_INFO,
                                "session_id": session_id,
                                "message": "Session history cleared"
                            }))

                        else:
                            await websocket.send_text(json.dumps({
                                "type": WSMessageType.ERROR,
                                "error": "Session not found"
                            }))

                    case WSMessageType.CHAT:
                        message = message_data.get("message", "")
                        session_id = message_data.get("session_id")

                        if not message.strip():
                            await websocket.send_text(json.dumps({
                                "type": WSMessageType.ERROR,
                                "error": "Empty message"
                            }))
                            continue

                        if session_id and session_id in conversation_sessions:
                            conversation = conversation_sessions[session_id]
                        else:
                            conversation = ConversationHistory()
                            conversation_sessions[
                                conversation.session_id] = conversation

                        conversation.add_user_message(message)

                        await websocket.send_text(json.dumps({
                            "type": WSMessageType.START,
                            "session_id": conversation.session_id,
                        }))

                        # Stream the response
                        full_response = ""
                        try:
                            for chunk in model.stream(
                                    conversation.get_messages()):
                                if chunk.content:
                                    full_response += chunk.content
                                    await websocket.send_text(json.dumps({
                                        "type": WSMessageType.CHUNK,
                                        "content": chunk.content,
                                    }))

                            conversation.add_assistant_message(full_response)

                            await websocket.send_text(json.dumps({
                                "type": WSMessageType.END,
                            }))

                        except Exception as e:
                            await websocket.send_text(json.dumps({
                                "type": WSMessageType.ERROR,
                                "error": f"Error generating response: {str(e)}"
                            }))

                    case _:
                        await websocket.send_text(json.dumps({
                            "type": WSMessageType.ERROR,
                            "error": f"Unknown message type: {message_type}"
                        }))

            except json.JSONDecodeError:
                await websocket.send_text(json.dumps({
                    "type": WSMessageType.ERROR,
                    "error": "Invalid JSON format"
                }))
            except Exception as e:
                await websocket.send_text(json.dumps({
                    "type": WSMessageType.ERROR,
                    "error": f"Unexpected error: {str(e)}"
                }))
    except WebSocketDisconnect:
        print("WebSocket connection closed")
    except Exception as e:
        print(f"WebSocket error: {str(e)}")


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

        return ChatResponse(
            message=response.content,
            session_id=conversation.session_id
        )
    except Exception as e:
        raise HTTPException(status_code=500,
                            detail=f"Something went wrong, an error occurred: {str(e)}")


@app.post("/session/new", response_model=SessionResponse)
async def new_chat_session():
    conversation = ConversationHistory()
    conversation_sessions[conversation.session_id] = conversation
    return SessionResponse(
        session_id=conversation.session_id,
        message="Welcome to the Developer Sandbox Assistant!"
    )


@app.delete("/session/{session_id}", response_model=SessionResponse)
async def clear_session(session_id: str):
    if session_id not in conversation_sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    conversation_sessions[session_id].clear_history()

    return SessionResponse(
        session_id=session_id,
        message="Session history cleared"
    )


@app.get("/health")
async def health():
    return {"status": "healthy"}


def run_chatbot():
    print(
        "🤖 Welcome to the Developer Sandbox Assistant! Type 'quit', 'exit', or 'bye' to end the conversation.")
    print("Type 'clear' to reset conversation history.\n")

    memory = ConversationHistory()

    while True:
        try:
            user_input = input("\n> ").strip()

            # for exit commands
            if user_input.lower() in ["quit", "exit", "bye"]:
                print("\n👋 Conversation ended.")
                break

            if user_input.lower() == "clear":
                memory.clear_history()
                print("\n🧹 Conversation history cleared.")
                continue

            if not user_input:
                continue

            memory.add_user_message(user_input)

            print("Thinking...")
            response = model.invoke(memory.get_messages())
            memory.add_assistant_message(response.content)

            print(f"\nAssistant: {response.content}")

        except KeyboardInterrupt:
            print("\n👋 Conversation ended.")
            break

        except Exception as e:
            print(f"🚨 Something went wrong, an error occurred: {e}")
            print("Please try again.")


def generate_response_with_retry(message, max_retries=3):
    for attempt in range(max_retries):
        try:
            response = model.invoke(message)
            return response.content
        except Exception as e:
            if attempt == max_retries - 1:
                return f"❌ Sorry, I'm having trouble connecting. Error: {str(e)}"
            print(
                f"Error while connecting to the model, retrying... ({attempt + 1}/{max_retries})")
            time.sleep(2)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
    # run_chatbot()
