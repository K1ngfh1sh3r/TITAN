import base64
import ssl

import httpx
import pytest

import titan.providers.opnsense.transport as opnsense_transport
from titan.core.config import OPNsenseConfig
from titan.providers.opnsense.transport import (
    OPNsenseAPIError,
    OPNsenseConnectionError,
    OPNsenseHTTPTransport,
    OPNsenseTimeoutError,
    OPNsenseTLSError,
)

CONFIG = OPNsenseConfig.model_validate(
    {
        "endpoint": "https://localhost",
        "verify_ssl": True,
    }
)

def make_client(handler: httpx.MockTransport) -> OPNsenseHTTPTransport:
    return OPNsenseHTTPTransport(
        config=CONFIG,
        api_key="test-api-key",
        api_secret="test-api-secret",
        transport=handler,
    )


def test_request_uses_basic_authentication() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        expected = base64.b64encode(
            b"test-api-key:test-api-secret"
        ).decode()
        assert request.headers["Authorization"] == f"Basic {expected}"
        assert request.url.path == "/api/core/firmware/status"
        assert request.headers["Accept"] == "application/json"
        return httpx.Response(200, json={"status": "ok"})

    with make_client(httpx.MockTransport(handler)) as client:
        result = client.request("GET", "core/firmware/status")

    assert result == {"status": "ok"}


def test_request_returns_json_without_data_envelope() -> None:
    payload = {"rows": [{"interface": "lan"}], "count": 1}

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    with make_client(httpx.MockTransport(handler)) as client:
        result = client.request("GET", "/interfaces/overview/export")

    assert result == payload


def test_post_sends_json_body() -> None:
    payload = {"enabled": True}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.read() == b'{"enabled":true}'
        return httpx.Response(200, json={"result": "saved"})

    with make_client(httpx.MockTransport(handler)) as client:
        result = client.request("POST", "test/action", json_data=payload)

    assert result == {"result": "saved"}


def test_empty_response_returns_none() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(204)

    with make_client(httpx.MockTransport(handler)) as client:
        result = client.request("POST", "test/action")

    assert result is None


def test_http_error_is_handled() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"message": "Unauthorized"})

    with make_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(OPNsenseAPIError, match="HTTP 401"):
            client.request("GET", "core/firmware/status")


def test_invalid_json_is_rejected() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not-json")

    with make_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(OPNsenseAPIError, match="invalid JSON"):
            client.request("GET", "test")


def test_connection_error_is_handled() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    with make_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(OPNsenseConnectionError):
            client.request("GET", "test")


def test_timeout_error_is_handled() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Request timed out", request=request)

    with make_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(OPNsenseTimeoutError):
            client.request("GET", "test")


def test_tls_error_is_handled() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(
            "TLS handshake failed",
            request=request,
        ) from ssl.SSLCertVerificationError("Certificate verification failed")

    with make_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(OPNsenseTLSError):
            client.request("GET", "test")


@pytest.mark.parametrize(
    ("api_key", "api_secret"),
    [
        ("", "secret"),
        ("key", ""),
        (" key", "secret"),
        ("key ", "secret"),
        ("key", " secret"),
        ("key", "secret "),
    ],
)
def test_invalid_credentials_are_rejected(
    api_key: str,
    api_secret: str,
) -> None:
    with pytest.raises(ValueError):
        OPNsenseHTTPTransport(
            config=CONFIG,
            api_key=api_key,
            api_secret=api_secret,
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, json={})
            ),
        )


def test_unsupported_method_is_rejected() -> None:
    with make_client(
        httpx.MockTransport(lambda request: httpx.Response(200, json={}))
    ) as client:
        with pytest.raises(ValueError, match="Unsupported"):
            client.request("DELETE", "test")


@pytest.mark.parametrize("path", ["", "../admin", "https://evil.example"])
def test_invalid_path_is_rejected(path: str) -> None:
    with make_client(
        httpx.MockTransport(lambda request: httpx.Response(200, json={}))
    ) as client:
        with pytest.raises(ValueError):
            client.request("GET", path)


def test_custom_ca_certificate_is_loaded(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ca_file = tmp_path / "opnsense-ca.pem"
    ca_file.write_text("test certificate")

    captured: dict[str, object] = {}
    ssl_context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)

    def fake_create_default_context(*, cafile: str) -> ssl.SSLContext:
        captured["cafile"] = cafile
        return ssl_context

    monkeypatch.setattr(
        opnsense_transport.ssl,
        "create_default_context",
        fake_create_default_context,
    )

    config = CONFIG.model_copy(update={"ca_cert": ca_file})

    with OPNsenseHTTPTransport(
        config=config,
        api_key="test-api-key",
        api_secret="test-api-secret",
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={})),
    ):
        pass

    assert captured["cafile"] == str(ca_file)


def test_custom_ca_requires_tls_verification(tmp_path) -> None:
    ca_file = tmp_path / "opnsense-ca.pem"
    ca_file.write_text("test certificate")

    config = CONFIG.model_copy(
        update={"ca_cert": ca_file, "verify_ssl": False}
    )

    with pytest.raises(ValueError, match="requires TLS verification"):
        OPNsenseHTTPTransport(
            config=config,
            api_key="test-api-key",
            api_secret="test-api-secret",
            transport=httpx.MockTransport(lambda request: httpx.Response(200, json={})),
        )
