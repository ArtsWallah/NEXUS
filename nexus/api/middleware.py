"""Restrict local HTTP requests and log only nonsensitive request metadata."""
import re
from ipaddress import ip_address
from time import perf_counter
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .exceptions import LOGGER, error_response

_LOCAL_HOST = re.compile(r"(localhost|127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?", re.I)
_HTTP_METHODS = frozenset({"GET", "HEAD", "POST", "DELETE", "PUT", "PATCH", "OPTIONS"})


def _loopback(scope: Scope) -> bool:
    peer = scope.get("client")
    if not peer:
        return False
    try:
        address = ip_address(peer[0])
        return (getattr(address, "ipv4_mapped", None) or address).is_loopback
    except ValueError:
        return False


class LocalRequests:
    """Assign request IDs, reject foreign origins, and bound request bodies."""

    def __init__(self, app: ASGIApp, *, max_body_bytes: int) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = perf_counter()
        request_id = uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        request = Headers(scope=scope)
        host = request.get("host", "")
        method = scope.get("method", "")
        status = 500
        response_started = False

        async def send_response(message: Message) -> None:
            nonlocal status, response_started
            if message["type"] == "http.response.start":
                status = message["status"]
                response_started = True
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
                headers["Cache-Control"] = "no-store"
            await send(message)

        async def deny(code: int, name: str, description: str) -> None:
            response = error_response(request_id, code, name, description)
            await response(scope, receive, send_response)

        try:
            if not _loopback(scope):
                await deny(400, "invalid_peer", "Only loopback clients are accepted.")
                return
            if len(request.getlist("host")) != 1 or not _LOCAL_HOST.fullmatch(host):
                await deny(400, "invalid_host", "Use a loopback host.")
                return
            origin = request.get("origin")
            if (request.get("sec-fetch-site") == "cross-site"
                    or len(request.getlist("origin")) > 1
                    or (origin is not None and origin.casefold() != f"{scope['scheme']}://{host}".casefold())):
                await deny(400, "cross_origin", "Cross-origin requests are disabled.")
                return
            if method in {"POST", "PUT", "PATCH"}:
                length = request.get("content-length")
                if length is not None:
                    if not length.isascii() or not length.isdigit() or len(length) > 10:
                        await deny(400, "invalid_body_length", "Invalid request body length.")
                        return
                    if int(length) > self.max_body_bytes:
                        await deny(413, "request_limit", "Request body exceeds the server limit.")
                        return
                body = bytearray()
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        status = 499
                        return
                    chunk = message.get("body", b"")
                    if len(body) + len(chunk) > self.max_body_bytes:
                        await deny(413, "request_limit", "Request body exceeds the server limit.")
                        return
                    body.extend(chunk)
                    if not message.get("more_body", False):
                        break
                delivered = False

                async def replay() -> Message:
                    nonlocal delivered
                    if delivered:
                        return await receive()
                    delivered = True
                    return {"type": "http.request", "body": bytes(body), "more_body": False}

                await self.app(scope, replay, send_response)
            else:
                await self.app(scope, receive, send_response)
        except Exception as error:
            if response_started:
                raise
            LOGGER.error("Unhandled error request_id=%s kind=%s", request_id, type(error).__name__)
            await deny(500, "internal_error", "The server could not complete the request.")
        finally:
            LOGGER.info("request_id=%s method=%s status=%d duration_ms=%.2f",
                        request_id, method if method in _HTTP_METHODS else "OTHER",
                        status, (perf_counter() - started) * 1000)
