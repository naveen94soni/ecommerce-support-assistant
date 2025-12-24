# E-Commerce Customer Support Assistant

A production-ready AI-powered customer support chatbot that intelligently resolves common e-commerce issues using LLM, RAG, and agentic tool calling.

## Quick Start

### Prerequisites
- Python 3.9+
- OpenAI API key (or compatible LLM provider)
- ~2GB free disk space for vector database

### Installation

```bash
# Clone repository
git clone <repo-url>
cd ecommerce-support-assistant

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Setup environment
cp .env.example .env
# Edit .env with your OpenAI API key and configuration
```

### Running the Application

#### Backend Server
```bash
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

#### Frontend (separate terminal)
```bash
# Navigate to frontend directory and serve
cd frontend
python -m http.server 3000
# Visit http://localhost:3000
```

#### CLI Mode (for testing)
```bash
python -m app.cli
```

## Project Structure

```
ecommerce-support-assistant/
├── app/
│   ├── __init__.py
│   ├── main.py                 # FastAPI application
│   ├── cli.py                  # CLI interface
│   ├── config.py               # Configuration management
│   ├── core/
│   │   ├── llm.py             # LLM initialization and calls
│   │   ├── rag.py             # RAG pipeline with embeddings
│   │   ├── agent.py           # Agentic orchestration
│   │   ├── tools.py           # Mock API tools
│   │   └── evaluator.py       # Response evaluation
│   ├── models/
│   │   └── schemas.py         # Pydantic models
│   ├── utils/
│   │   ├── logger.py          # Logging setup
│   │   ├── validators.py      # Input validation
│   │   └── database.py        # Vector DB management
│   └── data/
│       ├── faqs.py            # FAQ knowledge base
│       ├── policies.py        # E-commerce policies
│       └── synthetic_data.py  # Test data generation
├── frontend/
│   ├── index.html             # Web UI
│   ├── style.css              # Styling
│   └── script.js              # Frontend logic
├── tests/
│   ├── test_llm.py
│   ├── test_rag.py
│   ├── test_tools.py
│   ├── test_agent.py
│   └── test_integration.py
├── docs/
│   ├── TECHNICAL_REPORT.md
│   ├── ARCHITECTURE.md
│   ├── PROMPTS.md
│   └── API.md
├── data/
│   ├── faqs.json              # FAQ knowledge base
│   ├── policies.json          # Policies and procedures
│   ├── sample_queries.json    # Test queries with labels
│   └── eval_results.json      # Evaluation metrics
├── .env.example
├── README.md
└── requirements.txt
```

## Core Features

### 1. Intent Recognition
Automatically identifies customer intent:
- Order Status & Tracking
- Returns & Refunds
- Payment Issues
- Product Information
- Shipping & Delivery
- Account & Login

### 2. RAG-Powered Answers
- Semantic search over FAQ and policy database
- Context-aware responses with source attribution
- Automatic fallback to clarification questions

### 3. Agentic Tool Calling
Mock tools for realistic scenarios:
- `get_order_status()` - Retrieve order information
- `create_return_request()` - Initiate return process
- `get_refund_policy()` - Policy retrieval
- `search_faqs()` - FAQ semantic search
- `escalate_to_human()` - Fallback to human agent

### 4. Safety & Guardrails
- Input validation and sanitization
- Hallucination detection
- Sensitive data masking
- Rate limiting and abuse prevention
- Audit logging

### 5. Evaluation & Monitoring
- Response quality metrics (relevance, hallucination rate, tool accuracy)
- Conversation logging
- Performance dashboards
- A/B testing support

## Configuration

Edit `.env` file:

```env
# LLM Configuration
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4
TEMPERATURE=0.7
MAX_TOKENS=2048

# RAG Configuration
VECTOR_DB_PATH=./data/vectorstore
CHUNK_SIZE=512
CHUNK_OVERLAP=128
TOP_K_RETRIEVAL=5
SIMILARITY_THRESHOLD=0.7

# Application Configuration
LOG_LEVEL=INFO
ENABLE_EVALUATION=true
MAX_CONVERSATION_TURNS=10
ESCALATION_THRESHOLD=0.6

# Frontend
FRONTEND_URL=http://localhost:3000
```

## API Endpoints

### Chat Endpoint
```bash
POST /api/chat
Content-Type: application/json

{
  "message": "Where is my order?",
  "conversation_id": "conv_123",
  "customer_id": "cust_456"
}

Response:
{
  "response": "I found your order #ORD-2024-001...",
  "intent": "order_status",
  "confidence": 0.95,
  "tools_used": ["get_order_status"],
  "sources": ["FAQ: Order Tracking", "Policy: Shipping"],
  "escalated": false
}
```

### Conversation History
```bash
GET /api/conversations/{conversation_id}
```

### Evaluation Metrics
```bash
GET /api/metrics
GET /api/metrics/{metric_type}
```

## Usage Examples

### Python SDK
```python
from app.core.agent import CustomerSupportAgent

agent = CustomerSupportAgent()

# Single message
response = agent.process_message(
    message="Can I return my order?",
    customer_id="cust_123"
)
print(response.response)

# Multi-turn conversation
conversation_id = agent.start_conversation(customer_id="cust_123")
response1 = agent.process_message(
    message="I received a damaged item",
    conversation_id=conversation_id
)
response2 = agent.process_message(
    message="It's a laptop",
    conversation_id=conversation_id
)
```

### Web UI
Visit `http://localhost:3000` and start chatting. Features include:
- Real-time message streaming
- Conversation history sidebar
- Intent and confidence display
- Source attribution
- Escalation option

### CLI Mode
```bash
$ python -m app.cli
> Where can I check my refund status?
Assistant: I'll help you check your refund status...
```

## Testing

```bash
# Run all tests
pytest tests/ -v

# Run specific test module
pytest tests/test_agent.py -v

# Run with coverage
pytest tests/ --cov=app --cov-report=html

# Run integration tests
pytest tests/test_integration.py -v -s
```

## Evaluation & Metrics

The system provides comprehensive evaluation:

```bash
# Generate evaluation report
python -c "from app.core.evaluator import Evaluator; Evaluator().generate_report()"

# Key metrics tracked:
# - Response relevance (0-1 scale)
# - Hallucination rate (%)
# - Tool accuracy (%)
# - Intent recognition accuracy (%)
# - User satisfaction (via feedback)
# - Escalation rate (%)
# - Average resolution time
```

## Deployment

### Docker
```bash
docker build -t ecommerce-support-assistant .
docker run -p 8000:8000 \
  -e OPENAI_API_KEY=$OPENAI_API_KEY \
  ecommerce-support-assistant
```

### Production Checklist
- [ ] Configure logging to persistent storage
- [ ] Enable SSL/HTTPS
- [ ] Set up monitoring and alerts
- [ ] Configure rate limiting
- [ ] Enable conversation encryption
- [ ] Setup automated backups
- [ ] Configure CDN for static assets
- [ ] Enable API authentication
- [ ] Setup error tracking (Sentry)
- [ ] Configure database for multi-region deployment

## Troubleshooting

### High Hallucination Rate
1. Lower `TEMPERATURE` (0.3-0.5)
2. Increase `SIMILARITY_THRESHOLD`
3. Improve FAQ coverage with more documents
4. Add explicit guardrails in system prompt

### Poor Intent Recognition
1. Expand training data in `sample_queries.json`
2. Improve prompt specificity
3. Use few-shot examples in system prompt
4. Validate intent classifier with manual review

### Tool Calling Failures
1. Check tool definitions are complete
2. Validate mock API responses match expected schema
3. Add error handling in tool wrappers
4. Review agent logs for decision points

## Advanced Features

### Custom Intent Types
Extend `IntentType` enum in `models/schemas.py` and add handlers in `agent.py`.

### Multi-language Support
Set `LANGUAGE=es` in `.env`. Requires translated FAQs and policies.

### Sentiment Analysis
Enable in config to flag frustrated customers for escalation.

### Custom Embeddings
Replace default OpenAI embeddings with domain-specific models.

## Contributing

1. Follow PEP 8 style guide
2. Add tests for new features
3. Update documentation
4. Submit PR with description

## License

MIT License - See LICENSE file

## Support

For issues or questions:
- Open GitHub issue
- Check documentation in `docs/`
- Review technical report in `docs/TECHNICAL_REPORT.md`

## Roadmap

- [ ] Multi-language support
- [ ] Voice input/output
- [ ] Sentiment-based escalation
- [ ] Custom KB upload UI
- [ ] Analytics dashboard
- [ ] Integration with CRM systems
- [ ] A/B testing framework
- [ ] Advanced RAG techniques (hybrid search, reranking)
