from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.middleware import ProxyForwardedHeaderMiddleware


def make_app(fail: bool = False):
    app = FastAPI()
    app.add_middleware(ProxyForwardedHeaderMiddleware)

    @app.get("/status")
    async def status():
        if fail:
            raise RuntimeError("boom")
        return {"status": "ok"}

    return app


def test_proxy_middleware_allows_matching_forwarded_headers():
    client = TestClient(make_app())

    response = client.get(
        "/status",
        headers={
            "Forwarded": "for=203.0.113.10;proto=https;host=api.example.test",
            "X-Forwarded-For": "203.0.113.10",
            "X-Forwarded-Proto": "https",
            "X-Forwarded-Host": "api.example.test",
        },
    )

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_proxy_middleware_rejects_conflicting_forwarded_headers_without_echoing_values():
    client = TestClient(make_app())

    response = client.get(
        "/status",
        headers={
            "Forwarded": "for=203.0.113.10;proto=https;host=api.example.test",
            "X-Forwarded-For": "198.51.100.77",
            "X-Forwarded-Proto": "http",
            "X-Forwarded-Host": "evil.example.test",
        },
    )

    assert response.status_code == 400
    assert response.text == "Conflicting forwarded headers"
    assert response.headers["x-forwarded-validation"] == "rejected"
    assert "198.51.100.77" not in response.text
    assert "evil.example.test" not in response.text


def test_proxy_middleware_clears_request_state_after_exception_path():
    failing_client = TestClient(make_app(fail=True), raise_server_exceptions=False)
    ok_client = TestClient(make_app())

    first = failing_client.get(
        "/status",
        headers={
            "Forwarded": "for=203.0.113.10",
            "X-Forwarded-For": "203.0.113.10",
        },
    )
    second = ok_client.get("/status")

    assert first.status_code == 500
    assert second.status_code == 200
    assert second.json() == {"status": "ok"}
