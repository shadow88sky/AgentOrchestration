import asyncio

from src.common.audit import AuditQueue


class TestAuditQueue:
    def test_missing_request_id_is_generated_before_enqueue(self):
        published = []
        queue = AuditQueue(published.append)

        request_id = asyncio.run(queue.enqueue({"event": "agent.registered"}))
        assert request_id.startswith("req_")

        assert asyncio.run(queue.publish_batch()) == 1
        assert published[0]["request_id"] == request_id
        assert published[0]["metadata"]["attempts"] == 0

    def test_retry_preserves_request_id(self):
        published = []
        failures = {"remaining": 1}

        def flaky_publish(event):
            if failures["remaining"]:
                failures["remaining"] -= 1
                raise RuntimeError("temporary outage")
            published.append(event)

        queue = AuditQueue(flaky_publish, max_retries=1)
        asyncio.run(queue.enqueue({"event": "workflow.deleted"}, request_id="req-delete-123"))

        assert asyncio.run(queue.publish_batch()) == 0
        assert queue.pending_count() == 1
        assert asyncio.run(queue.publish_batch()) == 1

        assert published[0]["request_id"] == "req-delete-123"
        assert published[0]["metadata"]["attempts"] == 1

    def test_dead_letter_preserves_request_id_and_retry_metadata(self):
        def failing_publish(event):
            raise RuntimeError("sink unavailable")

        queue = AuditQueue(failing_publish, max_retries=0)
        asyncio.run(queue.enqueue({"event": "agent.deleted"}, request_id="req-dead-letter"))

        assert asyncio.run(queue.publish_batch()) == 0
        assert queue.pending_count() == 0

        dead_letters = queue.dead_letters()
        assert dead_letters == [
            {
                "event": "agent.deleted",
                "request_id": "req-dead-letter",
                "metadata": {
                    "enqueued_at": dead_letters[0]["metadata"]["enqueued_at"],
                    "attempts": 1,
                    "last_error": "sink unavailable",
                },
            }
        ]

    def test_batch_publish_preserves_each_request_id(self):
        published = []
        queue = AuditQueue(published.append)

        asyncio.run(queue.enqueue({"event": "batch.one"}, request_id="req-one"))
        asyncio.run(queue.enqueue({"event": "batch.two"}, request_id="req-two"))

        assert asyncio.run(queue.publish_batch(batch_size=2)) == 2
        assert [event["request_id"] for event in published] == ["req-one", "req-two"]
