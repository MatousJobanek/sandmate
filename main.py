import getpass
import os
import time
from dotenv import load_dotenv
from langchain.chat_models import init_chat_model

load_dotenv()

base_url = "https://generativelanguage.googleapis.com/v1beta/",
model = "gemini-2.0-flash"
model_provider = "google_genai"

class ConversationHistroy:
    def __init__(self, system_prompt="You are helpful assistant helping OpenShift developer managing his or her own namespace." ):
        self.messages = [{"role": "system", "content": system_prompt}]
    
    def add_user_message(self, content):
        self.messages.append({"role":"user", "content": content})
    
    def add_assistant_message(self, content):
        self.messages.append({"role":"assistant", "content": content})
    
    def get_messages(self):
        return self.messages

    def clear_history(self):
        system_context = self.messages[0]
        self.messages = [system_context]

model = init_chat_model(model, model_provider=model_provider)

def run_chatbot():
    print("🤖 Welcome to the Developer Sandbox Assistant! Type 'quit', 'exit', or 'bye' to end the conversation.")
    print("Type 'clear' to reset conversation history.\n")

    memory = ConversationHistroy()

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
            print(f"Error while connecting to the model, retrying... ({attempt + 1}/{max_retries})")
            time.sleep(2)

if __name__ == "__main__":
    run_chatbot()

