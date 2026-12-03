import ipaddress
import re
from urllib.parse import urlsplit, urlunsplit


def normalize_url(url: str) -> str:
    """Normalize and validate an HTTP or HTTPS URL."""

    if not isinstance(url, str):
        raise ValueError("URL must be a string")

    url = url.strip()

    if not url:
        raise ValueError("URL cannot be empty")

    if any(char.isspace() or ord(char) < 32 for char in url):
        raise ValueError("URL must not contain whitespace or control characters")

    # Add HTTPS when the URL has no scheme.
    if "://" not in url:
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", url):
            raise ValueError("Only HTTP and HTTPS are allowed")
        url = f"https://{url}"

    try:
        parsed = urlsplit(url)

        scheme = parsed.scheme.lower()

        if scheme not in ("http", "https"):
            raise ValueError("Only HTTP and HTTPS are allowed")

        if not parsed.hostname:
            raise ValueError("URL must contain a hostname")

        if parsed.username is not None or parsed.password is not None:
            raise ValueError("Credentials in URLs are not allowed")

        hostname = parsed.hostname.rstrip(".").lower()

        if not hostname:
            raise ValueError("Invalid hostname")

        # Block localhost and its subdomains.
        if hostname == "localhost" or hostname.endswith(".localhost"):
            raise ValueError("Localhost addresses are not allowed")

        # Validate IP addresses and block non-public addresses.
        try:
            ip = ipaddress.ip_address(hostname)

            if not ip.is_global:
                raise ValueError("Private or non-public IP addresses are not allowed")

            if isinstance(ip, ipaddress.IPv6Address):
                hostname = f"[{ip.compressed}]"
            else:
                hostname = str(ip)

        except ValueError as error:
            # Re-raise our own security error.
            if "not allowed" in str(error):
                raise

            # Otherwise, the hostname may be a regular domain.
            if ":" in hostname:
                raise ValueError("Invalid hostname") from error

            try:
                hostname = hostname.encode("idna").decode("ascii").lower()
            except UnicodeError as idna_error:
                raise ValueError("Invalid international domain name") from idna_error

            # Validate domain labels.
            if len(hostname) > 253:
                raise ValueError("Hostname is too long")

            labels = hostname.split(".")

            for label in labels:
                if (
                    not label
                    or len(label) > 63
                    or not re.fullmatch(
                        r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?",
                        label,
                    )
                ):
                    raise ValueError("Invalid hostname")

            # Reject ambiguous numeric hosts such as 127.1.
            if all(label.isdigit() for label in labels):
                raise ValueError("Invalid IP address")

        port = parsed.port

        if port is not None and not 1 <= port <= 65535:
            raise ValueError("Invalid port")

        if (scheme == "http" and port == 80) or (
            scheme == "https" and port == 443
        ):
            port = None

        netloc = hostname

        if port is not None:
            netloc = f"{netloc}:{port}"

        path = parsed.path.rstrip("/")

        return urlunsplit(
            (
                scheme,
                netloc,
                path,
                parsed.query,
                "",
            )
        )

    except ValueError as error:
        raise ValueError(f"Invalid URL: {error}") from error
