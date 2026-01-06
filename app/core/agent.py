# app/core/agent.py

import json
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

from app.config import settings
from app.utils.logger import get_logger
from app.models.schemas import (
    ChatResponse,
    IntentType,
    ToolCall,
    ChatMessage,
    Conversation,
)
from app.core.llm import LLMOrchestrator
from app.core.rag import RAGSystem

logger = get_logger(__name__)

# ----------------------------------------------------------------------
# Simple file-backed "database" (JSON in data/ folder)
# ----------------------------------------------------------------------

DATA_DIR = Path("data")


def load_json(name: str) -> List[Dict[str, Any]]:
    path = DATA_DIR / name
    if not path.exists():
        logger.warning(f"Data file not found: {path}")
        return []
    try:
        return json.load(path.open("r", encoding="utf-8"))
    except Exception as e:
        logger.error(f"Failed to load {path}: {e}")
        return []


ORDERS: Dict[str, Dict[str, Any]] = {
    o["order_id"]: o for o in load_json("orders.json")
}
RETURNS: Dict[str, Dict[str, Any]] = {
    r["order_id"]: r for r in load_json("returns.json")
}

# ----------------------------------------------------------------------
# Tool implementations
# ----------------------------------------------------------------------


class CustomerSupportTools:
    @staticmethod
    def get_order_status(order_id: str) -> Dict[str, Any]:
        order = ORDERS.get(order_id)
        if not order:
            return {
                "success": False,
                "error": f"Order {order_id} not found",
                "data": None,
            }
        return {"success": True, "data": order}

    @staticmethod
    def get_payment_status(order_id: str) -> Dict[str, Any]:
        order = ORDERS.get(order_id)
        if not order:
            return {
                "success": False,
                "error": f"Order {order_id} not found",
                "data": None,
            }
        payment = order.get("payment", {})
        return {"success": True, "data": payment}

    @staticmethod
    def get_return_status(order_id: str) -> Dict[str, Any]:
        ret = RETURNS.get(order_id)
        if not ret:
            return {
                "success": False,
                "error": f"No return/cancellation found for {order_id}",
                "data": None,
            }
        return {"success": True, "data": ret}

    @staticmethod
    def get_refund_policy() -> Dict[str, Any]:
        return {
            "success": True,
            "data": {
                "return_window": "30 days from delivery",
                "refund_timeline": "5–7 business days after approval",
                "restocking_fee": "10% for non‑defective opened items",
            },
        }

    @staticmethod
    def escalate_to_human(reason: str, priority: str = "normal") -> Dict[str, Any]:
        return {
            "success": True,
            "data": {
                "ticket_id": "TKT-123456",
                "status": "escalated",
                "priority": priority,
                "reason": reason,
            },
        }


# ----------------------------------------------------------------------
# Agent orchestrator
# ----------------------------------------------------------------------


class AgentOrchestrator:
    def __init__(self, llm: LLMOrchestrator, rag: RAGSystem) -> None:
        self.llm = llm
        self.rag = rag
        self.tools = CustomerSupportTools()
        self.conversations: Dict[str, Conversation] = {}
        self.tool_registry = {
            "get_order_status": self.tools.get_order_status,
            "get_payment_status": self.tools.get_payment_status,
            "get_return_status": self.tools.get_return_status,
            "get_refund_policy": self.tools.get_refund_policy,
            "escalate_to_human": self.tools.escalate_to_human,
        }

    # ---------------- Conversation helpers ----------------

    def get_conversation(self, conversation_id: str) -> Conversation:
        if conversation_id not in self.conversations:
            self.conversations[conversation_id] = Conversation(
                id=conversation_id,
                customer_id=None,
                messages=[],
            )
        return self.conversations[conversation_id]

    def _trim_history(self, conv: Conversation) -> None:
        max_turns = settings.MAX_CONVERSATION_TURNS
        if len(conv.messages) > max_turns * 2:
            conv.messages = conv.messages[-max_turns * 2 :]


    # ---------------- Prompt building ----------------

    def build_system_prompt(self, intent: IntentType) -> str:
        base = (
            "You are an expert e-commerce customer support AI assistant for a modern online store.\n"
            "You help with orders, payments, shipping, returns, refunds, and account questions.\n"
            "Always be concise, truthful, and friendly. If you are unsure, say so and offer to escalate.\n"
        )
        return base + f"\nCurrent intent: {intent.value}\n"


    # ---------------- Tool execution ----------------

    def execute_tool(self, tool_name: str, arguments: Dict[str, Any]) -> ToolCall:
        start = time.time()
        if tool_name not in self.tool_registry:
            return ToolCall(
                tool_name=tool_name,
                arguments=arguments,
                result={"error": "Tool not found"},
                success=False,
                error=f"Unknown tool: {tool_name}",
                execution_time=time.time() - start,
            )

        try:
            func = self.tool_registry[tool_name]
            result = func(**arguments)
            return ToolCall(
                tool_name=tool_name,
                arguments=arguments,
                result=result,
                success=result.get("success", False),
                error=result.get("error"),
                execution_time=time.time() - start,
            )
        except Exception as e:
            logger.error(f"Tool execution failed: {tool_name}: {e}")
            return ToolCall(
                tool_name=tool_name,
                arguments=arguments,
                result={"error": str(e)},
                success=False,
                error=str(e),
                execution_time=time.time() - start,
            )


    # ---------------- Main entrypoint ----------------

    def process_message(
        self,
        message: str,
        conversation_id: str,
        customer_id: Optional[str] = None,
    ) -> ChatResponse:
        """Main entry point used by the FastAPI /api/chat endpoint."""

        # 1) Get / create conversation
        conv = self.get_conversation(conversation_id)
        if customer_id:
            conv.customer_id = customer_id

        self._trim_history(conv)

        # 2) Classify intent
        intent, intent_conf = self.llm.get_intent(message)

        # 3) Retrieve RAG context
        context, sources = self.rag.build_context(message)
        system_prompt = self.build_system_prompt(intent)

        # 3a) For order_status, always hit the order DB first
        auto_tool_result = None
        tools_used: List[str] = []
        if intent == IntentType.ORDER_STATUS:
            # very simple pattern to extract order id like ORD-2024-001
            import re

            m = re.search(r"\bORD-\d{4}-\d{3}\b", message)
            if m:
                order_id = m.group(0)
                tr = self.execute_tool("get_order_status", {"order_id": order_id})
                tools_used.append("get_order_status")
                auto_tool_result = tr.result
                # if found, give LLM a short summary to ground it
                if tr.success and tr.result.get("data"):
                    summary = json.dumps(tr.result["data"], indent=2)
                    context = f"ORDER_DATA:\n{summary}\n\n" + context


        # 4) Generate initial response
        response_text = self.llm.generate_response(
            context=context,
            user_message=message,
            conversation_history=conv.messages,
            system_prompt=system_prompt + "\n\nCONTEXT:\n" + context,
        )

        # 5) Execute tool calls found in the response (if any)
        tools_used: List[str] = []
        for tc in self.llm.extract_tool_calls(response_text):
            tool_name = tc["tool"]
            args = tc["arguments"]
            exec_result = self.execute_tool(tool_name, args)
            tools_used.append(tool_name)
            if exec_result.success:
                data_str = json.dumps(exec_result.result.get("data", {}), indent=2)
                response_text += f"\n\nTool result ({tool_name}):\n{data_str}"

        # 6) Update conversation history
        conv.messages.append(ChatMessage(role="user", content=message))
        conv.messages.append(ChatMessage(role="assistant", content=response_text))
        conv.updated_at = datetime.utcnow()

        # 7) Build ChatResponse returned to API
        return ChatResponse(
            response=response_text,
            intent=intent,
            confidence=intent_conf,
            tools_used=tools_used,
            sources=sources,
            escalated=False,
            escalation_reason=None,
            conversation_id=conversation_id,
            follow_up_actions=[],
        )
