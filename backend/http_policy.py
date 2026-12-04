"""Apply the DV-103 browser policy and map safe application errors to HTTP."""

import ipaddress
import re

from fastapi import HTTPException
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.formparsers import MultiPartException
from starlette.requests import Request
from starlette.responses import JSONResponse

from . import security
from .config import Configuration
from .errors import (
    ApplicationError, AssistantNotConfigured, ImportCancelled, ImportJobBusy, ImportJobConflict,
    ImportJobNotFound, ImportRejected, ObjectNotFound,
    ProjectNotFound, ProviderFailed, UploadTooLarge,
)

REQUEST_LIMIT_DETAIL = "Request exceeds the body byte limit."


class LocalRequests:
    def __init__(self, app, config: Configuration):
        self.app = app
        self.config = config
        self.active = 0

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        hosts = headers.getlist("host")
        authority = security.local_authority(hosts[0]) if len(hosts) == 1 else None
        if authority is None:
            await JSONResponse({"detail": "Only local Datavion hosts are accepted."}, 400)(scope, receive, send)
            return
        # Host is caller-controlled; also verify the ASGI socket peer. This
        # blocks a direct public bind with a spoofed localhost Host header.
        # "testclient" is the in-process Starlette synthetic transport only.
        peer = scope.get("client")
        peer_host = peer[0] if peer else None
        try:
            peer_is_local = peer_host == "testclient" or (
                isinstance(peer_host, str) and
                ipaddress.ip_address(peer_host).is_loopback
            )
        except ValueError:
            peer_is_local = False
        if not peer_is_local:
            await JSONResponse(
                {"detail": "Only local connections are accepted."}, 403
            )(scope, receive, send)
            return
        origins = headers.getlist("origin")
        if (len(origins) > 1 or (origins and not security.local_origin(origins[0], authority, scope["scheme"]))
                or headers.get("sec-fetch-site") == "cross-site"):
            await JSONResponse({"detail": "Cross-origin requests are not allowed."}, 403)(scope, receive, send)
            return

        upload = scope["path"] == "/api/import"
        max_body = self.config.limits.upload_bytes + (64 << 10) if upload else 64 << 10
        lengths = headers.getlist("content-length")
        if (len(lengths) > 1 or (lengths and
                (len(lengths[0]) > 16 or not re.fullmatch(r"[0-9]+", lengths[0])))):
            await JSONResponse({"detail": "Invalid content length."}, 400)(scope, receive, send)
            return
        if lengths and int(lengths[0]) > max_body:
            await JSONResponse({"detail": REQUEST_LIMIT_DETAIL}, 413)(scope, receive, send)
            return
        received = 0

        async def bounded_receive():
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > max_body:
                if upload and headers.get('content-type', '').lower().startswith('multipart/form-data'):
                    raise MultiPartException(REQUEST_LIMIT_DETAIL)
                raise HTTPException(413, REQUEST_LIMIT_DETAIL)
            return message

        expensive = scope['method'] == 'POST' and (upload or scope['path'] in {'/api/connect', '/api/sample'}
                                                       or scope['path'].endswith('/ask'))
        if expensive and self.active >= 2:
            await JSONResponse({'detail': 'Datavion is processing other requests. Try again.'}, 503)(scope, receive, send)
            return
        if expensive:
            self.active += 1
        try:
            await self.app(scope, bounded_receive, send)
        finally:
            if expensive:
                self.active -= 1


async def http_error(request: Request, error: StarletteHTTPException):
    if error.status_code == 400 and error.detail == REQUEST_LIMIT_DETAIL:
        return JSONResponse({"detail": REQUEST_LIMIT_DETAIL}, status_code=413)
    return await http_exception_handler(request, error)


async def validation_error(request: Request, error: RequestValidationError):
    return JSONResponse({"detail": [
        {"loc": item["loc"], "msg": item["msg"], "type": item["type"]}
        for item in error.errors()
    ]}, status_code=422)


def application_error(request: Request, error: ApplicationError) -> JSONResponse:
    statuses = (
        (ProjectNotFound, 404), (ObjectNotFound, 404), (ImportRejected, 422),
        (ImportJobNotFound, 404), (ImportJobConflict, 409), (ImportCancelled, 409), (ImportJobBusy, 503),
        (UploadTooLarge, 413), (AssistantNotConfigured, 400), (ProviderFailed, 502),
    )
    for error_type, status in statuses:
        if isinstance(error, error_type):
            return JSONResponse({"detail": str(error)}, status_code=status)
    return JSONResponse({"detail": "Request could not be completed."}, status_code=500)
