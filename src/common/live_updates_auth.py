"""Authorization service for live-update websocket token minting."""

import secrets
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Set


class LiveUpdateAuthError(Exception):
    def __init__(self, reason: str, status_code: int = 403):
        super().__init__(reason)
        self.reason = reason
        self.status_code = status_code


@dataclass
class PrincipalToken:
    token: str
    principal_id: str
    workspace_id: str
    role: str
    scopes: Set[str]
    expires_at: float
    revoked: bool = False
    anonymous: bool = False


class LiveUpdateAuthService:
    _allowed_roles = {"operator", "admin"}

    def __init__(self):
        self._tokens: Dict[str, PrincipalToken] = {}
        self._issued_tokens: Dict[str, Dict] = {}
        self._audit: List[Dict] = []

    def reset(self) -> None:
        self._tokens.clear()
        self._issued_tokens.clear()
        self._audit.clear()

    def register_token(
        self,
        token: str,
        *,
        principal_id: str,
        workspace_id: str,
        role: str,
        scopes: Set[str],
        expires_at: float,
        revoked: bool = False,
        anonymous: bool = False,
    ) -> None:
        self._tokens[token] = PrincipalToken(
            token=token,
            principal_id=principal_id,
            workspace_id=workspace_id,
            role=role,
            scopes=set(scopes),
            expires_at=expires_at,
            revoked=revoked,
            anonymous=anonymous,
        )

    def mint_websocket_token(self, credential: Optional[str], workspace_id: str) -> Dict:
        principal = self._authorize(credential, workspace_id)
        websocket_token = secrets.token_urlsafe(32)
        expires_at = int(time.time() + 300)
        self._issued_tokens[websocket_token] = {
            "principal_id": principal.principal_id,
            "workspace_id": workspace_id,
            "expires_at": expires_at,
        }
        self._record("live_update_token_minted", workspace_id, principal.principal_id)
        return {
            "token": websocket_token,
            "token_type": "websocket",
            "workspace_id": workspace_id,
            "expires_at": expires_at,
        }

    def audit_records(self) -> List[Dict]:
        return list(self._audit)

    def _authorize(self, credential: Optional[str], workspace_id: str) -> PrincipalToken:
        if not credential:
            self._deny("missing_credentials", workspace_id, status_code=401)
        principal = self._tokens.get(credential or "")
        if principal is None:
            self._deny("unknown_credentials", workspace_id, status_code=401)
        if principal.revoked:
            self._deny("revoked", workspace_id, principal.principal_id)
        if principal.anonymous:
            self._deny("anonymous", workspace_id, principal.principal_id)
        if principal.expires_at <= time.time():
            self._deny("expired", workspace_id, principal.principal_id)
        if principal.workspace_id != workspace_id:
            self._deny("workspace_mismatch", workspace_id, principal.principal_id)
        if "live_updates:mint" not in principal.scopes:
            self._deny("missing_scope", workspace_id, principal.principal_id)
        if principal.role not in self._allowed_roles:
            self._deny("insufficient_role", workspace_id, principal.principal_id)
        return principal

    def _deny(
        self,
        reason: str,
        workspace_id: str,
        principal_id: Optional[str] = None,
        *,
        status_code: int = 403,
    ) -> None:
        self._record("live_update_token_denied", workspace_id, principal_id, reason=reason)
        raise LiveUpdateAuthError(reason, status_code=status_code)

    def _record(
        self,
        event: str,
        workspace_id: str,
        principal_id: Optional[str],
        *,
        reason: Optional[str] = None,
    ) -> None:
        record = {
            "event": event,
            "workspace_id": workspace_id,
            "principal_id": principal_id,
        }
        if reason:
            record["reason"] = reason
        self._audit.append(record)


live_update_auth = LiveUpdateAuthService()
