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
    """Evaluates quality of support responses."""

    def __init__(self) -> None:
        self.metrics_file = Path("data/eval_results.json")
        self.metrics_file.parent.mkdir(parents=True, exist_ok=True)
        self.metrics_history: List[Dict[str, Any]] = self._load_metrics()

    def _load_metrics(self) -> List[Dict[str, Any]]:
        if self.metrics_file.exists():
            try:
                return json.load(self.metrics_file.open("r", encoding="utf-8"))
            except Exception:
                return []
        return []

    def _save_metrics(self) -> None:
        try:
            json.dump(
                self.metrics_history,
                self.metrics_file.open("w", encoding="utf-8"),
                indent=2,
                default=str,
            )
        except Exception as e:
            logger.error(f"Failed to save evaluation metrics: {e}")

    def evaluate_relevance(self, response: str, user_query: str) -> float:
        """Simple keyword-based relevance score (0–1)."""
        q_words = set(user_query.lower().split())
        r_words = set(response.lower().split())
        if not q_words:
            return 0.5
        overlap = len(q_words & r_words)
        union = len(q_words | r_words)
        score = overlap / union if union else 0.0

        # penalize very long responses
        if len(r_words) > 10 * max(len(q_words), 1):
            score *= 0.8
        return max(0.0, min(1.0, score))

    def evaluate_hallucination(self, response: str, context: str) -> float:
        """Heuristic hallucination risk (0=safe, 1=high)."""
        resp = response.lower()
        risk = 0.0
        for phrase in ["i think", "i believe", "probably", "might", "could be"]:
            if phrase in resp:
                risk += 0.05
        for ind in ["however", "but actually", "contrary to"]:
            if ind in resp and ind not in context.lower():
                risk += 0.1
        return max(0.0, min(1.0, risk))

    def evaluate_tool_accuracy(
        self, tools_used: List[str], execution_results: List[Dict[str, Any]]
    ) -> float:
        if not tools_used:
            return 1.0
        successes = sum(1 for r in execution_results if r.get("success", False))
        return successes / max(len(tools_used), 1)

    def evaluate_intent_accuracy(
        self, detected_intent: str, true_intent: Optional[str]
    ) -> float:
        if true_intent is None:
            return 0.5
        return 1.0 if detected_intent == true_intent else 0.0

    def generate_full_evaluation(
        self,
        response: ChatResponse,
        user_query: str,
        context: str,
        true_intent: Optional[str] = None,
        user_satisfaction: Optional[float] = None,
    ) -> EvaluationMetrics:
        relevance = self.evaluate_relevance(response.response, user_query)
        hallucination = self.evaluate_hallucination(response.response, context)
        tool_accuracy = self.evaluate_tool_accuracy(
            response.tools_used,
            [{"success": True}] * len(response.tools_used),
        )
        intent_accuracy = self.evaluate_intent_accuracy(
            response.intent.value, true_intent
        )

        metrics = EvaluationMetrics(
            relevance_score=relevance,
            hallucination_score=hallucination,
            tool_accuracy=tool_accuracy,
            intent_accuracy=intent_accuracy,
            user_satisfaction=user_satisfaction,
            resolution_time=0.0,
            escalation_rate=1.0 if response.escalated else 0.0,
        )

        self.metrics_history.append(
            {
                "intent": response.intent.value,
                "metrics": metrics.model_dump(),
                "timestamp": datetime.utcnow().isoformat(),
            }
        )
        self._save_metrics()
        return metrics

    def get_aggregate_metrics(self) -> Dict[str, float]:
        if not self.metrics_history:
            return {}
        rel = [m["metrics"]["relevance_score"] for m in self.metrics_history]
        hal = [m["metrics"]["hallucination_score"] for m in self.metrics_history]
        tool = [m["metrics"]["tool_accuracy"] for m in self.metrics_history]
        intent = [m["metrics"]["intent_accuracy"] for m in self.metrics_history]

        return {
            "avg_relevance": statistics.mean(rel),
            "avg_hallucination_risk": statistics.mean(hal),
            "avg_tool_accuracy": statistics.mean(tool),
            "avg_intent_accuracy": statistics.mean(intent),
            "total_evaluations": len(self.metrics_history),
            "stdev_relevance": statistics.stdev(rel) if len(rel) > 1 else 0.0,
        }

    def get_metrics_by_intent(self, intent: str) -> Dict[str, float]:
        items = [m for m in self.metrics_history if m["intent"] == intent]
        if not items:
            return {}
        rel = [m["metrics"]["relevance_score"] for m in items]
        hal = [m["metrics"]["hallucination_score"] for m in items]
        return {
            "intent": intent,
            "sample_size": len(items),
            "avg_relevance": statistics.mean(rel),
            "avg_hallucination_risk": statistics.mean(hal),
        }

    def generate_report(self) -> str:
        agg = self.get_aggregate_metrics()
        if not agg:
            return "No evaluation data available yet."
        return (
            f"Total evaluations: {agg['total_evaluations']}\n"
            f"Avg relevance: {agg['avg_relevance']:.2f}\n"
            f"Avg hallucination risk: {agg['avg_hallucination_risk']:.2f}\n"
            f"Avg tool accuracy: {agg['avg_tool_accuracy']:.2f}\n"
            f"Avg intent accuracy: {agg['avg_intent_accuracy']:.2f}\n"
        )
