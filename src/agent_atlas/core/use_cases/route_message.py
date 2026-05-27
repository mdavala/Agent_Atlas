from dataclasses import dataclass
from enum import Enum
from typing import List
from ..entities.query_result import QueryResult


class RoutingDecision(Enum):
    ANSWER = "answer"
    ESCALATE = "escalate"


@dataclass
class RouteResult:
    decision: RoutingDecision
    answer: str
    confidence: float
    retrieved_chunks: List[QueryResult]
    question: str


class RouteMessageUseCase:
    """
    Pure business logic: given a confidence score, decide answer vs escalate.
    No Slack knowledge. No HTTP calls. Fully testable.
    """

    def __init__(self, confidence_threshold: float = 0.72):
        self.confidence_threshold = confidence_threshold

    def execute(
        self,
        question: str,
        answer: str,
        confidence: float,
        retrieved_chunks: List[QueryResult],
    ) -> RouteResult:
        if confidence >= self.confidence_threshold and answer != "INSUFFICIENT_CONTEXT":
            decision = RoutingDecision.ANSWER
        else:
            decision = RoutingDecision.ESCALATE

        return RouteResult(
            decision=decision,
            answer=answer,
            confidence=confidence,
            retrieved_chunks=retrieved_chunks,
            question=question,
        )
