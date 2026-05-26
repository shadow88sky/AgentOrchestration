from src.orchestrator.canary import CanaryAnalyzer, CanaryMetrics, CanaryThresholds


def make_analyzer():
    return CanaryAnalyzer(
        CanaryThresholds(
            max_error_rate=0.02,
            max_queue_depth=100,
            max_processing_latency_ms=750,
            max_lease_renewal_failures=0,
        )
    )


def test_canary_promotion_fails_when_queue_backlog_exceeds_threshold():
    decision = make_analyzer().evaluate(
        CanaryMetrics(
            http_healthy=True,
            error_rate=0.0,
            queue_depth=125,
            processing_latency_ms=300,
            lease_renewal_failures=0,
        )
    )

    assert decision.promote is False
    assert decision.rollback is True
    assert decision.reasons == ["queue_backlog_exceeded"]


def test_canary_promotion_fails_when_processing_latency_exceeds_threshold():
    decision = make_analyzer().evaluate(
        CanaryMetrics(
            http_healthy=True,
            error_rate=0.0,
            queue_depth=10,
            processing_latency_ms=900,
            lease_renewal_failures=0,
        )
    )

    assert decision.promote is False
    assert decision.rollback is True
    assert decision.reasons == ["processing_latency_exceeded"]


def test_worker_lease_renewal_failures_trigger_rollback():
    decision = make_analyzer().evaluate(
        CanaryMetrics(
            http_healthy=True,
            error_rate=0.0,
            queue_depth=10,
            processing_latency_ms=200,
            lease_renewal_failures=1,
        )
    )

    assert decision.promote is False
    assert decision.rollback is True
    assert decision.reasons == ["lease_renewal_failures"]


def test_canary_dashboard_combines_http_scheduler_and_worker_metrics():
    analyzer = make_analyzer()
    metrics = CanaryMetrics(
        http_healthy=True,
        error_rate=0.0,
        queue_depth=10,
        processing_latency_ms=200,
        lease_renewal_failures=0,
    )

    decision = analyzer.evaluate(metrics)
    dashboard = analyzer.dashboard(metrics, decision)

    assert decision.promote is True
    assert decision.rollback is False
    assert dashboard == {
        "http": {"healthy": True, "error_rate": 0.0},
        "scheduler": {"queue_depth": 10, "processing_latency_ms": 200},
        "worker": {"lease_renewal_failures": 0},
        "decision": {"promote": True, "rollback": False, "reasons": []},
    }
