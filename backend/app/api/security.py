"""Protection for a server that only this computer should use.

- Only local host names are accepted, so a web page can't reach the server by pointing
  its own domain at 127.0.0.1 (DNS rebinding) and read interviews.
- Requests that change something must carry a custom header. Browsers don't let other
  sites send custom headers without permission (which this server never gives), so a
  web page can't start interviews or upload files here.
"""

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

LOCAL_HOSTS = ["127.0.0.1", "localhost", "[::1]"]
CLIENT_HEADER = "x-mock-interviewer"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def allowed_hosts(configured_host: str) -> list[str]:
    hosts = list(LOCAL_HOSTS)
    if configured_host not in {"0.0.0.0", "::", ""} and configured_host not in hosts:
        hosts.append(configured_host)  # e.g. a name the owner set in HOST
    return hosts


class RequireClientHeader(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if (
            request.url.path.startswith("/api/")
            and request.method not in SAFE_METHODS
            and request.headers.get(CLIENT_HEADER) != "1"
        ):
            return JSONResponse(
                {"detail": f"Requests must come from the app (missing {CLIENT_HEADER} header)"},
                status_code=403,
            )
        return await call_next(request)
