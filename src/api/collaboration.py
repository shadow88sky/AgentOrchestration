"""Collaboration authorization helpers."""

import time
from dataclasses import dataclass
from typing import Callable, Dict, Optional, Set, Tuple


class AuthorizationError(Exception):
    """Raised when a collaboration action is not authorized."""


@dataclass(frozen=True)
class Principal:
    user_id: str
    workspace_id: str
    role: str
    session_id: str
    issued_at: float
    expires_at: float
    client_type: str = "browser"


@dataclass(frozen=True)
class SavedView:
    id: str
    workspace_id: str
    owner_user_id: str


@dataclass(frozen=True)
class AuthorizationDecision:
    allowed: bool
    user_id: str
    workspace_id: str
    target_workspace_id: str


class CollaborationAuthService:
    SHARE_ROLES = {"owner", "admin", "editor"}

    def __init__(self, now: Optional[Callable[[], float]] = None):
        self._now = now or time.time
        self._memberships: Dict[Tuple[str, str], str] = {}
        self._revoked_sessions: Set[str] = set()

    def add_membership(self, user_id: str, workspace_id: str, role: str) -> None:
        self._memberships[(user_id, workspace_id)] = role

    def revoke_session(self, session_id: str) -> None:
        self._revoked_sessions.add(session_id)

    def authorize_saved_view_share(
        self,
        principal: Optional[Principal],
        view: SavedView,
        target_workspace_id: str,
    ) -> AuthorizationDecision:
        self._validate_principal(principal)
        assert principal is not None

        if view.workspace_id != principal.workspace_id:
            raise AuthorizationError("workspace_scope_mismatch")

        current_role = self._memberships.get((principal.user_id, principal.workspace_id))
        if current_role is None:
            raise AuthorizationError("membership_required")
        if current_role not in self.SHARE_ROLES:
            raise AuthorizationError("insufficient_role")

        if (principal.user_id, target_workspace_id) not in self._memberships:
            raise AuthorizationError("target_membership_required")

        return AuthorizationDecision(
            allowed=True,
            user_id=principal.user_id,
            workspace_id=principal.workspace_id,
            target_workspace_id=target_workspace_id,
        )

    def _validate_principal(self, principal: Optional[Principal]) -> None:
        if principal is None or not principal.user_id:
            raise AuthorizationError("anonymous_principal")
        if principal.session_id in self._revoked_sessions:
            raise AuthorizationError("revoked_principal")
        if principal.expires_at <= self._now():
            raise AuthorizationError("stale_principal")
