#!/usr/bin/env python3
"""CLI interface for E-Commerce Support Assistant"""

import sys
import json
from pathlib import Path
from typing import Optional
import uuid

# Add app to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.config import settings
from app.utils.logger import setup_logger, get_logger
from app.core.llm import LLMOrchestrator
from app.core.rag import RAGSystem
from app.core.agent import AgentOrchestrator
from app.core.evaluator import ResponseEvaluator

# Setup
setup_logger(__name__)
logger = get_logger(__name__)

class CLIInterface:
    """Command-line interface for the support assistant"""
    
    def __init__(self):
        logger.info("Initializing E-Commerce Support Assistant...")
        
        self.llm = LLMOrchestrator()
        self.rag = RAGSystem()
        self.agent = AgentOrchestrator(self.llm, self.rag)
        self.evaluator = ResponseEvaluator()
        self.conversation_id = str(uuid.uuid4())
        self.customer_id = None
        
        # Load knowledge base
        self._load_knowledge_base()
        
    def _load_knowledge_base(self):
        """Load FAQ knowledge base"""
        kb_path = Path("data/knowledge_base.json")
        if not kb_path.exists():
            logger.warning("Knowledge base not found")
            return
        
        try:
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
            
            if documents:
                self.rag.add_documents(documents)
                logger.info(f"Loaded {len(documents)} FAQ categories")
        except Exception as e:
            logger.error(f"Failed to load knowledge base: {e}")
    
    def print_welcome(self):
        """Print welcome message"""
        print("\n" + "="*60)
        print("  E-COMMERCE CUSTOMER SUPPORT ASSISTANT")
        print("  Production-Ready AI Support Chatbot")
        print("="*60)
        print("\nCapabilities:")
        print("  • Order tracking and status")
        print("  • Return processing")
        print("  • Refund information")
        print("  • Product information")
        print("  • Payment assistance")
        print("  • Account support")
        print("\nCommands:")
        print("  help       - Show this help message")
        print("  metrics    - View evaluation metrics")
        print("  new        - Start new conversation")
        print("  quit/exit  - Exit the application")
        print("\nTip: Try asking about order status, returns, or policies!")
        print("="*60 + "\n")
    
    def process_message(self, message: str) -> None:
        """Process a user message"""
        if not message.strip():
            return
        
        try:
            print("\n🤖 Assistant: Processing...", end="\r", flush=True)
            
            response = self.agent.process_message(
                message=message,
                conversation_id=self.conversation_id,
                customer_id=self.customer_id
            )
            
            # Clear the "Processing..." message
            print("\n" + " " * 40 + "\r", end="")
            
            # Display response
            print(f"\n🤖 Assistant: {response.response}\n")
            
            # Display metadata
            self._print_metadata(response)
            
            # Evaluate response
            if settings.ENABLE_EVALUATION:
                context, _ = self.rag.build_context(message)
                self.evaluator.generate_full_evaluation(
                    response=response,
                    user_query=message,
                    context=context
                )
        
        except Exception as e:
            logger.error(f"Error processing message: {e}")
            print(f"\n❌ Error: {str(e)}\n")
    
    def _print_metadata(self, response) -> None:
        """Print response metadata"""
        print("─" * 50)
        print(f"Intent: {response.intent.value} ({response.confidence:.0%} confidence)")
        
        if response.tools_used:
            print(f"Tools Used: {', '.join(response.tools_used)}")
        
        if response.sources:
            print(f"Sources: {', '.join(response.sources)}")
        
        if response.escalated:
            print(f"⚠️  ESCALATED TO HUMAN AGENT")
            if response.escalation_reason:
                print(f"Reason: {response.escalation_reason}")
        
        print("─" * 50)
    
    def show_metrics(self) -> None:
        """Display evaluation metrics"""
        print("\n" + "="*50)
        print("EVALUATION METRICS")
        print("="*50)
        
        aggregate = self.evaluator.get_aggregate_metrics()
        
        if not aggregate:
            print("No evaluation data available yet.")
            print("="*50 + "\n")
            return
        
        print(f"Total Evaluations: {aggregate.get('total_evaluations', 0)}")
        print(f"Avg Relevance Score: {aggregate.get('avg_relevance', 0):.1%}")
        print(f"Avg Hallucination Risk: {aggregate.get('avg_hallucination_risk', 0):.1%}")
        print(f"Avg Tool Accuracy: {aggregate.get('avg_tool_accuracy', 0):.1%}")
        print(f"Avg Intent Accuracy: {aggregate.get('avg_intent_accuracy', 0):.1%}")
        print("\n" + aggregate.get("report", ""))
        print("="*50 + "\n")
    
    def handle_command(self, command: str) -> bool:
        """Handle CLI commands. Returns False if should quit"""
        command = command.strip().lower()
        
        if command in ['quit', 'exit']:
            print("\nThank you for using E-Commerce Support Assistant!")
            return False
        elif command == 'help':
            self.print_welcome()
            return True
        elif command == 'metrics':
            self.show_metrics()
            return True
        elif command == 'new':
            self.conversation_id = str(uuid.uuid4())
            print("\n✅ New conversation started\n")
            return True
        else:
            print("Unknown command. Type 'help' for available commands.")
            return True
    
    def run(self) -> None:
        """Main CLI loop"""
        self.print_welcome()
        
        while True:
            try:
                user_input = input("You: ").strip()
                
                if not user_input:
                    continue
                
                # Check for commands
                if user_input.startswith('/'):
                    if not self.handle_command(user_input[1:]):
                        break
                    continue
                
                # Process message
                self.process_message(user_input)
            
            except KeyboardInterrupt:
                print("\n\nGoodbye!")
                break
            except Exception as e:
                logger.error(f"CLI error: {e}")
                print(f"Error: {e}\n")

def main():
    """Entry point"""
    try:
        cli = CLIInterface()
        cli.run()
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        print(f"Fatal error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
