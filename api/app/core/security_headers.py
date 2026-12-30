"""HTTP security headers on every response of the API (EM-008).

A pure ASGI middleware, added last in app/main.py so it is the outermost one: the
headers are also on errors, 500s from LoggingMiddleware and CORS preflights.
The web app gets the same headers from vercel.json (plus a Report-Only CSP).

No Content-Security-Policy here: the API answers JSON, and a strict policy would
break the interactive docs (/api/docs loads Swagger UI from a CDN) in development.
"""
from starlette.types import ASGIApp, Message, Receive, Scope, Send

SECURITY_HEADERS = {
    # HTTPS only for two years, subdomains included. Ignored by browsers over plain HTTP.
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Frame-Options": "DENY",
    # No camera, microphone, location, payment, USB or ad topics. Fullscreen (award
    # ceremony) and clipboard stay allowed for the site itself.
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=(), browsing-topics=()",
}

_RAW_HEADERS = [(name.lower().encode("latin-1"), value.encode("latin-1")) for name, value in SECURITY_HEADERS.items()]


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                present = {name for name, _ in message.get("headers", [])}
                message["headers"] = list(message.get("headers", [])) + [
                    header for header in _RAW_HEADERS if header[0] not in present
                ]
            await send(message)

        await self.app(scope, receive, send_with_headers)
