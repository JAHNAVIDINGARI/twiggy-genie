import asyncio
from uuid import UUID

import httpx2
import pytest
from fastapi.responses import StreamingResponse

from app.logging import request_id_var
from app.middleware import sanitize_path


def test_request_id_is_generated(client):
    first = client.get("/health/live").headers["X-Request-ID"]
    second = client.get("/health/live").headers["X-Request-ID"]
    assert UUID(first) != UUID(second)


def test_valid_request_id_is_kept(client):
    response = client.get("/health/live", headers={"X-Request-ID": "trace-12345"})
    assert response.headers["X-Request-ID"] == "trace-12345"


@pytest.mark.parametrize("bad_id", ["", "short", "x" * 65, "has spaces in it", 'quote"attack'])
def test_invalid_request_id_is_replaced(client, bad_id):
    response = client.get("/health/live", headers={"X-Request-ID": bad_id})
    assert UUID(response.headers["X-Request-ID"])


def test_concurrent_requests_keep_their_own_ids(app):
    count = 20
    arrived = 0
    everyone_arrived = asyncio.Event()

    @app.get("/test/context")
    async def context():
        nonlocal arrived
        before = request_id_var.get()
        arrived += 1
        if arrived == count:
            everyone_arrived.set()
        await everyone_arrived.wait()  # Guarantees that all requests overlap.
        return [before, request_id_var.get()]

    async def run():
        transport = httpx2.ASGITransport(app=app)
        async with httpx2.AsyncClient(transport=transport, base_url="http://test") as client:
            ids = [f"request-{number:04}" for number in range(count)]
            calls = [client.get("/test/context", headers={"X-Request-ID": i}) for i in ids]
            responses = await asyncio.wait_for(asyncio.gather(*calls), timeout=10)
        assert [r.json() for r in responses] == [[i, i] for i in ids]
        assert [r.headers["X-Request-ID"] for r in responses] == ids
        assert request_id_var.get() is None

    asyncio.run(run())


def call_directly(app, path, send):
    """Call the ASGI app without a client, to observe each message as it is sent."""
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [],
        "client": ("127.0.0.1", 1),
        "server": ("test", 80),
    }

    async def receive():
        await asyncio.Event().wait()  # The client stays connected.

    async def run():
        try:
            await asyncio.wait_for(app(scope, receive, send), timeout=5)
        finally:
            assert request_id_var.get() is None

    return run()


def test_streaming_is_not_buffered(app):
    async def run():
        first_chunk_sent = asyncio.Event()
        chunks, ids = [], []

        async def events():
            ids.append(request_id_var.get())
            yield b"data: one\n\n"
            # If middleware held back the first chunk, this would time out.
            await first_chunk_sent.wait()
            ids.append(request_id_var.get())
            yield b"data: two\n\n"

        @app.get("/test/stream")
        async def stream():
            return StreamingResponse(events(), media_type="text/event-stream")

        async def send(message):
            if message.get("body"):
                chunks.append(message["body"])
                first_chunk_sent.set()

        await call_directly(app, "/test/stream", send)
        assert chunks == [b"data: one\n\n", b"data: two\n\n"]
        assert ids[0] is not None
        assert ids[0] == ids[1]

    asyncio.run(run())


def test_failure_during_a_stream_closes_it(app, read_logs):
    async def run():
        messages = []

        async def broken():
            yield b"partial"
            raise RuntimeError("stream failed")

        @app.get("/test/broken-stream")
        async def stream():
            return StreamingResponse(broken())

        async def send(message):
            messages.append(message)

        with pytest.raises(RuntimeError):
            await call_directly(app, "/test/broken-stream", send)
        assert [m["type"] for m in messages].count("http.response.start") == 1

    asyncio.run(run())
    events = [line["event"] for line in read_logs()]
    assert "unexpected_error" in events
    assert "request_aborted" in events


def test_request_log_fields(client, read_logs):
    response = client.get(
        "/health/live?token=do-not-leak",
        headers={"Authorization": "Bearer do-not-leak", "Cookie": "session=do-not-leak"},
    )
    logs = read_logs()
    log = next(line for line in logs if line["event"] == "request_completed")
    assert log.pop("timestamp").endswith("+00:00")
    assert log.pop("duration_ms") >= 0
    assert log == {
        "level": "INFO",
        "event": "request_completed",
        "logger": "app.middleware",
        "service": "Twiggy Genie API",
        "environment": "test",
        "request_id": response.headers["X-Request-ID"],
        "method": "GET",
        "path": "/health/live",
        "status_code": 200,
    }
    assert "do-not-leak" not in str(logs)


def test_logged_path_cannot_forge_log_lines():
    assert sanitize_path("/a\nERROR fake") == "/a%0AERROR%20fake"
    assert len(sanitize_path("/" + "\n" * 1000)) == 256
