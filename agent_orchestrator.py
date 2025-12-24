import json
import uuid
import time
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime, timedelta
import random
from enum import Enum

from app.config import settings
from app.utils.logger import get_logger
from app.models.schemas import (
    ChatResponse, IntentType, ToolCall, ChatMessage, Conversation
)

logger = get_logger(__name__)

# Mock Database
MOCK_ORDERS = {
    "ORD-2024-001": {
        "customer_id": "cust_123",
        "items": ["Laptop", "USB Cable"],
        "total": 999.99,
        "status": "delivered",
        "order_date": "2024-01-15",
        "delivery_date": "2024-01-20",
        "tracking_number": "TRACK-123456"
    },
    "ORD-2024-002": {
        "customer_id": "cust_123",
        "items": ["Wireless Mouse"],
        "total": 29.99,
        "status": "in_transit",
        "order_date": "2024-01-10",
        "estimated_delivery": "2024-01-22",
        "tracking_number": "TRACK-789012"
    }
}

MOCK_RETURNS = {
    "RET-001": {
        "order_id": "ORD-2024-001",
        "customer_id": "cust_123",
        "reason": "Item damaged",
        "status": "approved",
        "created_date": "2024-01-21",
        "refund_amount": 99.99,
        "refund_status": "processing"
    }
}

POLICIES = {
    "return_window": "30 days",
    "refund_timeline": "5-7 business days",
    "shipping_free_threshold": 50,
    "international_shipping": True,
    "damage_replacement": True,
    "price_match_guarantee": True
}

class CustomerSupportTools:
    """Mock tools for customer support operations"""
    
    @staticmethod
    def get_order_status(order_id: str) -> Dict[str, Any]:
        """Get order status"""
        if order_id not in MOCK_ORDERS:
            return {
                "success": False,
                "error": f"Order {order_id} not found",
                "data": None
            }
        
        order = MOCK_ORDERS[order_id]
        return {
            "success": True,
            "data": {
                "order_id": order_id,
                "status": order["status"],
                "items": order["items"],
                "total": order["total"],
                "order_date": order["order_date"],
                "tracking_number": order.get("tracking_number"),
                "estimated_delivery": order.get("estimated_delivery"),
                "delivery_date": order.get("delivery_date")
            }
        }
    
    @staticmethod
    def create_return_request(order_id: str, reason: str) -> Dict[str, Any]:
        """Create return request"""
        if order_id not in MOCK_ORDERS:
            return {"success": False, "error": f"Order not found"}
        
        order = MOCK_ORDERS[order_id]
        
        # Check return window (30 days)
        order_date = datetime.strptime(order["order_date"], "%Y-%m-%d")
        if datetime.now() - order_date > timedelta(days=30):
            return {"success": False, "error": "Return window expired"}
        
        ret_id = f"RET-{str(uuid.uuid4())[:3].upper()}"
        return_data = {
            "return_id": ret_id,
            "order_id": order_id,
            "reason": reason,
            "status": "approved",
            "refund_amount": order["total"] * 0.9,  # 10% restocking fee
            "estimated_refund_date": (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d")
        }
        
        MOCK_RETURNS[ret_id] = return_data
        return {"success": True, "data": return_data}
    
    @staticmethod
    def get_return_status(return_id: str) -> Dict[str, Any]:
        """Get return status"""
        if return_id not in MOCK_RETURNS:
            return {"success": False, "error": f"Return {return_id} not found"}
        
        return_data = MOCK_RETURNS[return_id]
        return {"success": True, "data": return_data}
    
    @staticmethod
    def get_refund_policy() -> Dict[str, Any]:
        """Get refund policy"""
        return {
            "success": True,
            "data": {
                "policy": POLICIES,
                "details": {
                    "standard_return": "30 days for full refund",
                    "defective_items": "Full refund within 60 days",
                    "processing_time": "5-7 business days after receiving item",
                    "restocking_fee": "10% for non-defective returns",
                    "expedited_refund": "Available for $9.99"
                }
            }
        }
    
    @staticmethod
    def search_faq(query: str) -> Dict[str, Any]:
        """Search FAQ knowledge base"""
        # Mock FAQ results
        faqs = {
            "shipping": "We offer free shipping on orders over $50. Standard shipping takes 5-7 business days.",
            "returns": "You have 30 days to return items for a full refund (minus 10% restocking fee).",
            "payment": "We accept all major credit cards, PayPal, and Apple Pay.",
            "tracking": "You'll receive a tracking number via email once your order ships.",
            "international": "We ship to 50+ countries. International shipping varies by location.",
        }
        
        best_match = None
        max_score = 0
        
        for key, answer in faqs.items():
            # Simple keyword matching
            if any(word in query.lower() for word in key.split()):
                max_score = len(key)
                best_match = answer
        
        if best_match:
            return {
                "success": True,
                "data": {"answer": best_match, "category": key}
            }
        
        return {
            "success": False,
            "error": "No matching FAQ found",
            "data": None
        }

    @staticmethod
    def escalate_to_human(reason: str, priority: str = "normal") -> Dict[str, Any]:
        """Escalate to human agent"""
        ticket_id = f"TKT-{str(uuid.uuid4())[:8].upper()}"
        return {
            "success": True,
            "data": {
                "ticket_id": ticket_id,
                "status": "escalated",
                "priority": priority,
                "reason": reason,
                "estimated_wait_time": "5-10 minutes",
                "message": f"Your ticket {ticket_id} has been escalated to our support team."
            }
        }

class AgentOrchestrator:
    """Orchestrates agent decisions and tool calling"""
    
    def __init__(self, llm_orchestrator, rag_system):
        self.llm = llm_orchestrator
        self.rag = rag_system
        self.tools = CustomerSupportTools()
        self.conversations: Dict[str, Conversation] = {}
        self.tool_registry = {
            "get_order_status": self.tools.get_order_status,
            "create_return_request": self.tools.create_return_request,
            "get_return_status": self.tools.get_return_status,
            "get_refund_policy": self.tools.get_refund_policy,
            "search_faq": self.tools.search_faq,
            "escalate_to_human": self.tools.escalate_to_human,
        }
    
    def get_conversation(self, conversation_id: str) -> Conversation:
        """Get or create conversation"""
        if conversation_id not in self.conversations:
            self.conversations[conversation_id] = Conversation(
                id=conversation_id,
                customer_id=None
            )
        return self.conversations[conversation_id]
    
    def execute_tool(self, tool_name: str, arguments: Dict[str, Any]) -> ToolCall:
        """Execute a tool and return result"""
        start_time = time.time()
        
        if tool_name not in self.tool_registry:
            return ToolCall(
                tool_name=tool_name,
                arguments=arguments,
                result={"error": "Tool not found"},
                success=False,
                error=f"Unknown tool: {tool_name}",
                execution_time=time.time() - start_time
            )
        
        try:
            tool_func = self.tool_registry[tool_name]
            result = tool_func(**arguments)
            
            return ToolCall(
                tool_name=tool_name,
                arguments=arguments,
                result=result,
                success=result.get("success", False),
                error=result.get("error"),
                execution_time=time.time() - start_time
            )
        except Exception as e:
            logger.error(f"Tool execution failed: {tool_name}: {e}")
            return ToolCall(
                tool_name=tool_name,
                arguments=arguments,
                result={"error": str(e)},
                success=False,
                error=str(e),
                execution_time=time.time() - start_time
            )
    
    def build_system_prompt(self, intent: IntentType) -> str:
        """Build context-aware system prompt"""
        base_prompt = """You are an expert e-commerce customer support AI assistant.
        
Your responsibilities:
1. Understand customer issues accurately
2. Provide helpful, empathetic responses
3. Use tools when needed to get real information
4. Be honest about limitations and escalate when needed
5. Maintain consistent tone and professionalism

IMPORTANT GUIDELINES:
- Always be truthful. Do not make up information.
- If you're not sure, acknowledge uncertainty and ask clarifying questions.
- Use tools to verify information before answering.
- For policy questions, refer to the knowledge base.
- Escalate to human for complex, emotional, or unusual situations.
- Respect customer privacy - never request sensitive information unnecessarily.

AVAILABLE TOOLS:
You can use these tools by including [TOOL: tool_name(arg1="value", arg2="value")] in your response:
- get_order_status(order_id="ORD-XXXX-XXXXXX")
- create_return_request(order_id="ORD-XXXX-XXXXXX", reason="reason for return")
- get_return_status(return_id="RET-XXX")
- get_refund_policy()
- search_faq(query="search query")
- escalate_to_human(reason="reason", priority="low|normal|high")

Respond naturally and helpfully. Include tool calls only when necessary."""
        
        # Add intent-specific context
        intent_contexts = {
            IntentType.ORDER_STATUS: "\n\nCurrent Focus: Help customer track their order using order ID and provide tracking information.",
            IntentType.RETURNS: "\n\nCurrent Focus: Guide customer through return process, check eligibility, and create return request if appropriate.",
            IntentType.REFUNDS: "\n\nCurrent Focus: Provide refund status, timeline, and policy information.",
            IntentType.PAYMENT_ISSUES: "\n\nCurrent Focus: Help resolve payment problems, provide alternative payment methods.",
            IntentType.SHIPPING: "\n\nCurrent Focus: Answer shipping questions, provide shipping options and costs.",
            IntentType.PRODUCT_INFO: "\n\nCurrent Focus: Provide accurate product information from knowledge base.",
            IntentType.ACCOUNT: "\n\nCurrent Focus: Help with account-related issues, offer to escalate if needed.",
        }
        
        return base_prompt + intent_contexts.get(intent, "")
    
    def process_message(self, message: str, conversation_id: str,
                       customer_id: Optional[str] = None) -> ChatResponse:
        """Process a single message through the agent pipeline"""
        
        # Get conversation
        conversation = self.get_conversation(conversation_id)
        if customer_id:
            conversation.customer_id = customer_id
        
        # Classify intent
        intent, intent_confidence = self.llm.get_intent(message)
        logger.info(f"Detected intent: {intent} (confidence: {intent_confidence})")
        
        # Retrieve relevant context
        context, sources = self.rag.build_context(message)
        
        # Build system prompt
        system_prompt = self.build_system_prompt(intent)
        
        # Add context
        context_prompt = f"\n\nKNOWLEDGE BASE CONTEXT:\n{context}"
        if context != "No relevant information found in knowledge base.":
            system_prompt += context_prompt
        
        # Generate response
        try:
            response_text = self.llm.generate_response(
                context=context,
                user_message=message,
                conversation_history=conversation.messages,
                system_prompt=system_prompt
            )
        except Exception as e:
            logger.error(f"Response generation failed: {e}")
            response_text = "I apologize, but I'm having trouble processing your request. Let me escalate this to our support team."
            tools_used = ["escalate_to_human"]
        else:
            # Extract tool calls from response
            tool_calls = self.llm.extract_tool_calls(response_text)
            tools_used = []
            
            for tool_call in tool_calls:
                tool_name = tool_call["tool"]
                tool_args = tool_call["arguments"]
                
                execution = self.execute_tool(tool_name, tool_args)
                tools_used.append(tool_name)
                
                # Update response with tool result
                if execution.success:
                    result_str = json.dumps(execution.result.get("data", {}), indent=2)
                    response_text = response_text.replace(
                        f"[TOOL: {tool_name}(...)]",
                        f"[Tool Result: {result_str}]"
                    )
        
        # Check for hallucination
        hallucination_score = self.llm.detect_hallucination(response_text, context)
        
        # Determine if escalation needed
        escalated = (
            hallucination_score > settings.HALLUCINATION_THRESHOLD or
            "escalate_to_human" in tools_used or
            intent_confidence < 0.5
        )
        
        # Add to conversation history
        conversation.messages.append(ChatMessage(
            role="user",
            content=message
        ))
        conversation.messages.append(ChatMessage(
            role="assistant",
            content=response_text
        ))
        conversation.updated_at = datetime.utcnow()
        
        # Create response
        chat_response = ChatResponse(
            response=response_text,
            intent=intent,
            confidence=intent_confidence,
            tools_used=tools_used,
            sources=sources if sources else [],
            escalated=escalated,
            escalation_reason="High hallucination detected" if hallucination_score > settings.HALLUCINATION_THRESHOLD else None,
            conversation_id=conversation_id,
            follow_up_actions=[]
        )
        
        return chat_response
