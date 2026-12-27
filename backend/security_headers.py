"""Security headers for HTTP responses, including streaming and error responses."""
from fastapi import FastAPI
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send


# The production Vite build serves scripts and bundled CSS from this origin.
# index.html loads Fontshare and Google Fonts CSS. Their font files are served
# from cdn.fontshare.com and fonts.gstatic.com. SVG icons and CSS grain use data:.
CSP = "; ".join((
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' https://api.fontshare.com https://fonts.googleapis.com",
    "font-src 'self' https://cdn.fontshare.com https://fonts.gstatic.com",
    "img-src 'self' data:",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "frame-ancestors 'self'",
    "form-action 'self'",
))

HEADERS = {
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "X-Frame-Options": "SAMEORIGIN",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
    # TODO: Move to Content-Security-Policy (enforcing) only after confirming
    # in the browser console that no legitimate resources are being blocked.
    "Content-Security-Policy-Report-Only": CSP,
}


class SecurityHeadersMiddleware:
    """Add headers at response start without buffering SSE or static files."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in HEADERS.items():
                    headers[name] = value
            await send(message)

        await self.app(scope, receive, send_with_headers)


class SecuredFastAPI(FastAPI):
    """Wrap the full stack so even responses generated for unhandled 500s get headers."""

    def build_middleware_stack(self) -> ASGIApp:
        return SecurityHeadersMiddleware(super().build_middleware_stack())