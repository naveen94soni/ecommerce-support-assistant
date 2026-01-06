from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from enum import Enum
from datetime import datetime


class IntentType(str, Enum):
    ORDER_STATUS = "order_status"
    RETURNS = "returns"
    REFUNDS = "refunds"
    PAYMENT_ISSUES = "payment_issues"
    SHIPPING = "shipping"
    PRODUCT_INFO = "product_info"
    ACCOUNT = "account"
    TECHNICAL = "technical"
    FAQ = "faq"
    ESCALATION = "escalation"


class ChatMessage(BaseModel):
    role: str = Field(..., description="user or assistant")
    content: str = Field(..., description="message content")
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    conversation_id: Optional[str] = None
    customer_id: Optional[str] = None


class ChatResponse(BaseModel):
    response: str
    intent: IntentType
    confidence: float = Field(..., ge=0, le=1)
    tools_used: List[str] = []
    sources: List[str] = []
    escalated: bool = False
    escalation_reason: Optional[str] = None
    conversation_id: str
    follow_up_actions: List[Dict[str, Any]] = []


class Conversation(BaseModel):
    id: str
    customer_id: Optional[str]
    messages: List[ChatMessage] = []
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    status: str = "active"  # active, resolved, escalated
    resolved_at: Optional[datetime] = None


class ToolCall(BaseModel):
    tool_name: str
    arguments: Dict[str, Any]
    result: Dict[str, Any]
    success: bool
    error: Optional[str] = None
    execution_time: float = 0.0


class EvaluationMetrics(BaseModel):
    relevance_score: float = Field(..., ge=0, le=1)
    hallucination_score: float = Field(..., ge=0, le=1)
    tool_accuracy: float = Field(..., ge=0, le=1)
    intent_accuracy: float = Field(..., ge=0, le=1)
    user_satisfaction: Optional[float] = None
    resolution_time: float = 0.0
    escalation_rate: float = 0.0
    timestamp: datetime = Field(default_factory=datetime.utcnow)
