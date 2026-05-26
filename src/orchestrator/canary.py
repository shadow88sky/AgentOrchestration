"""Canary rollout analysis for worker deployments."""

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class CanaryThresholds:
    max_error_rate: float
    max_queue_depth: int
    max_processing_latency_ms: int
    max_lease_renewal_failures: int


@dataclass(frozen=True)
class CanaryMetrics:
    http_healthy: bool
    error_rate: float
    queue_depth: int
    processing_latency_ms: int
    lease_renewal_failures: int


@dataclass(frozen=True)
class CanaryDecision:
    promote: bool
    rollback: bool
    reasons: List[str]


class CanaryAnalyzer:
    def __init__(self, thresholds: CanaryThresholds):
        self.thresholds = thresholds

    def evaluate(self, metrics: CanaryMetrics) -> CanaryDecision:
        reasons = []
        if not metrics.http_healthy:
            reasons.append("http_unhealthy")
        if metrics.error_rate > self.thresholds.max_error_rate:
            reasons.append("error_rate_exceeded")
        if metrics.queue_depth > self.thresholds.max_queue_depth:
            reasons.append("queue_backlog_exceeded")
        if metrics.processing_latency_ms > self.thresholds.max_processing_latency_ms:
            reasons.append("processing_latency_exceeded")
        if metrics.lease_renewal_failures > self.thresholds.max_lease_renewal_failures:
            reasons.append("lease_renewal_failures")

        rollback = bool(reasons)
        return CanaryDecision(promote=not rollback, rollback=rollback, reasons=reasons)

    def dashboard(self, metrics: CanaryMetrics, decision: CanaryDecision) -> Dict:
        return {
            "http": {
                "healthy": metrics.http_healthy,
                "error_rate": metrics.error_rate,
            },
            "scheduler": {
                "queue_depth": metrics.queue_depth,
                "processing_latency_ms": metrics.processing_latency_ms,
            },
            "worker": {
                "lease_renewal_failures": metrics.lease_renewal_failures,
            },
            "decision": {
                "promote": decision.promote,
                "rollback": decision.rollback,
                "reasons": list(decision.reasons),
            },
        }
