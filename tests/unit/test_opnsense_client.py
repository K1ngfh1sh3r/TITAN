import json

import httpx
import pytest

from titan.core.config import OPNsenseConfig
from titan.providers.opnsense.client import (
    OPNsenseAPIError,
    OPNsenseClient,
)

CONFIG = OPNsenseConfig.model_validate(
    {
        "endpoint": "https://localhost",
        "verify_ssl": True,
    }
)


def make_client(handler: httpx.MockTransport) -> OPNsenseClient:
    return OPNsenseClient(
        config=CONFIG,
        api_key="test-api-key",
        api_secret="test-api-secret",
        transport=handler,
    )


def test_get_delegates_to_transport() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/api/core/firmware/status"
        return httpx.Response(200, json={"status": "ok"})

    with make_client(httpx.MockTransport(handler)) as client:
        result = client.get("core/firmware/status")

    assert result == {"status": "ok"}


def test_get_returns_list_response() -> None:
    payload = [{"name": "lan"}, {"name": "wan"}]

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    with make_client(httpx.MockTransport(handler)) as client:
        result = client.get("interfaces")

    assert result == payload


def test_get_propagates_api_errors() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403)

    with make_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(OPNsenseAPIError, match="HTTP 403"):
            client.get("restricted/resource")


def test_context_manager_closes_client() -> None:
    handler = httpx.MockTransport(
        lambda request: httpx.Response(200, json={"status": "ok"})
    )

    with make_client(handler) as client:
        assert client.get("test") == {"status": "ok"}

    with pytest.raises(RuntimeError, match="Cannot send a request"):
        client.get("test")

def test_post_sends_json_payload() -> None:
    payload = {"enabled": True, "description": "TITAN test"}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == "/api/test/resource"
        assert json.loads(request.content) == payload

        return httpx.Response(200, json={"result": "saved"})

    with make_client(httpx.MockTransport(handler)) as client:
        result = client.post("test/resource", json_data=payload)

    assert result == {"result": "saved"}
