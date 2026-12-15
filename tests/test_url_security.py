import socket

import pytest

from cloudops.core.url_security import (
    UnsafeServiceURL,
    validate_public_service_url,
)


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1",
        "http://localhost",
        "http://10.0.0.1",
        "http://172.16.0.1",
        "http://192.168.1.1",
        "http://169.254.169.254",
        "http://[::1]",
        "http://[fc00::1]",
        "http://[fe80::1]",
        "ftp://example.com",
        "http://user:password@example.com",
    ],
)
def test_rejects_unsafe_service_urls(url, monkeypatch):
    def fake_getaddrinfo(host, port, type):
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))
        ]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)

    with pytest.raises(UnsafeServiceURL):
        validate_public_service_url(url)


def test_accepts_public_ipv4_address():
    validate_public_service_url("https://8.8.8.8")


def test_accepts_public_ipv6_address():
    validate_public_service_url("https://[2001:4860:4860::8888]")


def test_accepts_hostname_resolving_to_public_address(monkeypatch):
    def fake_getaddrinfo(host, port, type):
        return [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                "",
                ("93.184.216.34", port),
            )
        ]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)

    validate_public_service_url("https://example.com")


def test_rejects_hostname_with_mixed_public_and_private_addresses(monkeypatch):
    def fake_getaddrinfo(host, port, type):
        return [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                "",
                ("93.184.216.34", port),
            ),
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                "",
                ("192.168.1.10", port),
            ),
        ]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)

    with pytest.raises(UnsafeServiceURL):
        validate_public_service_url("https://example.com")


def test_rejects_hostname_that_cannot_be_resolved(monkeypatch):
    def fail_resolution(host, port, type):
        raise socket.gaierror("Name resolution failed")

    monkeypatch.setattr(socket, "getaddrinfo", fail_resolution)

    with pytest.raises(UnsafeServiceURL):
        validate_public_service_url("https://unresolvable.example")


def test_resolves_public_hostname_to_validated_ip(monkeypatch):
    from cloudops.core.url_security import resolve_public_service_url

    def fake_getaddrinfo(host, port, type):
        assert host == "example.com"
        assert port == 443
        return [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                "",
                ("93.184.216.34", port),
            )
        ]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)

    assert resolve_public_service_url("https://example.com/health") == (
        "example.com",
        "93.184.216.34",
    )


def test_resolves_public_ipv6_literal():
    from cloudops.core.url_security import resolve_public_service_url

    assert resolve_public_service_url(
        "https://[2001:4860:4860::8888]/health"
    ) == ("2001:4860:4860::8888", "2001:4860:4860::8888")
