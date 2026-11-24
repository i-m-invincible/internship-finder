from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_BODY_BYTES = 1024 * 1024


class BodyLimit:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST":
            await self.app(scope, receive, send)
            return

        too_large = JSONResponse(
            {"detail": "Request body is too large"}, status_code=413
        )
        declared = Headers(scope=scope).get("content-length", "").lstrip("0")
        if (
            declared.isascii()
            and declared.isdecimal()
            and (len(declared) > 7 or int(declared) > MAX_BODY_BYTES)
        ):
            await too_large(scope, receive, send)
            return
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > MAX_BODY_BYTES:
                await too_large(scope, receive, send)
                return
            body.extend(chunk)
            if not message.get("more_body", False):
                break

        delivered = False

        async def buffered_receive() -> Message:
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            payload = bytes(body)
            body.clear()
            return {"type": "http.request", "body": payload, "more_body": False}

        await self.app(scope, buffered_receive, send)
