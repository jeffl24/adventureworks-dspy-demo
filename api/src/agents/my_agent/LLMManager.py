from langchain_core.prompts import ChatPromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI
from src.agents.my_agent.logger import agent_logger as log
import os
from dotenv import load_dotenv

load_dotenv()


class LLMManager:
    # Use gemini-2.5-pro for all nodes
    MODEL = "gemini-2.5-pro"
    
    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")
        
        self.llm = ChatGoogleGenerativeAI(
            model=self.MODEL,
            temperature=0,
            google_api_key=api_key,
        )
        
        log.info(f"LLMManager initialized with {self.MODEL}")

    def invoke(self, prompt: ChatPromptTemplate, **kwargs) -> str:
        """Invoke the LLM model."""
        messages = prompt.format_messages(**kwargs)
        log.info(f"Sending request to {self.MODEL}...")
        response = self.llm.invoke(messages)
        log.info(f"LLM response received ({len(response.content)} characters)")
        return response.content
    
    def invoke_flash(self, prompt: ChatPromptTemplate, **kwargs) -> str:
        """Invoke the LLM model (same as invoke - using gemini-2.5-pro for all)."""
        return self.invoke(prompt, **kwargs)
