from abc import ABC, abstractmethod
import requests
import json
from loguru import logger
from openrouter_client import get_openrouter_client

class LLMClient(ABC):
    @abstractmethod
    def generate(self, prompt: str) -> str:
        pass

    def generate_with_feedback(self, prompt: str, error: str, previous_output: str) -> str:
        feedback_prompt = f"""
The previous attempt generated the following output:
{previous_output}

It failed with error:
{error}

Please correct the output and provide only the corrected version (no extra text).
Original task: {prompt}
"""
        return self.generate(feedback_prompt)

class DeepSeekClient(LLMClient):
    def __init__(self, api_key: str, model: str = "deepseek-chat"):
        self.api_key = api_key
        self.model = model
        self.url = "https://api.deepseek.com/v1/chat/completions"
        
    def generate(self, prompt: str) -> str:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        data = {
            "model": self.model,
            "messages": [{"role": "user", "content": str(prompt)}],
            "temperature": 0.2
        }
        try:
            response = requests.post(self.url, headers=headers, json=data, timeout=60)
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"]
        except Exception as e:
            logger.error(f"DeepSeek API error: {e}")
            raise RuntimeError(f"LLM request failed: {e}")

class OpenAIClient(LLMClient):
    def __init__(self, api_key: str, model: str = "gpt-4"):
        self.api_key = api_key
        self.model = model
        self.url = "https://api.openai.com/v1/chat/completions"
        
    def generate(self, prompt: str) -> str:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        data = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2
        }
        try:
            response = requests.post(self.url, headers=headers, json=data, timeout=60)
            response.raise_for_status()
            return response.json()["choices"][0]["message"]["content"]
        except Exception as e:
            logger.error(f"OpenAI API error: {e}")
            raise RuntimeError(f"LLM request failed: {e}")

class OllamaClient(LLMClient):
    def __init__(self, url: str = "http://localhost:11434", model: str = "llama3"):
        self.url = url
        self.model = model
        
    def generate(self, prompt: str) -> str:
        try:
            response = requests.post(
                f"{self.url}/api/generate",
                json={"model": self.model, "prompt": prompt, "stream": False},
                timeout=120
            )
            response.raise_for_status()
            return response.json()["response"]
        except Exception as e:
            logger.error(f"Ollama error: {e}")
            raise RuntimeError(f"Ollama request failed: {e}")

def get_llm_client():
    from config import settings
    if settings.llm_provider == "deepseek":
        if not settings.deepseek_api_key:
            raise ValueError("DEEPSEEK_API_KEY not set")
        return DeepSeekClient(settings.deepseek_api_key, settings.deepseek_model)
    elif settings.llm_provider == "openai":
        if not settings.openai_api_key:
            raise ValueError("OPENAI_API_KEY not set")
        return OpenAIClient(settings.openai_api_key, settings.openai_model)
    elif settings.llm_provider == "openrouter":
        if not settings.openrouter_api_key:
            raise ValueError("OPENROUTER_API_KEY not set")
        return get_openrouter_client()
    elif settings.llm_provider == "ollama":
        return OllamaClient(settings.ollama_url, settings.ollama_model)
    else:
        raise ValueError(f"Unknown provider: {settings.llm_provider}")