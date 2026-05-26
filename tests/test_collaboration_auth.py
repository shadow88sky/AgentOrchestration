import pytest

from src.api.collaboration import (
    AuthorizationError,
    CollaborationAuthService,
    Principal,
    SavedView,
)


def make_service():
    service = CollaborationAuthService(now=lambda: 1000.0)
    service.add_membership("user-1", "workspace-a", "editor")
    service.add_membership("user-1", "workspace-b", "viewer")
    return service


def make_principal(**overrides):
    values = {
        "user_id": "user-1",
        "workspace_id": "workspace-a",
        "role": "editor",
        "session_id": "session-1",
        "issued_at": 900.0,
        "expires_at": 1100.0,
        "client_type": "browser",
    }
    values.update(overrides)
    return Principal(**values)


def test_saved_view_share_denies_anonymous_principal():
    service = make_service()
    view = SavedView("view-1", "workspace-a", "user-1")

    with pytest.raises(AuthorizationError) as error:
        service.authorize_saved_view_share(None, view, target_workspace_id="workspace-b")

    assert str(error.value) == "anonymous_principal"


def test_saved_view_share_denies_expired_browser_session():
    service = make_service()
    view = SavedView("view-1", "workspace-a", "user-1")
    principal = make_principal(expires_at=999.0, client_type="browser")

    with pytest.raises(AuthorizationError) as error:
        service.authorize_saved_view_share(principal, view, target_workspace_id="workspace-b")

    assert str(error.value) == "stale_principal"


def test_saved_view_share_denies_revoked_token_client_session():
    service = make_service()
    service.revoke_session("session-1")
    view = SavedView("view-1", "workspace-a", "user-1")
    principal = make_principal(client_type="token")

    with pytest.raises(AuthorizationError) as error:
        service.authorize_saved_view_share(principal, view, target_workspace_id="workspace-b")

    assert str(error.value) == "revoked_principal"


def test_saved_view_share_denies_insufficient_or_wrong_workspace_membership():
    service = make_service()
    service.add_membership("user-2", "workspace-a", "viewer")
    view = SavedView("view-1", "workspace-a", "user-1")
    viewer = make_principal(user_id="user-2", role="viewer", session_id="session-2")
    wrong_workspace = make_principal(workspace_id="workspace-b", role="editor")

    with pytest.raises(AuthorizationError) as viewer_error:
        service.authorize_saved_view_share(viewer, view, target_workspace_id="workspace-b")
    with pytest.raises(AuthorizationError) as workspace_error:
        service.authorize_saved_view_share(wrong_workspace, view, target_workspace_id="workspace-b")

    assert str(viewer_error.value) == "insufficient_role"
    assert str(workspace_error.value) == "workspace_scope_mismatch"


def test_saved_view_share_allows_active_member_with_share_role():
    service = make_service()
    view = SavedView("view-1", "workspace-a", "user-1")
    principal = make_principal(client_type="token")

    decision = service.authorize_saved_view_share(
        principal,
        view,
        target_workspace_id="workspace-b",
    )

    assert decision.allowed is True
    assert decision.user_id == "user-1"
    assert decision.workspace_id == "workspace-a"
    assert decision.target_workspace_id == "workspace-b"
