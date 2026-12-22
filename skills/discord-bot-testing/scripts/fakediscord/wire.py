"""HTTP/1.1 and WebSocket on one local port, standard library only.

Just enough of both protocols for the HTTP clients inside discord.js (undici)
and discord.py (aiohttp). Not a web server for anything else.
"""
import asyncio
import base64
import hashlib
import json
import struct
from urllib.parse import parse_qs, unquote, urlsplit

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
REASONS = {200: "OK", 201: "Created", 204: "No Content", 400: "Bad Request", 401: "Unauthorized", 403: "Forbidden",
           404: "Not Found", 405: "Method Not Allowed", 429: "Too Many Requests", 500: "Internal Server Error"}


class Request:
    def __init__(self, method, target, headers, body):
        parts = urlsplit(target)
        self.method, self.path = method, unquote(parts.path)
        self.query = {k: v[-1] for k, v in parse_qs(parts.query).items()}
        self.headers, self.body = headers, body
        self.files = []

    def json(self):
        """Body as JSON. For multipart bodies the payload_json part, the uploads go to self.files."""
        kind = self.headers.get("content-type", "")
        if kind.startswith("multipart/form-data"):
            boundary = kind.split("boundary=", 1)[1].split(";")[0].strip('"').encode()
            data = {}
            for part in self.body.split(b"--" + boundary)[1:-1]:
                head, _, content = part.partition(b"\r\n\r\n")
                content = content[:-2] if content.endswith(b"\r\n") else content
                fields = {}
                for item in head.decode("utf-8", "replace").replace("\r\n", ";").split(";"):
                    key, sep, value = item.strip().partition("=")
                    if sep:
                        fields[key] = value.strip('"')
                if fields.get("name") == "payload_json":
                    data = json.loads(content)
                elif "filename" in fields:
                    self.files.append({"filename": fields["filename"], "size": len(content), "content": content})
            return data
        return json.loads(self.body) if self.body.strip() else {}


async def read_request(reader):
    line = await reader.readline()
    if not line.strip():
        return None
    method, target, _version = line.decode("latin-1").split()
    headers = {}
    while True:
        line = await reader.readline()
        if line in (b"\r\n", b"\n", b""):
            break
        key, _, value = line.decode("latin-1").partition(":")
        headers[key.strip().lower()] = value.strip()
    body = b""
    if headers.get("transfer-encoding", "").lower() == "chunked":
        while True:
            size = int((await reader.readline()).split(b";")[0], 16)
            body += await reader.readexactly(size)
            await reader.readline()
            if not size:
                break
    elif headers.get("content-length"):
        body = await reader.readexactly(int(headers["content-length"]))
    return Request(method, target, headers, body)


class WebSocket:
    """Server side of one connection. recv() returns str, bytes, or None after the close."""

    def __init__(self, reader, writer):
        self.reader, self.writer = reader, writer
        self.closed = False
        self.close_code = None

    def _frame(self, opcode, data):
        size = len(data)
        if size < 126:
            head = struct.pack("!BB", 0x80 | opcode, size)
        elif size < 65536:
            head = struct.pack("!BBH", 0x80 | opcode, 126, size)
        else:
            head = struct.pack("!BBQ", 0x80 | opcode, 127, size)
        self.writer.write(head + data)

    async def send(self, data):
        if self.closed:
            return
        self._frame(1 if isinstance(data, str) else 2, data.encode() if isinstance(data, str) else data)
        await self._drain()

    async def close(self, code=1000, reason=""):
        if not self.closed:
            self.closed = True
            self.close_code = code
            self._frame(8, struct.pack("!H", code) + reason.encode())
            await self._drain()

    async def _drain(self):
        try:
            await self.writer.drain()
        except ConnectionError:
            self.closed = True

    async def recv(self):
        message, kind = b"", None
        while True:
            try:
                first, second = await self.reader.readexactly(2)
                size = second & 0x7F
                if size == 126:
                    size = struct.unpack("!H", await self.reader.readexactly(2))[0]
                elif size == 127:
                    size = struct.unpack("!Q", await self.reader.readexactly(8))[0]
                mask = await self.reader.readexactly(4) if second & 0x80 else b"\0\0\0\0"
                data = await self.reader.readexactly(size)
            except (asyncio.IncompleteReadError, ConnectionError):
                self.closed = True
                return None
            data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            opcode = first & 0x0F
            if opcode == 8:
                code = struct.unpack("!H", data[:2])[0] if len(data) >= 2 else 1005
                await self.close(code if code != 1005 else 1000)
                self.close_code = code
                return None
            if opcode == 9:
                self._frame(10, data)
                await self._drain()
                continue
            if opcode == 10:
                continue
            kind = opcode or kind
            message += data
            if first & 0x80:
                return message.decode("utf-8", "replace") if kind == 1 else message


async def start_server(on_request, on_websocket, host="127.0.0.1", port=0):
    """Start listening. on_request(Request) returns (status, body object or None, extra headers)."""

    async def client(reader, writer):
        try:
            while True:
                req = await read_request(reader)
                if req is None:
                    break
                if req.headers.get("upgrade", "").lower() == "websocket":
                    key = req.headers["sec-websocket-key"] + GUID
                    accept = base64.b64encode(hashlib.sha1(key.encode()).digest()).decode()
                    writer.write(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                                  f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode())
                    await writer.drain()
                    await on_websocket(WebSocket(reader, writer), req)
                    break
                status, body, extra = await on_request(req)
                data = b"" if body is None else json.dumps(body).encode()
                head = [f"HTTP/1.1 {status} {REASONS.get(status, 'Status')}", f"Content-Length: {len(data)}"]
                if data:
                    head.append("Content-Type: application/json")
                head += [f"{k}: {v}" for k, v in extra.items()]
                writer.write(("\r\n".join(head) + "\r\n\r\n").encode() + data)
                await writer.drain()
                if req.headers.get("connection", "").lower() == "close":
                    break
        except (ConnectionError, asyncio.IncompleteReadError, asyncio.CancelledError):
            pass
        finally:
            writer.close()

    return await asyncio.start_server(client, host, port, limit=2 ** 20)
