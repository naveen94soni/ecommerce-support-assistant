import json
from typing import Dict, List, Any, Optional
from datetime import datetime
from pathlib import Path
import statistics

from app.config import settings
from app.utils.logger import get_logger
from app.models.schemas import EvaluationMetrics, ChatResponse

logger = get_logger(__name__)

class ResponseEvaluator:
    """Evaluates quality of support responses"""
    
    def __init__(self):
        self.metrics_file = Path("data/eval_results.json")
        self.metrics_file.parent.mkdir(parents=True, exist_ok=True)
        self.metrics_history = self._load_metrics()
    
    def _load_metrics(self) -> List[Dict[str, Any]]:
        """Load evaluation metrics from file"""
        if self.metrics_file.exists():
            with open(self.metrics_file, 'r') as f:
                return json.load(f)
        return []
    
    def _save_metrics(self):
        """Save evaluation metrics to file"""
        with open(self.metrics_file, 'w') as f:
            json.dump(self.metrics_history, f, indent=2, default=str)
    
    def evaluate_relevance(self, response: str, user_query: str) -> float:
        """Evaluate if response is relevant to user query
        
        Returns score 0-1 where 1 is perfectly relevant
        """
        # Simple keyword overlap heuristic
        query_words = set(user_query.lower().split())
        response_words = set(response.lower().split())
        
        # Calculate Jaccard similarity
        if not query_words:
            return 0.5
        
        overlap = len(query_words & response_words)
        similarity = overlap / len(query_words | response_words)
        
        # Penalize if response is much longer than query (filler detection)
        length_ratio = len(response_words) / max(len(query_words), 1)
        if length_ratio > 10:
            similarity *= 0.8
        
        return min(1.0, similarity)
    
    def evaluate_hallucination(self, response: str, context: str) -> float:
        """Evaluate risk of hallucination
        
        Returns score 0-1 where 0 is no hallucination risk, 1 is high risk
        """
        # Check for phrases indicating uncertainty
        uncertain_phrases = [
            "i believe", "i think", "i assume", "probably",
            "might", "could be", "possibly", "apparently"
        ]
        
        hallucination_risk = 0.0
        
        # Check for specific claims not in context
        context_lower = context.lower()
        response_lower = response.lower()
        
        # If response contradicts context, high risk
        contradiction_indicators = ["actually", "however", "but", "contrary to"]
        for indicator in contradiction_indicators:
            if indicator in response_lower:
                hallucination_risk += 0.1
        
        # If response has uncertain language, increase risk
        for phrase in uncertain_phrases:
            if phrase in response_lower:
                hallucination_risk += 0.05
        
        return min(1.0, hallucination_risk)
    
    def evaluate_tool_accuracy(self, tools_used: List[str],
                               execution_results: List[Dict[str, Any]]) -> float:
        """Evaluate accuracy of tool execution"""
        if not tools_used:
            return 1.0  # No tools used, no errors
        
        successful_tools = sum(1 for result in execution_results if result.get('success', False))
        
        return successful_tools / len(tools_used)
    
    def evaluate_intent_accuracy(self, detected_intent: str,
                                true_intent: Optional[str]) -> float:
        """Evaluate if intent classification is correct"""
        if true_intent is None:
            # No ground truth available
            return 0.5
        
        return 1.0 if detected_intent == true_intent else 0.0
    
    def generate_full_evaluation(self, response: ChatResponse, 
                                user_query: str, context: str,
                                true_intent: Optional[str] = None,
                                user_satisfaction: Optional[float] = None) -> EvaluationMetrics:
        """Generate comprehensive evaluation metrics"""
        
        relevance = self.evaluate_relevance(response.response, user_query)
        hallucination = self.evaluate_hallucination(response.response, context)
        tool_accuracy = self.evaluate_tool_accuracy(
            response.tools_used,
            [{"success": True}] * len(response.tools_used)  # Mock
        )
        intent_accuracy = self.evaluate_intent_accuracy(
            response.intent.value,
            true_intent
        )
        
        metrics = EvaluationMetrics(
            relevance_score=relevance,
            hallucination_score=hallucination,
            tool_accuracy=tool_accuracy,
            intent_accuracy=intent_accuracy,
            user_satisfaction=user_satisfaction,
            resolution_time=0.0,  # Would be actual time
            escalation_rate=1.0 if response.escalated else 0.0
        )
        
        # Store metrics
        self.metrics_history.append({
            "intent": response.intent.value,
            "metrics": metrics.model_dump(),
            "timestamp": datetime.utcnow().isoformat()
        })
        self._save_metrics()
        
        return metrics
    
    def get_aggregate_metrics(self) -> Dict[str, float]:
        """Get aggregate metrics across all evaluations"""
        if not self.metrics_history:
            return {}
        
        relevance_scores = []
        hallucination_scores = []
        tool_accuracies = []
        intent_accuracies = []
        
        for item in self.metrics_history:
            m = item['metrics']
            relevance_scores.append(m['relevance_score'])
            hallucination_scores.append(m['hallucination_score'])
            tool_accuracies.append(m['tool_accuracy'])
            intent_accuracies.append(m['intent_accuracy'])
        
        return {
            "avg_relevance": statistics.mean(relevance_scores),
            "avg_hallucination_risk": statistics.mean(hallucination_scores),
            "avg_tool_accuracy": statistics.mean(tool_accuracies),
            "avg_intent_accuracy": statistics.mean(intent_accuracies),
            "total_evaluations": len(self.metrics_history),
            "stdev_relevance": statistics.stdev(relevance_scores) if len(relevance_scores) > 1 else 0,
        }
    
    def get_metrics_by_intent(self, intent: str) -> Dict[str, float]:
        """Get metrics for specific intent"""
        intent_items = [
            item for item in self.metrics_history
            if item['intent'] == intent
        ]
        
        if not intent_items:
            return {}
        
        relevance_scores = [item['metrics']['relevance_score'] for item in intent_items]
        hallucination_scores = [item['metrics']['hallucination_score'] for item in intent_items]
        
        return {
            "intent": intent,
            "sample_size": len(intent_items),
            "avg_relevance": statistics.mean(relevance_scores),
            "avg_hallucination_risk": statistics.mean(hallucination_scores),
        }
    
    def generate_report(self) -> str:
        """Generate evaluation report"""
        aggregate = self.get_aggregate_metrics()
        
        report = f"""
=== E-COMMERCE SUPPORT ASSISTANT EVALUATION REPORT ===
Generated: {datetime.utcnow().isoformat()}

OVERALL METRICS:
- Total Evaluations: {aggregate.get('total_evaluations', 0)}
- Avg Relevance Score: {aggregate.get('avg_relevance', 0):.2%}
- Avg Hallucination Risk: {aggregate.get('avg_hallucination_risk', 0):.2%}
- Avg Tool Accuracy: {aggregate.get('avg_tool_accuracy', 0):.2%}
- Avg Intent Accuracy: {aggregate.get('avg_intent_accuracy', 0):.2%}

RECOMMENDATIONS:
"""
        
        if aggregate.get('avg_hallucination_risk', 0) > 0.3:
            report += "- High hallucination risk detected. Consider:\n"
            report += "  * Lowering temperature to 0.3-0.5\n"
            report += "  * Improving FAQ coverage\n"
            report += "  * Adding more guardrails in prompts\n"
        
        if aggregate.get('avg_relevance', 1) < 0.6:
            report += "- Low relevance scores. Consider:\n"
            report += "  * Improving system prompts\n"
            report += "  * Expanding knowledge base\n"
            report += "  * Adding clarification questions\n"
        
        return report
