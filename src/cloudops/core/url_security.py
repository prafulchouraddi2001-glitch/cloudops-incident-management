import ipaddress
import socket
from urllib.parse import urlsplit


class UnsafeServiceURL(ValueError):
    """Raised when a service URL targets a non-public network address."""


def resolve_public_service_url(url: str) -> tuple[str, str]:
    """Return the original hostname and one validated public IP address."""
    try:
        parsed = urlsplit(url)

        if parsed.scheme.lower() not in {"http", "https"}:
            raise UnsafeServiceURL("Only HTTP and HTTPS service URLs are allowed.")

        if not parsed.hostname:
            raise UnsafeServiceURL("The service URL must include a hostname.")

        if parsed.username is not None or parsed.password is not None:
            raise UnsafeServiceURL("Credentials are not allowed in service URLs.")

        hostname = parsed.hostname
        port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)

        try:
            addresses = [ipaddress.ip_address(hostname)]
        except ValueError:
            try:
                resolved = socket.getaddrinfo(
                    hostname,
                    port,
                    type=socket.SOCK_STREAM,
                )
            except (OSError, UnicodeError) as exc:
                raise UnsafeServiceURL(
                    "The service hostname could not be resolved."
                ) from exc

            addresses = list(
                dict.fromkeys(
                    ipaddress.ip_address(result[4][0])
                    for result in resolved
                )
            )

        if not addresses:
            raise UnsafeServiceURL("The service hostname has no resolved addresses.")

        if any(not address.is_global for address in addresses):
            raise UnsafeServiceURL(
                "Service URLs must resolve exclusively to public IP addresses."
            )

        return hostname, str(addresses[0])

    except UnsafeServiceURL:
        raise
    except (ValueError, UnicodeError) as exc:
        raise UnsafeServiceURL("The service URL is invalid.") from exc


def validate_public_service_url(url: str) -> None:
    """Reject service URLs that resolve to non-public IP addresses."""
    resolve_public_service_url(url)
