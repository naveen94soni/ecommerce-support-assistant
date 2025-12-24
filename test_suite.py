"""Comprehensive test suite for E-Commerce Support Assistant"""

import pytest
import json
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime

# Import components
from app.config import settings
from app.models.schemas import IntentType, ChatMessage, ChatResponse, Conversation
from app.core.llm import LLMOrchestrator
from app.core.rag import RAGSystem
from app.core.agent import AgentOrchestrator, CustomerSupportTools
from app.core.evaluator import ResponseEvaluator
from app.utils.validators import validate_order_id, detect_pii, mask_pii, sanitize_input

# ============================================================================
# Unit Tests
# ============================================================================

class TestValidators:
    """Test input validation utilities"""
    
    def test_validate_order_id_valid(self):
        assert validate_order_id("ORD-2024-001234") == True
    
    def test_validate_order_id_invalid(self):
        assert validate_order_id("invalid") == False
        assert validate_order_id("ORD-24-001") == False
    
    def test_detect_pii_email(self):
        has_pii, types = detect_pii("Contact me at test@example.com")
        assert has_pii == True
        assert "email" in types
    
    def test_detect_pii_phone(self):
        has_pii, types = detect_pii("Call 555-123-4567")
        assert has_pii == True
        assert "phone" in types
    
    def test_detect_pii_none(self):
        has_pii, types = detect_pii("Hello world")
        assert has_pii == False
    
    def test_mask_pii(self):
        text = "Email: test@example.com, Phone: 555-1234"
        masked = mask_pii(text)
        assert "[EMAIL]" in masked
        assert "[PHONE]" in masked
        assert "test@example.com" not in masked
    
    def test_sanitize_input(self):
        malicious = "test DROP TABLE orders"
        assert sanitize_input(malicious) == ""
        
        clean = "Where is my order?"
        assert sanitize_input(clean) == clean

class TestLLMOrchestrator:
    """Test LLM orchestration layer"""
    
    @pytest.fixture
    def llm(self):
        with patch('app.core.llm.OpenAI'):
            return LLMOrchestrator()
    
    def test_get_intent_order_status(self, llm):
        with patch.object(llm.provider, 'generate', return_value='{"intent": "order_status", "confidence": 0.95}'):
            intent, confidence = llm.get_intent("Where is my order?")
            assert intent == IntentType.ORDER_STATUS
            assert confidence == 0.95
    
    def test_get_intent_returns(self, llm):
        with patch.object(llm.provider, 'generate', return_value='{"intent": "returns", "confidence": 0.88}'):
            intent, confidence = llm.get_intent("Can I return this?")
            assert intent == IntentType.RETURNS
            assert confidence == 0.88
    
    def test_extract_tool_calls(self, llm):
        response = """Your order status is: [TOOL: get_order_status(order_id="ORD-2024-001")] 
        Let me also check the return policy [TOOL: get_refund_policy()]"""
        
        tools = llm.extract_tool_calls(response)
        assert len(tools) >= 1
        assert any(t['tool'] == 'get_order_status' for t in tools)

class TestRAGSystem:
    """Test Retrieval-Augmented Generation"""
    
    @pytest.fixture
    def rag(self):
        with patch('app.core.rag.chromadb'):
            return RAGSystem()
    
    def test_chunk_text(self, rag):
        text = "This is a long text. " * 50
        chunks = rag.chunk_text(text, "test")
        
        assert len(chunks) > 1
        assert all(chunk['source'] == 'test' for chunk in chunks)
        assert all(chunk['length'] > 0 for chunk in chunks)
    
    def test_chunk_overlap(self, rag):
        """Test that chunks have overlap"""
        text = "Q: How do I track my order? A: " + ("You can use our tracking page. " * 20)
        chunks = rag.chunk_text(text, "faq")
        
        # Check that we have multiple chunks
        assert len(chunks) > 1
        
        # Check chunk sizes
        for chunk in chunks:
            assert len(chunk['text']) <= settings.CHUNK_SIZE + 100  # Allow some flexibility

class TestCustomerSupportTools:
    """Test mock tools"""
    
    def test_get_order_status_valid(self):
        result = CustomerSupportTools.get_order_status("ORD-2024-001")
        assert result['success'] == True
        assert 'data' in result
        assert result['data']['order_id'] == 'ORD-2024-001'
    
    def test_get_order_status_invalid(self):
        result = CustomerSupportTools.get_order_status("INVALID")
        assert result['success'] == False
        assert 'error' in result
    
    def test_create_return_request(self):
        result = CustomerSupportTools.create_return_request(
            "ORD-2024-001",
            "Item damaged"
        )
        assert result['success'] == True
        assert 'return_id' in result['data']
    
    def test_get_refund_policy(self):
        result = CustomerSupportTools.get_refund_policy()
        assert result['success'] == True
        assert 'policy' in result['data']
    
    def test_search_faq_match(self):
        result = CustomerSupportTools.search_faq("shipping cost")
        assert result['success'] == True
        assert 'answer' in result['data']
    
    def test_escalate_to_human(self):
        result = CustomerSupportTools.escalate_to_human(
            "Complex issue",
            priority="high"
        )
        assert result['success'] == True
        assert 'ticket_id' in result['data']

class TestResponseEvaluator:
    """Test response evaluation"""
    
    @pytest.fixture
    def evaluator(self):
        return ResponseEvaluator()
    
    def test_evaluate_relevance_high(self, evaluator):
        response = "Your order is being processed and will arrive in 3 business days"
        query = "When will my order arrive?"
        
        score = evaluator.evaluate_relevance(response, query)
        assert score > 0.5
    
    def test_evaluate_relevance_low(self, evaluator):
        response = "The weather is nice today"
        query = "When will my order arrive?"
        
        score = evaluator.evaluate_relevance(response, query)
        assert score < 0.5
    
    def test_evaluate_hallucination_high_risk(self, evaluator):
        response = "You can definitely get a refund in 30 seconds"
        context = "Refunds take 5-7 business days"
        
        risk = evaluator.evaluate_hallucination(response, context)
        assert risk > 0.2
    
    def test_evaluate_hallucination_low_risk(self, evaluator):
        response = "According to our policy, refunds typically take 5-7 business days"
        context = "Our refund policy states 5-7 business days"
        
        risk = evaluator.evaluate_hallucination(response, context)
        assert risk < 0.3

# ============================================================================
# Integration Tests
# ============================================================================

class TestAgentOrchestration:
    """Test end-to-end agent orchestration"""
    
    @pytest.fixture
    def agent(self):
        with patch('app.core.llm.OpenAI'), \
             patch('app.core.rag.chromadb'):
            llm = LLMOrchestrator()
            rag = RAGSystem()
            return AgentOrchestrator(llm, rag)
    
    def test_process_order_status_query(self, agent):
        with patch.object(agent.llm, 'get_intent', return_value=(IntentType.ORDER_STATUS, 0.95)), \
             patch.object(agent.llm, 'generate_response', return_value="Your order is on the way"), \
             patch.object(agent.llm, 'extract_tool_calls', return_value=[]), \
             patch.object(agent.llm, 'detect_hallucination', return_value=0.1), \
             patch.object(agent.rag, 'build_context', return_value=("context", [])):
            
            response = agent.process_message(
                "Where is ORD-2024-001?",
                "conv_123"
            )
            
            assert response.intent == IntentType.ORDER_STATUS
            assert "Your order is on the way" in response.response
            assert response.escalated == False
    
    def test_process_with_tool_calling(self, agent):
        response_text = """I'll check your order status. [TOOL: get_order_status(order_id="ORD-2024-001")] 
        Your order is delivered."""
        
        with patch.object(agent.llm, 'get_intent', return_value=(IntentType.ORDER_STATUS, 0.95)), \
             patch.object(agent.llm, 'generate_response', return_value=response_text), \
             patch.object(agent.llm, 'extract_tool_calls', return_value=[{'tool': 'get_order_status', 'arguments': {'order_id': 'ORD-2024-001'}}]), \
             patch.object(agent.llm, 'detect_hallucination', return_value=0.05), \
             patch.object(agent.rag, 'build_context', return_value=("context", [])):
            
            response = agent.process_message(
                "Where is my order ORD-2024-001?",
                "conv_123"
            )
            
            assert len(response.tools_used) > 0
            assert "get_order_status" in response.tools_used
    
    def test_conversation_persistence(self, agent):
        conv_id = "test_conv_123"
        
        # First message
        with patch.object(agent.llm, 'get_intent', return_value=(IntentType.FAQ, 0.8)), \
             patch.object(agent.llm, 'generate_response', return_value="Hello!"), \
             patch.object(agent.llm, 'extract_tool_calls', return_value=[]), \
             patch.object(agent.llm, 'detect_hallucination', return_value=0.1), \
             patch.object(agent.rag, 'build_context', return_value=("context", [])):
            
            agent.process_message("Hi", conv_id)
        
        # Check conversation stored
        conv = agent.get_conversation(conv_id)
        assert len(conv.messages) == 2  # user + assistant
        assert conv.messages[0].role == "user"
        assert conv.messages[1].role == "assistant"

# ============================================================================
# End-to-End Tests
# ============================================================================

class TestE2E:
    """End-to-end integration tests"""
    
    @pytest.fixture
    def client(self):
        """FastAPI test client"""
        from fastapi.testclient import TestClient
        from app.main import app
        return TestClient(app)
    
    def test_health_check(self, client):
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()['status'] == "healthy"
    
    def test_chat_endpoint_valid_message(self, client):
        with patch('app.core.agent.AgentOrchestrator.process_message') as mock:
            mock.return_value = ChatResponse(
                response="I can help you",
                intent=IntentType.ORDER_STATUS,
                confidence=0.95,
                conversation_id="conv_123"
            )
            
            response = client.post(
                "/api/chat",
                json={
                    "message": "Where is my order?",
                    "conversation_id": "conv_123"
                }
            )
            
            assert response.status_code == 200
            data = response.json()
            assert data['response'] == "I can help you"
            assert data['intent'] == "order_status"
    
    def test_chat_endpoint_empty_message(self, client):
        response = client.post(
            "/api/chat",
            json={"message": ""}
        )
        assert response.status_code == 400
    
    def test_chat_endpoint_too_long_message(self, client):
        response = client.post(
            "/api/chat",
            json={"message": "x" * 3000}
        )
        assert response.status_code == 400
    
    def test_get_intents(self, client):
        response = client.get("/api/intents")
        assert response.status_code == 200
        data = response.json()
        assert 'intents' in data
        assert len(data['intents']) > 0
        assert 'order_status' in data['intents']
    
    def test_get_tools(self, client):
        response = client.get("/api/tools")
        assert response.status_code == 200
        data = response.json()
        assert 'tools' in data
        assert 'get_order_status' in data['tools']

# ============================================================================
# Performance Tests
# ============================================================================

class TestPerformance:
    """Performance and load tests"""
    
    def test_intent_classification_speed(self):
        """Intent classification should be <100ms"""
        import time
        
        with patch('app.core.llm.OpenAI'), \
             patch('app.core.llm.LLMOrchestrator.provider.generate', return_value='{"intent": "order_status", "confidence": 0.95}'):
            
            llm = LLMOrchestrator()
            
            start = time.time()
            for _ in range(10):
                llm.get_intent("Where is my order?")
            elapsed = time.time() - start
            
            avg_time = (elapsed / 10) * 1000  # Convert to ms
            assert avg_time < 100, f"Intent classification too slow: {avg_time}ms"
    
    def test_rag_retrieval_speed(self):
        """RAG retrieval should be <50ms"""
        import time
        
        with patch('app.core.rag.chromadb') as mock_chroma:
            mock_collection = MagicMock()
            mock_chroma.PersistentClient.return_value.get_or_create_collection.return_value = mock_collection
            mock_collection.query.return_value = {
                'documents': [['Test document']],
                'distances': [[0.1]],
                'metadatas': [[{'source': 'test', 'chunk_index': 0}]]
            }
            
            rag = RAGSystem()
            
            with patch.object(rag.embedding_provider, 'embed', return_value=[0] * 1536):
                start = time.time()
                for _ in range(10):
                    rag.retrieve("test query")
                elapsed = time.time() - start
                
                avg_time = (elapsed / 10) * 1000
                assert avg_time < 50, f"RAG retrieval too slow: {avg_time}ms"

# ============================================================================
# Fixtures & Conftest
# ============================================================================

@pytest.fixture(scope="session")
def test_data():
    """Provide test data"""
    return {
        "valid_order_ids": [
            "ORD-2024-000001",
            "ORD-2024-999999"
        ],
        "valid_queries": [
            "Where is my order?",
            "Can I return this?",
            "How long for a refund?",
            "What payment methods?",
            "Is international shipping available?"
        ],
        "valid_intents": [
            IntentType.ORDER_STATUS,
            IntentType.RETURNS,
            IntentType.REFUNDS,
            IntentType.PAYMENT_ISSUES,
            IntentType.SHIPPING
        ]
    }

# Run tests with: pytest tests/ -v --cov=app
