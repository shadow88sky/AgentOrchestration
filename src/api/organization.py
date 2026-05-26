"""Organization switching helpers."""

import hashlib
import secrets
import time
from dataclasses import dataclass
from typing import Callable, Dict, Optional


@dataclass(frozen=True)
class CsrfTokenRecord:
    session_id: str
    organization_id: str
    expires_at: float


class OrganizationSwitchService:
    def __init__(
        self,
        token_ttl_seconds: int = 300,
        now: Callable[[], float] = time.time,
    ):
        self.token_ttl_seconds = token_ttl_seconds
        self._now = now
        self._tokens: Dict[str, CsrfTokenRecord] = {}
        self._active_organizations: Dict[str, str] = {}

    def reset(self) -> None:
        self._tokens.clear()
        self._active_organizations.clear()

    def issue_switch_token(self, session_id: str, organization_id: str) -> str:
        token = secrets.token_urlsafe(32)
        self._tokens[self._digest(token)] = CsrfTokenRecord(
            session_id=session_id,
            organization_id=organization_id,
            expires_at=self._now() + self.token_ttl_seconds,
        )
        return token

    def switch_organization(
        self,
        session_id: str,
        organization_id: str,
        csrf_token: str,
    ) -> bool:
        record = self._tokens.get(self._digest(csrf_token))
        if not record or record.expires_at < self._now():
            return False
        if record.session_id != session_id:
            return False
        if record.organization_id != organization_id:
            return False

        self._active_organizations[session_id] = organization_id
        return True

    def active_organization(self, session_id: str) -> Optional[str]:
        return self._active_organizations.get(session_id)

    @staticmethod
    def _digest(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()
