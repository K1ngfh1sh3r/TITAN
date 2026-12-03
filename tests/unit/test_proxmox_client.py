import ssl

import httpx
import pytest

import titan.providers.proxmox.client as proxmox_client
from titan.core.config import ProxmoxConfig
from titan.providers.proxmox.client import (
    ProxmoxAPIError,
    ProxmoxClient,
    ProxmoxConnectionError,
    ProxmoxTimeoutError,
    ProxmoxTLSError,
)

CONFIG = ProxmoxConfig(
    endpoint="https://localhost:8006",
    node="pve",
    storage="local-lvm",
    verify_ssl=True,
)


def make_client(handler: httpx.MockTransport) -> ProxmoxClient:
    return ProxmoxClient(
        config=CONFIG,
        token_id="titan@pve!automation",
        token_secret="test-secret",
        transport=handler,
    )


def test_get_version() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api2/json/version"
        assert request.headers["Authorization"] == ("PVEAPIToken=titan@pve!automation=test-secret")
        return httpx.Response(
            200,
            json={"data": {"version": "9.2", "release": "test"}},
        )

    with make_client(httpx.MockTransport(handler)) as client:
        result = client.get_version()

    assert result["version"] == "9.2"


def test_get_nodes() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api2/json/nodes"
        return httpx.Response(
            200,
            json={"data": [{"node": "pve", "status": "online"}]},
        )

    with make_client(httpx.MockTransport(handler)) as client:
        result = client.get_nodes()

    assert len(result) == 1
    assert result[0]["node"] == "pve"


def test_http_error_is_handled() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"data": None})

    with make_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(ProxmoxAPIError, match="HTTP 401"):
            client.get_version()


def test_connection_error_is_handled() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    with make_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(ProxmoxConnectionError):
            client.get_version()


def test_empty_credentials_are_rejected() -> None:
    with pytest.raises(ValueError, match="token"):
        ProxmoxClient(
            config=CONFIG,
            token_id="",
            token_secret="test-secret",
            transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"data": {}})),
        )


@pytest.mark.parametrize(
    ("token_id", "token_secret"),
    [
        (" titan@pve!automation", "test-secret"),
        ("titan@pve!automation ", "test-secret"),
        ("titan@pve!automation", " test-secret"),
        ("titan@pve!automation", "test-secret "),
    ],
)
def test_credentials_with_surrounding_whitespace_are_rejected(
    token_id: str,
    token_secret: str,
) -> None:
    with pytest.raises(ValueError, match="surrounding whitespace"):
        ProxmoxClient(
            config=CONFIG,
            token_id=token_id,
            token_secret=token_secret,
            transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"data": {}})),
        )


def test_timeout_error_is_handled() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Request timed out", request=request)

    with make_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(ProxmoxTimeoutError):
            client.get_version()


def test_tls_error_is_handled() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(
            "TLS handshake failed",
            request=request,
        ) from ssl.SSLCertVerificationError("Certificate verification failed")

    with make_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(ProxmoxTLSError):
            client.get_version()


def test_custom_ca_certificate_is_loaded(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ca_file = tmp_path / "proxmox-ca.pem"
    ca_file.write_text("test certificate")

    captured: dict[str, object] = {}
    ssl_context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)

    def fake_create_default_context(*, cafile: str) -> ssl.SSLContext:
        captured["cafile"] = cafile
        return ssl_context

    monkeypatch.setattr(
        proxmox_client.ssl,
        "create_default_context",
        fake_create_default_context,
    )

    config = CONFIG.model_copy(update={"ca_cert": ca_file})

    with ProxmoxClient(
        config=config,
        token_id="titan@pve!automation",
        token_secret="test-secret",
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"data": {}})),
    ) as client:
        assert client is not None

    assert captured["cafile"] == str(ca_file)


def test_custom_ca_requires_tls_verification(tmp_path) -> None:
    ca_file = tmp_path / "proxmox-ca.pem"
    ca_file.write_text("test certificate")

    config = CONFIG.model_copy(
        update={
            "ca_cert": ca_file,
            "verify_ssl": False,
        }
    )

    with pytest.raises(ValueError, match="requires TLS verification"):
        ProxmoxClient(
            config=config,
            token_id="titan@pve!automation",
            token_secret="test-secret",
            transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"data": {}})),
        )

def test_get_cluster_resources() -> None:
    resources = [
        {"type": "node", "node": "pve", "status": "online"},
        {"type": "qemu", "vmid": 100, "name": "test-vm"},
        {"type": "storage", "storage": "local-lvm", "node": "pve"},
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api2/json/cluster/resources"
        return httpx.Response(200, json={"data": resources})

    with make_client(httpx.MockTransport(handler)) as client:
        result = client.get_cluster_resources()

    assert result == resources
    assert result[0]["type"] == "node"
    assert result[1]["type"] == "qemu"
    assert result[2]["type"] == "storage"


def test_get_cluster_resources_rejects_unexpected_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": {"resources": []}})

    with make_client(httpx.MockTransport(handler)) as client:
        with pytest.raises(ProxmoxAPIError, match="Unexpected cluster resources"):
            client.get_cluster_resources()
