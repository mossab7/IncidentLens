from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
import ssl
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from dataclasses import dataclass
from typing import Any, Literal, overload
from urllib.parse import unquote, urlsplit, urlunsplit

import httpcore
import httpx
from httpcore._backends.auto import AutoBackend
from httpcore._backends.base import AsyncNetworkBackend, AsyncNetworkStream

Resolver = Callable[[str, int], Awaitable[Iterable[str]]]
_ENCODED_PATH_SEPARATOR = re.compile(r"%(?:2f|5c)", re.IGNORECASE)


class ProviderError(Exception):
    """A stable, safe-to-report telemetry integration failure."""

    def __init__(self, code: str, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable


async def _resolve(host: str, port: int) -> tuple[str, ...]:
    loop = asyncio.get_running_loop()
    records = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return tuple(dict.fromkeys(record[4][0] for record in records))


def _allowed_address(
    address: ipaddress.IPv4Address | ipaddress.IPv6Address,
    networks: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...],
) -> bool:
    if address.is_global:
        return True
    return any(address.version == network.version and address in network for network in networks)


def validate_base_url(
    value: str,
    allowed_cidrs: Iterable[str] = (),
) -> tuple[str, tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]]:
    """Validate a deployment-owned origin. Request data never supplies this URL."""
    try:
        parts = urlsplit(value)
        networks = tuple(ipaddress.ip_network(item, strict=True) for item in allowed_cidrs)
        port = parts.port
    except ValueError as exc:
        raise ValueError("invalid provider URL or allowed network") from exc
    if (
        parts.scheme not in {"http", "https"}
        or not parts.hostname
        or parts.username is not None
        or parts.password is not None
        or parts.query
        or parts.fragment
    ):
        raise ValueError(
            "provider URL must be an http(s) origin/path without credentials, query, or fragment"
        )
    if port is not None and not 1 <= port <= 65535:
        raise ValueError("provider URL port is invalid")
    canonical_path = parts.path
    for _ in range(8):
        if _ENCODED_PATH_SEPARATOR.search(canonical_path):
            raise ValueError("provider URL path cannot contain encoded slash or backslash")
        if any(segment in {".", ".."} for segment in canonical_path.split("/")):
            raise ValueError("provider URL path cannot contain dot segments")
        decoded_path = unquote(canonical_path, errors="strict")
        if decoded_path == canonical_path:
            break
        canonical_path = decoded_path
    else:
        raise ValueError("provider URL path has excessive nested encoding")
    if "\\" in canonical_path:
        raise ValueError("provider URL path cannot contain backslashes")
    if any(segment in {".", ".."} for segment in canonical_path.split("/")):
        raise ValueError("provider URL path cannot contain dot segments")
    canonical = urlunsplit((parts.scheme, parts.netloc, canonical_path, "", ""))
    return canonical.rstrip("/"), networks


class _PinnedBackend(AsyncNetworkBackend):
    """Connect to the exact IP set validated immediately before the HTTP request.

    The original hostname remains in the HTTP origin, preserving Host and TLS SNI while
    preventing a second DNS lookup from escaping the validation decision.
    """

    def __init__(self, pins: dict[tuple[str, int], str]) -> None:
        self._pins = pins
        self._backend = AutoBackend()

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,  # noqa: ASYNC109 - required by httpcore backend protocol
        local_address: str | None = None,
        socket_options: Any = None,
    ) -> AsyncNetworkStream:
        try:
            pinned = self._pins[(host.decode() if isinstance(host, bytes) else host, port)]
        except KeyError as exc:
            raise OSError("provider connection was not DNS validated") from exc
        return await self._backend.connect_tcp(
            pinned,
            port,
            timeout=timeout,
            local_address=local_address,
            socket_options=socket_options,
        )

    async def connect_unix_socket(
        self,
        path: str,
        timeout: float | None = None,  # noqa: ASYNC109 - required by httpcore backend protocol
        socket_options: Any = None,  # noqa: ASYNC109
    ) -> AsyncNetworkStream:
        raise OSError("Unix sockets are not supported for telemetry providers")

    async def sleep(self, seconds: float) -> None:
        await self._backend.sleep(seconds)


class _CoreStream(httpx.AsyncByteStream):
    def __init__(self, stream: Any) -> None:
        self._stream = stream

    async def __aiter__(self) -> AsyncIterator[bytes]:
        async for chunk in self._stream:
            yield chunk

    async def aclose(self) -> None:
        await self._stream.aclose()


class _PinnedTransport(httpx.AsyncBaseTransport):
    def __init__(
        self,
        pins: dict[tuple[str, int], str],
        *,
        verify: ssl.SSLContext | bool,
        max_connections: int,
    ) -> None:
        if verify is False:
            raise ValueError("TLS certificate verification cannot be disabled")
        self._pool = httpcore.AsyncConnectionPool(
            ssl_context=verify
            if isinstance(verify, ssl.SSLContext)
            else ssl.create_default_context(),
            max_connections=max_connections,
            max_keepalive_connections=0,
            retries=0,
            network_backend=_PinnedBackend(pins),
        )

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        url = request.url
        core_request = httpcore.Request(
            method=request.method,
            url=httpcore.URL(
                scheme=url.raw_scheme,
                host=url.raw_host,
                port=url.port,
                target=url.raw_path,
            ),
            headers=request.headers.raw,
            content=request.stream,
            extensions=request.extensions,
        )
        response = await self._pool.handle_async_request(core_request)
        return httpx.Response(
            status_code=response.status,
            headers=response.headers,
            stream=_CoreStream(response.stream),
            extensions=response.extensions,
            request=request,
        )

    async def aclose(self) -> None:
        await self._pool.aclose()


@dataclass(frozen=True)
class HttpLimits:
    connect_timeout: float = 2.0
    read_timeout: float = 5.0
    write_timeout: float = 2.0
    pool_timeout: float = 1.0
    max_response_bytes: int = 1_000_000
    max_results: int = 100
    retries: int = 2

    def __post_init__(self) -> None:
        if min(self.connect_timeout, self.read_timeout, self.write_timeout, self.pool_timeout) <= 0:
            raise ValueError("provider timeouts must be positive")
        if not 1 <= self.max_response_bytes <= 10_000_000:
            raise ValueError("max_response_bytes must be between 1 and 10000000")
        if not 1 <= self.max_results <= 1000 or not 0 <= self.retries <= 3:
            raise ValueError("provider result/retry limits exceed safe bounds")


class SafeHttpProvider:
    name: str
    service_path: str

    def __init__(
        self,
        base_url: str,
        *,
        allowed_cidrs: Iterable[str] = (),
        limits: HttpLimits | None = None,
        resolver: Resolver = _resolve,
        verify: ssl.SSLContext | bool = True,
        transport_factory: Callable[
            [dict[tuple[str, int], str], ssl.SSLContext | bool, int], httpx.AsyncBaseTransport
        ]
        | None = None,
    ) -> None:
        self.base_url, self._allowed_networks = validate_base_url(base_url, allowed_cidrs)
        self.limits = limits or HttpLimits()
        self._resolver = resolver
        self._verify = verify
        self._transport_factory = transport_factory or (
            lambda pins, tls, count: _PinnedTransport(pins, verify=tls, max_connections=count)
        )

    async def _validated_pins(self) -> dict[tuple[str, int], str]:
        parts = urlsplit(self.base_url)
        host = parts.hostname
        if host is None:
            raise ProviderError("invalid_endpoint", "Provider endpoint has no host")
        port = parts.port or (443 if parts.scheme == "https" else 80)
        addresses: tuple[str, ...]
        try:
            literal = ipaddress.ip_address(host)
            addresses = (str(literal),)
        except ValueError:
            try:
                addresses = tuple(
                    await asyncio.wait_for(
                        self._resolver(host, port), timeout=self.limits.connect_timeout
                    )
                )
            except (OSError, TimeoutError) as exc:
                raise ProviderError(
                    "dns_failure", "Provider endpoint could not be resolved", retryable=True
                ) from exc
        if not addresses:
            raise ProviderError(
                "dns_failure", "Provider endpoint resolved to no addresses", retryable=True
            )
        parsed: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
        try:
            parsed = [ipaddress.ip_address(item) for item in addresses]
        except ValueError as exc:
            raise ProviderError(
                "dns_failure", "Provider endpoint returned an invalid address"
            ) from exc
        # Reject mixed answers too: an HTTP stack must not have a disallowed fallback address.
        if any(not _allowed_address(address, self._allowed_networks) for address in parsed):
            raise ProviderError(
                "address_denied", "Provider endpoint resolved outside configured network policy"
            )
        return {(host, port): str(parsed[0])}

    @overload
    async def _get_json(
        self,
        path: str,
        params: dict[str, str | int],
        *,
        headers: dict[str, str] | None = None,
        allow_array: Literal[False] = False,
        require_json_content_type: bool = False,
    ) -> dict[str, Any]: ...

    @overload
    async def _get_json(
        self,
        path: str,
        params: dict[str, str | int],
        *,
        headers: dict[str, str] | None = None,
        allow_array: Literal[True],
        require_json_content_type: bool = False,
    ) -> dict[str, Any] | list[Any]: ...

    async def _get_json(
        self,
        path: str,
        params: dict[str, str | int],
        *,
        headers: dict[str, str] | None = None,
        allow_array: bool = False,
        require_json_content_type: bool = False,
    ) -> dict[str, Any] | list[Any]:
        if path.startswith("/") or ".." in path.split("/"):
            raise ProviderError("invalid_path", "Provider request path is invalid")
        url = f"{self.base_url}/{self.service_path}/{path}"
        timeout = httpx.Timeout(
            connect=self.limits.connect_timeout,
            read=self.limits.read_timeout,
            write=self.limits.write_timeout,
            pool=self.limits.pool_timeout,
        )
        last_error: ProviderError | None = None
        for attempt in range(self.limits.retries + 1):
            try:
                pins = await self._validated_pins()
                transport = self._transport_factory(pins, self._verify, 4)
                async with httpx.AsyncClient(
                    transport=transport,
                    timeout=timeout,
                    follow_redirects=False,
                    trust_env=False,
                    max_redirects=0,
                ) as client:
                    async with client.stream(
                        "GET", url, params=params, headers=headers
                    ) as response:
                        if response.status_code in {429, 500, 502, 503, 504}:
                            raise ProviderError(
                                "upstream_unavailable",
                                "Telemetry provider is temporarily unavailable",
                                retryable=True,
                            )
                        if response.status_code < 200 or response.status_code >= 300:
                            raise ProviderError(
                                "upstream_error",
                                f"Telemetry provider returned HTTP {response.status_code}",
                            )
                        if require_json_content_type:
                            content_type = response.headers.get("content-type", "")
                            if content_type.split(";", 1)[0].strip().lower() != "application/json":
                                raise ProviderError(
                                    "invalid_response", "Telemetry provider returned non-JSON data"
                                )
                        body = bytearray()
                        async for chunk in response.aiter_bytes():
                            body.extend(chunk)
                            if len(body) > self.limits.max_response_bytes:
                                raise ProviderError(
                                    "response_too_large",
                                    "Telemetry provider response exceeded limit",
                                )
                try:
                    decoded = httpx.Response(200, content=bytes(body)).json()
                except ValueError as exc:
                    raise ProviderError(
                        "invalid_response", "Telemetry provider returned invalid JSON"
                    ) from exc
                if not isinstance(decoded, dict) and not (
                    allow_array and isinstance(decoded, list)
                ):
                    raise ProviderError(
                        "invalid_response", "Telemetry provider returned an invalid document"
                    )
                return decoded
            except ProviderError as exc:
                last_error = exc
                if not exc.retryable or attempt >= self.limits.retries:
                    raise
            except (
                httpx.TimeoutException,
                httpx.NetworkError,
                httpcore.TimeoutException,
                httpcore.NetworkError,
            ) as exc:
                last_error = ProviderError(
                    "transport_error", "Telemetry provider request failed", retryable=True
                )
                if attempt >= self.limits.retries:
                    raise last_error from exc
            if attempt < self.limits.retries:
                await asyncio.sleep(0.05 * (2**attempt))
        assert last_error is not None
        raise last_error

    async def _post_json(
        self,
        path: str,
        payload: dict[str, object],
        *,
        headers: dict[str, str] | None = None,
        max_response_bytes: int = 1_000_000,
    ) -> dict[str, Any]:
        """Send bounded JSON to an already validated, deployment-owned endpoint."""
        if path.startswith("/") or ".." in path.split("/"):
            raise ProviderError("invalid_path", "Provider request path is invalid")
        if not 1 <= max_response_bytes <= 10_000_000:
            raise ValueError("response byte limit is invalid")
        try:
            request_body = httpx.Request("POST", "https://local.invalid", json=payload).content
        except (TypeError, ValueError) as exc:
            raise ProviderError("invalid_request", "Provider request is invalid") from exc
        if len(request_body) > max_response_bytes:
            raise ProviderError("request_too_large", "Provider request exceeded limit")
        components = [part for part in (self.service_path, path) if part]
        url = f"{self.base_url}/{'/'.join(components)}"
        timeout = httpx.Timeout(
            connect=self.limits.connect_timeout,
            read=self.limits.read_timeout,
            write=self.limits.write_timeout,
            pool=self.limits.pool_timeout,
        )
        last_error: ProviderError | None = None
        for attempt in range(self.limits.retries + 1):
            try:
                pins = await self._validated_pins()
                transport = self._transport_factory(pins, self._verify, 4)
                async with httpx.AsyncClient(
                    transport=transport,
                    timeout=timeout,
                    follow_redirects=False,
                    trust_env=False,
                    max_redirects=0,
                ) as client:
                    async with client.stream(
                        "POST",
                        url,
                        json=payload,
                        headers={"Content-Type": "application/json", **(headers or {})},
                    ) as response:
                        if response.status_code in {429, 500, 502, 503, 504}:
                            raise ProviderError(
                                "upstream_unavailable",
                                "Configured decision provider is temporarily unavailable",
                                retryable=True,
                            )
                        if response.status_code < 200 or response.status_code >= 300:
                            raise ProviderError(
                                "upstream_error",
                                "Configured decision provider returned "
                                f"HTTP {response.status_code}",
                            )
                        body = bytearray()
                        async for chunk in response.aiter_bytes():
                            body.extend(chunk)
                            if len(body) > max_response_bytes:
                                raise ProviderError(
                                    "response_too_large",
                                    "Configured decision provider response exceeded limit",
                                )
                try:
                    decoded = httpx.Response(200, content=bytes(body)).json()
                except ValueError as exc:
                    raise ProviderError(
                        "invalid_response", "Configured decision provider returned invalid JSON"
                    ) from exc
                if not isinstance(decoded, dict):
                    raise ProviderError(
                        "invalid_response", "Configured decision provider returned invalid data"
                    )
                return decoded
            except ProviderError as exc:
                last_error = exc
                if not exc.retryable or attempt >= self.limits.retries:
                    raise
            except (
                httpx.TimeoutException,
                httpx.NetworkError,
                httpcore.TimeoutException,
                httpcore.NetworkError,
            ) as exc:
                last_error = ProviderError(
                    "transport_error",
                    "Configured decision provider request failed",
                    retryable=True,
                )
                if attempt >= self.limits.retries:
                    raise last_error from exc
            if attempt < self.limits.retries:
                await asyncio.sleep(0.05 * (2**attempt))
        assert last_error is not None
        raise last_error
