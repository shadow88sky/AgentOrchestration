"""Webhook subscription validation and delivery helpers."""

from dataclasses import dataclass, field
from itertools import count
from typing import Callable, Dict, Iterable, List, Optional, Set


class WebhookValidationError(ValueError):
    """Raised when a webhook subscription or delivery request is invalid."""


@dataclass(frozen=True)
class WebhookSubscription:
    id: str
    workspace_id: str
    endpoint_url: str
    event_types: Set[str]
    secret_version: int = 1
    enabled: bool = True


@dataclass
class WebhookDeliveryRecord:
    id: str
    subscription_id: str
    workspace_id: str
    event_type: str
    event_id: str
    payload: Dict
    secret_version: int
    success: bool = False
    attempts: int = 0
    error: Optional[str] = None


DeliveryCallback = Callable[[WebhookSubscription, Dict], None]


class WebhookRegistry:
    """In-memory webhook registry used by API and orchestration tests."""

    def __init__(self, allowed_event_types: Iterable[str]):
        self._allowed_event_types = set(allowed_event_types)
        self._subscriptions: Dict[str, WebhookSubscription] = {}
        self._records: Dict[str, WebhookDeliveryRecord] = {}
        self._subscription_ids = count(1)
        self._record_ids = count(1)

    def create_subscription(
        self,
        workspace_id: str,
        endpoint_url: str,
        event_types: Iterable[str],
    ) -> WebhookSubscription:
        requested_event_types = set(event_types)
        invalid = requested_event_types - self._allowed_event_types
        if invalid:
            invalid_list = ", ".join(sorted(invalid))
            raise WebhookValidationError(f"event_type outside allowlist: {invalid_list}")
        if not requested_event_types:
            raise WebhookValidationError("event_type list cannot be empty")

        subscription = WebhookSubscription(
            id=f"sub-{next(self._subscription_ids)}",
            workspace_id=workspace_id,
            endpoint_url=endpoint_url,
            event_types=requested_event_types,
        )
        self._subscriptions[subscription.id] = subscription
        return subscription

    def subscriptions_for_workspace(self, workspace_id: str) -> List[WebhookSubscription]:
        return [
            subscription
            for subscription in self._subscriptions.values()
            if subscription.workspace_id == workspace_id
        ]

    def disable_subscription(self, subscription_id: str) -> None:
        subscription = self._require_subscription(subscription_id)
        self._subscriptions[subscription_id] = WebhookSubscription(
            id=subscription.id,
            workspace_id=subscription.workspace_id,
            endpoint_url=subscription.endpoint_url,
            event_types=set(subscription.event_types),
            secret_version=subscription.secret_version,
            enabled=False,
        )

    def rotate_secret(self, subscription_id: str) -> WebhookSubscription:
        subscription = self._require_subscription(subscription_id)
        rotated = WebhookSubscription(
            id=subscription.id,
            workspace_id=subscription.workspace_id,
            endpoint_url=subscription.endpoint_url,
            event_types=set(subscription.event_types),
            secret_version=subscription.secret_version + 1,
            enabled=subscription.enabled,
        )
        self._subscriptions[subscription_id] = rotated
        return rotated

    def deliver_event(
        self,
        workspace_id: str,
        event_type: str,
        event_id: str,
        payload: Dict,
        callback: DeliveryCallback,
    ) -> List[WebhookDeliveryRecord]:
        if event_type not in self._allowed_event_types:
            return []

        records = []
        sanitized_payload = self._sanitize_payload(payload)
        for subscription in self._subscriptions.values():
            if not self._can_deliver(subscription, workspace_id, event_type):
                continue
            record = self._record_delivery(
                subscription=subscription,
                event_type=event_type,
                event_id=event_id,
                payload=sanitized_payload,
            )
            self._dispatch(record, callback)
            records.append(record)
        return records

    def retry_delivery(
        self,
        record_id: str,
        callback: DeliveryCallback,
    ) -> WebhookDeliveryRecord:
        record = self._records[record_id]
        if record.success:
            return record

        subscription = self._require_subscription(record.subscription_id)
        if not self._can_deliver(subscription, record.workspace_id, record.event_type):
            record.error = "subscription is no longer eligible for delivery"
            return record
        if subscription.secret_version != record.secret_version:
            record.error = "subscription secret was rotated"
            return record

        self._dispatch(record, callback)
        return record

    def delivery_records(self, subscription_id: str) -> List[WebhookDeliveryRecord]:
        return [
            record
            for record in self._records.values()
            if record.subscription_id == subscription_id
        ]

    def _require_subscription(self, subscription_id: str) -> WebhookSubscription:
        try:
            return self._subscriptions[subscription_id]
        except KeyError as exc:
            raise WebhookValidationError("unknown subscription") from exc

    def _can_deliver(
        self,
        subscription: WebhookSubscription,
        workspace_id: str,
        event_type: str,
    ) -> bool:
        return (
            subscription.enabled
            and subscription.workspace_id == workspace_id
            and event_type in subscription.event_types
        )

    def _record_delivery(
        self,
        subscription: WebhookSubscription,
        event_type: str,
        event_id: str,
        payload: Dict,
    ) -> WebhookDeliveryRecord:
        key = f"{subscription.id}:{event_id}"
        for record in self._records.values():
            if f"{record.subscription_id}:{record.event_id}" == key:
                return record

        record = WebhookDeliveryRecord(
            id=f"delivery-{next(self._record_ids)}",
            subscription_id=subscription.id,
            workspace_id=subscription.workspace_id,
            event_type=event_type,
            event_id=event_id,
            payload=dict(payload),
            secret_version=subscription.secret_version,
        )
        self._records[record.id] = record
        return record

    def _dispatch(self, record: WebhookDeliveryRecord, callback: DeliveryCallback) -> None:
        if record.success:
            return

        subscription = self._require_subscription(record.subscription_id)
        record.attempts += 1
        try:
            callback(subscription, dict(record.payload))
        except Exception as exc:
            record.error = str(exc)
            record.success = False
            raise
        else:
            record.success = True
            record.error = None

    @staticmethod
    def _sanitize_payload(payload: Dict) -> Dict:
        return {
            key: value
            for key, value in payload.items()
            if not key.startswith("_internal")
        }
