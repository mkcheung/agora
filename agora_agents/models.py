import os

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

def make_model(llm_model="AGORA_AGENT_MODEL"):
    return ChatOpenAI(
        model=os.getenv(llm_model, "gpt-5.4-mini"),
        timeout=45,
        max_retries=1
    )