"""SSRF guard. Addresses are checked without opening a socket to them."""

import pytest

from cito.fetch import FetchError, assert_public_url, is_blocked_ip


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",
        "10.1.2.3",
        "172.16.0.5",
        "192.168.1.9",
        "169.254.169.254",
        "224.0.0.1",
        "0.0.0.0",
        "::1",
        "fe80::1",
        "ff02::1",
    ],
)
def test_blocked_ranges(ip: str) -> None:
    assert is_blocked_ip(ip)


def test_public_address_is_allowed() -> None:
    assert is_blocked_ip("93.184.216.34") is False


def test_schemes_and_literals() -> None:
    with pytest.raises(FetchError):
        assert_public_url("file:///etc/passwd", resolve=False)
    with pytest.raises(FetchError):
        assert_public_url("http://127.0.0.1/secret", resolve=False)
    with pytest.raises(FetchError):
        assert_public_url("http://user:pass@example.com/", resolve=False)
    with pytest.raises(FetchError):
        assert_public_url("http://localhost/x", resolve=False)
