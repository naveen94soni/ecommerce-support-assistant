import os
import json
import uuid
from typing import Optional, Dict, List, Any, Tuple
from datetime import datetime
from abc import ABC, abstractmethod
import time

from openai import OpenAI, RateLimitError, APIError
from app.config import settings
from app.utils.logger import get_logger
from app.models.schemas import (
    ChatResponse, IntentType, ToolCall, ChatMessage, Conversation
)

logger = get_logger(__name__)

class LLMProvider(ABC):
    """Abstract base class for LLM providers"""
    
    @abstractmethod
    def generate(self, messages: List[Dict[str, str]], 
                 system_prompt: str, temperature: float) -> str:
        pass

class OpenAIProvider(LLMProvider):
    """OpenAI GPT provider"""
    
    def __init__(self):
        if not settings.OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY not configured")
        self.client = OpenAI(api_key=settings.OPENAI_API_KEY)
        self.model = settings.OPENAI_MODEL
        
    def generate(self, messages: List[Dict[str, str]], 
                 system_prompt: str, temperature: float = None) -> str:
        """Generate response using OpenAI API"""
        if temperature is None:
            temperature = settings.TEMPERATURE
            
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    *messages
                ],
                temperature=temperature,
                max_tokens=settings.MAX_TOKENS,
                top_p=0.95,
            )
            return response.choices[0].message.content
            
        except RateLimitError:
            logger.warning("Rate limit hit, retrying...")
            time.sleep(2)
            return self.generate(messages, system_prompt, temperature)
        except APIError as e:
            logger.error(f"OpenAI API error: {e}")
            raise

class LLMOrchestrator:
    """Orchestrates LLM interactions with caching and retry logic"""
    
    def __init__(self):
        self.provider = OpenAIProvider()
        self.request_cache = {}
        self.max_retries = 3
        
    def get_intent(self, message: str) -> Tuple[IntentType, float]:
        """Classify message intent with confidence score"""
        system_prompt = """You are an expert e-commerce support classifier.
        
        Classify the customer message into one of these intents:
        - order_status: Track order, delivery time, shipping info
        - returns: Return process, return eligibility, return conditions
        - refunds: Refund status, refund timeline, refund eligibility
        - payment_issues: Payment failed, billing, payment methods
        - shipping: Shipping costs, shipping methods, international shipping
        - product_info: Product details, availability, specifications
        - account: Login issues, account settings, password reset
        - technical: Website issues, app errors, technical problems
        - faq: General questions
        
        Respond with JSON: {"intent": "order_status", "confidence": 0.95}"""
        
        try:
            response = self.provider.generate(
                [{"role": "user", "content": message}],
                system_prompt,
                temperature=0.3  # Lower temperature for classification
            )
            
            data = json.loads(response)
            intent = IntentType(data["intent"])
            confidence = float(data["confidence"])
            return intent, confidence
            
        except (json.JSONDecodeError, KeyError, ValueError) as e:
            logger.error(f"Intent classification failed: {e}")
            return IntentType.FAQ, 0.5

    def generate_response(self, context: str, user_message: str,
                         conversation_history: List[ChatMessage],
                         system_prompt: str) -> str:
        """Generate contextual response with conversation history"""
        
        messages = []
        
        # Add conversation history (last 4 turns)
        for msg in conversation_history[-8:]:
            messages.append({
                "role": msg.role,
                "content": msg.content
            })
        
        # Add current message
        messages.append({
            "role": "user",
            "content": user_message
        })
        
        try:
            response = self.provider.generate(
                messages,
                system_prompt,
                temperature=settings.TEMPERATURE
            )
            return response
            
        except APIError as e:
            logger.error(f"Response generation failed: {e}")
            raise

    def extract_tool_calls(self, response: str) -> List[Dict[str, Any]]:
        """Extract tool calls from LLM response"""
        tool_calls = []
        
        # Look for patterns like [TOOL: tool_name(...)]
        import re
        pattern = r'\[TOOL:\s*(\w+)\((.*?)\)\]'
        
        matches = re.findall(pattern, response)
        for tool_name, args_str in matches:
            try:
                # Parse arguments (simplified JSON)
                args = json.loads(f"{{{args_str}}}")
                tool_calls.append({
                    "tool": tool_name,
                    "arguments": args
                })
            except json.JSONDecodeError:
                logger.warning(f"Failed to parse tool call: {tool_name}({args_str})")
        
        return tool_calls

    def detect_hallucination(self, response: str, context: str) -> float:
        """Detect potential hallucinations in response"""
        system_prompt = """Analyze if the response contains information not present in the context.
        
        Respond with JSON: {"hallucination_risk": 0.2, "issues": ["specific hallucination"]}
        
        Context:
        {context}
        
        Response:
        {response}""".format(context=context, response=response)
        
        try:
            result = self.provider.generate(
                [{"role": "user", "content": "Analyze for hallucinations"}],
                system_prompt,
                temperature=0.3
            )
            data = json.loads(result)
            return float(data.get("hallucination_risk", 0.5))
        except Exception as e:
            logger.warning(f"Hallucination detection failed: {e}")
            return 0.5
