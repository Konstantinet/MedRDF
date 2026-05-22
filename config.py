import os
from pathlib import Path
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

load_dotenv()

class Settings(BaseSettings):
    # LLM configuration
    llm_provider: str = "deepseek"  # deepseek, openai, ollama
    deepseek_api_key: str = os.getenv("DEEPSEEK_API_KEY", "")
    deepseek_model: str = "deepseek-chat"
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_model: str = "gpt-4"
    ollama_url: str = os.getenv("OLLAMA_URL", "http://localhost:11434")
    ollama_model: str = "llama3"
    openrouter_api_key: str = os.getenv("OPENROUTER_API_KEY", "")
    openrouter_model: str = os.getenv("OPENROUTER_MODEL", "google/gemini-2.0-flash-exp:free")
    openrouter_base_url: str = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    openrouter_max_tokens: int = int(os.getenv("OPENROUTER_MAX_TOKENS", "4096"))
    openrouter_temperature: float = float(os.getenv("OPENROUTER_TEMPERATURE", "0.2"))
    openrouter_use_responses_api: bool = os.getenv("OPENROUTER_USE_RESPONSES_API", "false").lower() == "true"
    
    # Paths
    app_data_dir: Path = Path(os.getenv("APPDATA", str(Path.home()))) / "ClinicalOntologyApp"
    ontology_dir: Path = app_data_dir / "ontologies"
    
    # Generation settings
    max_retries: int = 3
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.ontology_dir.mkdir(parents=True, exist_ok=True)

settings = Settings()