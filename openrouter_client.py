import os
from typing import Optional, Dict, Any, List
from openrouter import OpenRouter
from loguru import logger
from config import settings


class OpenRouterClient:
    """
    Клиент для работы с API OpenRouter.
    Полностью совместим с интерфейсом LLMClient, ожидаемым в приложении.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        http_referer: Optional[str] = None,
        x_title: Optional[str] = None,
        x_categories: Optional[str] = None,
        max_tokens: int = 4096,
        temperature: float = 0.2,
        use_responses_api: bool = False,
    ):
        """
        Инициализация клиента OpenRouter.

        Args:
            api_key: API-ключ OpenRouter (sk-or-v1-...). Если не указан, берётся из settings
            model: Идентификатор модели. Если не указан, берётся из settings
            http_referer: URL вашего приложения для идентификации в статистике
            x_title: Отображаемое имя приложения
            x_categories: Категории приложения через запятую
            max_tokens: Максимальное количество токенов в ответе
            temperature: Температура генерации (0.0-2.0)
            use_responses_api: Использовать ли Responses API (бета) вместо Chat Completions
        """
        self.api_key = api_key or settings.openrouter_api_key
        self.model = model or settings.openrouter_model
        self.http_referer = http_referer or "http://localhost:8000"
        self.x_title = x_title or "Clinical Ontology RAG"
        self.x_categories = x_categories or "medical,ontology,diagnosis"
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.use_responses_api = use_responses_api

        if not self.api_key:
            raise ValueError(
                "OPENROUTER_API_KEY не установлен. "
                "Проверьте переменные окружения или настройки."
            )

        logger.info(f"Initializing OpenRouterClient with model: {self.model}")

    def _get_client(self) -> OpenRouter:
        """Создаёт и возвращает контекстный менеджер OpenRouter."""
        return OpenRouter(
            api_key=self.api_key,
            http_referer=self.http_referer,
            x_open_router_title=self.x_title,
            x_open_router_categories=self.x_categories,
        )

    def generate(self, prompt: str) -> str:
        """
        Отправляет запрос к модели и возвращает текстовый ответ.

        Args:
            prompt: Текст запроса (промпт)

        Returns:
            str: Ответ модели
        """
        with self._get_client() as open_router:
            messages = [{"role": "user", "content": prompt}]

            try:
                if self.use_responses_api:
                    response = self._generate_via_responses_api(open_router, messages)
                else:
                    response = self._generate_via_chat_api(open_router, messages)

                logger.info(f"Response received from {self.model}, tokens used: ")
                return response

            except Exception as e:
                logger.error(f"OpenRouter generation failed: {e}")
                self._handle_api_error(e)
                raise RuntimeError(f"OpenRouter request failed: {e}")

    def _generate_via_chat_api(self, open_router: OpenRouter, messages: List[Dict]) -> Dict[str, Any]:
        """
        Отправляет запрос через Chat Completions API (основной метод).

        Returns:
            Dict с ключами: content, usage, model, id, created
        """
        res = open_router.chat.send(
            messages=messages,
            model=self.model,
            stream=False,
        )
        print(res)
        content = None
        usage = {}
        response_id = None
        created = None
        model_used = None

        content = res.choices[0].message.content

        if not content:
            raise RuntimeError("Empty response from OpenRouter")

        logger.debug(f"Chat API response - model: {model_used}, id: {response_id}, created: {created}")

        return {
            content
        }

    def _generate_via_responses_api(self, open_router: OpenRouter, messages: List[Dict]) -> Dict[str, Any]:
        """
        Отправляет запрос через Responses API (бета-функция).

        Returns:
            Dict с ключами: content, usage, model, id
        """
        res = open_router.beta.responses.send(
            input=messages,
            model=self.model,
            max_output_tokens=self.max_tokens,
            temperature=self.temperature,
            stream=False,
        )

        content = None
        usage = {}
        response_id = None
        model_used = None

        with res as event_stream:
            for event in event_stream:
                if isinstance(event, CompletionChunkEvent):
                    content = event.choices[0].message.content if event.choices else None
                    usage = event.usage.__dict__ if event.usage else {}
                    response_id = event.id
                    model_used = event.model
                elif hasattr(event, 'error') and event.error:
                    raise RuntimeError(f"API error: {event.error}")

        if not content:
            raise RuntimeError("Empty response from OpenRouter")

        return {
            "content": content,
            "usage": usage,
            "model": model_used,
            "id": response_id,
        }

    def generate_with_feedback(self, original_prompt: str, error: str, previous_output: str) -> str:
        """
        Повторная генерация с учётом ошибки.

        Args:
            original_prompt: Исходный промпт
            error: Текст ошибки
            previous_output: Предыдущий некорректный вывод

        Returns:
            str: Исправленный ответ модели
        """
        feedback_prompt = f"""
The previous attempt generated the following output:
{previous_output}

It failed with error:
{error}

Please correct the output and provide only the corrected version (no extra text).
Original task: {original_prompt}
"""
        return self.generate(feedback_prompt)

    def get_available_models(self) -> List[Dict]:
        """
        Получает список доступных моделей из OpenRouter.

        Returns:
            List[Dict]: Список моделей с их характеристиками
        """
        with self._get_client() as open_router:
            try:
                response = open_router.models.list()
                models = []
                for model in response.data:
                    models.append({
                        "id": model.id,
                        "name": model.name,
                        "context_length": getattr(model, "context_length", None),
                        "pricing": getattr(model, "pricing", {}),
                    })
                return models
            except Exception as e:
                logger.error(f"Failed to fetch models: {e}")
                return []

    def get_credits(self) -> Dict[str, Any]:
        """
        Получает информацию о кредитах.

        Returns:
            Dict: Информация о кредитах (total_credits, total_usage, remaining)
        """
        with self._get_client() as open_router:
            try:
                response = open_router.auth.key.get()
                return {
                    "credits": getattr(response, "credits", 0),
                    "usage": getattr(response, "usage", 0),
                }
            except Exception as e:
                logger.error(f"Failed to fetch credits: {e}")
                return {}

    def _handle_api_error(self, error: Exception) -> None:
        """
        Обрабатывает специфические ошибки OpenRouter API.

        Аргументы:
            error: Исключение, возникшее при запросе
        """
        error_msg = str(error).lower()
        if "402" in error_msg or "payment" in error_msg:
            logger.error("OpenRouter: Insufficient credits. The model may require payment.")
        elif "429" in error_msg or "rate" in error_msg:
            logger.warning("OpenRouter: Rate limit exceeded. Consider using free models or adding credits.")
        elif "401" in error_msg or "unauthorized" in error_msg:
            logger.error("OpenRouter: Invalid API key. Check your OPENROUTER_API_KEY.")
        elif "404" in error_msg:
            logger.error(f"OpenRouter: Model '{self.model}' not found. Check model identifier.")


def get_openrouter_client() -> OpenRouterClient:
    """Фабричная функция для создания клиента OpenRouter."""
    return OpenRouterClient(
        api_key=settings.openrouter_api_key,
        model=settings.openrouter_model,
        max_tokens=getattr(settings, "openrouter_max_tokens", 4096),
        temperature=getattr(settings, "openrouter_temperature", 0.2),
    )