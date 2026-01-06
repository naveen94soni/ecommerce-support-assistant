import json
import time
from abc import ABC, abstractmethod
from typing import Dict, List, Any, Tuple

from openai import OpenAI, RateLimitError, APIError
from app.config import settings
from app.utils.logger import get_logger
from app.models.schemas import ChatMessage, IntentType

logger = get_logger(__name__)


class LLMProvider(ABC):
    @abstractmethod
    def generate(
        self,
        messages: List[Dict[str, str]],
        system_prompt: str,
        temperature: float,
    ) -> str:
        ...


class OpenAIProvider(LLMProvider):
    def __init__(self) -> None:
        if not settings.OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY not configured")

        self.client = OpenAI(
            api_key=settings.OPENAI_API_KEY,
            base_url=settings.OPENAI_BASE_URL,
        )
        self.model = settings.OPENAI_MODEL

    def generate(
        self,
        messages: List[Dict[str, str]],
        system_prompt: str,
        temperature: float | None = None,
    ) -> str:
        if temperature is None:
            temperature = settings.TEMPERATURE

        try:
            resp = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "system", "content": system_prompt}, *messages],
                temperature=temperature,
                max_tokens=settings.MAX_TOKENS,
                top_p=0.95,
            )
            return resp.choices[0].message.content or ""
        except RateLimitError:
            logger.warning("Rate limit hit; retrying...")
            time.sleep(2)
            return self.generate(messages, system_prompt, temperature)
        except APIError as e:
            logger.error(f"OpenAI API error: {e}")
            raise


class LLMOrchestrator:
    def __init__(self) -> None:
        self.provider = OpenAIProvider()

    def get_intent(self, message: str) -> Tuple[IntentType, float]:
        system_prompt = (
            "You are an e-commerce support classifier.\n"
            "Return JSON: {\"intent\": \"order_status\", \"confidence\": 0.95}.\n"
            "Valid intents: "
            "order_status, returns, refunds, payment_issues, shipping, "
            "product_info, account, technical, faq, escalation."
        )
        try:
            out = self.provider.generate(
                [{"role": "user", "content": message}],
                system_prompt,
                temperature=0.3,
            )
            data = json.loads(out)
            return IntentType(data["intent"]), float(data["confidence"])
        except Exception as e:
            logger.error(f"Intent classification failed: {e}")
            return IntentType.FAQ, 0.5

    def generate_response(
        self,
        context: str,
        user_message: str,
        conversation_history: List[ChatMessage],
        system_prompt: str,
    ) -> str:
        messages: List[Dict[str, str]] = []
        for msg in conversation_history[-8:]:
            messages.append({"role": msg.role, "content": msg.content})
        messages.append({"role": "user", "content": user_message})

        return self.provider.generate(
            messages,
            system_prompt,
            temperature=settings.TEMPERATURE,
        )

    def extract_tool_calls(self, response: str) -> List[Dict[str, Any]]:
        import re

        pattern = r"\[TOOL:\s*(\w+)\((.*?)\)\]"
        calls: List[Dict[str, Any]] = []
        for tool_name, args_str in re.findall(pattern, response):
            try:
                args = json.loads("{" + args_str + "}")
                calls.append({"tool": tool_name, "arguments": args})
            except json.JSONDecodeError:
                logger.warning(f"Failed to parse tool call: {tool_name}({args_str})")
        return calls

    def detect_hallucination(self, response: str, context: str) -> float:
        # Simple, cheap heuristic stub – returns medium risk by default
        return 0.3
