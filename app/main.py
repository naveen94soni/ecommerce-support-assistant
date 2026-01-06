from fastapi import FastAPI, HTTPException, WebSocket, BackgroundTasks, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pathlib import Path
import json
import uuid
from typing import Optional
import asyncio

from app.config import settings
from app.models.schemas import ChatRequest, ChatResponse, Conversation
from app.utils.logger import setup_logger, get_logger
from app.core.llm import LLMOrchestrator
from app.core.rag import RAGSystem
from app.core.agent import AgentOrchestrator
from app.core.evaluator import ResponseEvaluator

# Setup logging
setup_logger(__name__)
logger = get_logger(__name__)

# Initialize FastAPI
app = FastAPI(
    title="E-Commerce Support Assistant",
    description="Production-ready AI customer support chatbot",
    version="1.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize core components
llm_orchestrator = LLMOrchestrator()
rag_system = RAGSystem()
agent = AgentOrchestrator(llm_orchestrator, rag_system)
evaluator = ResponseEvaluator()

# Store for active conversations
active_conversations = {}

@app.on_event("startup")
async def startup_event():
    """Initialize knowledge base on startup"""
    logger.info("Initializing support assistant...")
    
    # Load knowledge base
    kb_path = Path("data/knowledge_base.json")
    if kb_path.exists():
        with open(kb_path, 'r') as f:
            kb_data = json.load(f)
        
        # Convert to documents
        documents = {}
        for category, items in kb_data.items():
            if isinstance(items, dict):
                doc_text = ""
                for item_id, item_data in items.items():
                    if isinstance(item_data, dict):
                        question = item_data.get("question", "")
                        answer = item_data.get("answer", "")
                        doc_text += f"Q: {question}\nA: {answer}\n\n"
                documents[category] = doc_text
        
        # Add to RAG
        if documents:
            rag_system.add_documents(documents)
            logger.info(f"Knowledge base initialized with {len(documents)} categories")
    else:
        logger.warning("Knowledge base file not found")
    
    # Get RAG stats
    stats = rag_system.get_stats()
    logger.info(f"RAG System Stats: {stats}")

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "version": "1.0.0",
        "rag_initialized": rag_system.collection.count() > 0
    }

@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """Process a chat message"""
    try:
        # Validate input
        if not request.message or len(request.message) < 1:
            raise HTTPException(status_code=400, detail="Message cannot be empty")
        
        if len(request.message) > 2000:
            raise HTTPException(status_code=400, detail="Message too long (max 2000 chars)")
        
        # Get or create conversation
        conv_id = request.conversation_id or str(uuid.uuid4())
        
        # Process message through agent
        response = agent.process_message(
            message=request.message,
            conversation_id=conv_id,
            customer_id=request.customer_id
        )
        
        # Evaluate response if enabled
        if settings.ENABLE_EVALUATION:
            context, _ = rag_system.build_context(request.message)
            evaluator.generate_full_evaluation(
                response=response,
                user_query=request.message,
                context=context
            )
        
        return response
        
    except Exception as e:
        logger.error(f"Chat processing error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error")

@app.get("/api/conversations/{conversation_id}")
async def get_conversation(conversation_id: str):
    """Get conversation history"""
    try:
        conversation = agent.get_conversation(conversation_id)
        
        messages = [
            {
                "role": msg.role,
                "content": msg.content,
                "timestamp": msg.timestamp.isoformat()
            }
            for msg in conversation.messages
        ]
        
        return {
            "id": conversation.id,
            "customer_id": conversation.customer_id,
            "messages": messages,
            "created_at": conversation.created_at.isoformat(),
            "updated_at": conversation.updated_at.isoformat(),
            "status": conversation.status
        }
    except Exception as e:
        logger.error(f"Conversation retrieval error: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

@app.get("/api/metrics")
async def get_metrics():
    """Get evaluation metrics"""
    try:
        aggregate = evaluator.get_aggregate_metrics()
        return {
            "metrics": aggregate,
            "report": evaluator.generate_report()
        }
    except Exception as e:
        logger.error(f"Metrics retrieval error: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

@app.get("/api/metrics/{intent_type}")
async def get_metrics_by_intent(intent_type: str):
    """Get metrics for specific intent"""
    try:
        metrics = evaluator.get_metrics_by_intent(intent_type)
        if not metrics:
            raise HTTPException(status_code=404, detail="No metrics found for this intent")
        return metrics
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Intent metrics retrieval error: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

@app.get("/api/rag/stats")
async def get_rag_stats():
    """Get RAG system statistics"""
    try:
        stats = rag_system.get_stats()
        return stats
    except Exception as e:
        logger.error(f"RAG stats retrieval error: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

@app.post("/api/rag/reload")
async def reload_knowledge_base():
    """Reload knowledge base (admin only)"""
    try:
        # Clear existing
        rag_system.clear()
        
        # Reload
        kb_path = Path("data/knowledge_base.json")
        if kb_path.exists():
            with open(kb_path, 'r') as f:
                kb_data = json.load(f)
            
            documents = {}
            for category, items in kb_data.items():
                if isinstance(items, dict):
                    doc_text = ""
                    for item_id, item_data in items.items():
                        if isinstance(item_data, dict):
                            question = item_data.get("question", "")
                            answer = item_data.get("answer", "")
                            doc_text += f"Q: {question}\nA: {answer}\n\n"
                    documents[category] = doc_text
            
            rag_system.add_documents(documents)
            return {"status": "success", "message": "Knowledge base reloaded"}
        else:
            raise HTTPException(status_code=404, detail="Knowledge base file not found")
            
    except Exception as e:
        logger.error(f"Knowledge base reload error: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")

@app.get("/api/intents")
async def list_intents():
    """List supported intents"""
    from app.models.schemas import IntentType
    return {
        "intents": [intent.value for intent in IntentType],
        "count": len(IntentType)
    }

@app.get("/api/tools")
async def list_tools():
    """List available tools"""
    return {
        "tools": list(agent.tool_registry.keys()),
        "count": len(agent.tool_registry)
    }

@app.websocket("/ws/chat/{conversation_id}")
async def websocket_chat(websocket: WebSocket, conversation_id: str):
    """WebSocket endpoint for real-time chat"""
    await websocket.accept()
    try:
        while True:
            data = await websocket.receive_json()
            message = data.get("message")
            customer_id = data.get("customer_id")
            
            if not message:
                await websocket.send_json({"error": "No message provided"})
                continue
            
            # Process message
            response = agent.process_message(
                message=message,
                conversation_id=conversation_id,
                customer_id=customer_id
            )
            
            # Send response
            await websocket.send_json({
                "response": response.response,
                "intent": response.intent.value,
                "confidence": response.confidence,
                "tools_used": response.tools_used,
                "sources": response.sources,
                "escalated": response.escalated
            })
            
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        await websocket.close(code=1000)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
