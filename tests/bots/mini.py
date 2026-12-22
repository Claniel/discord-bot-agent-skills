"""A bot without any library, so that the unit tests can run the whole fake Discord with Python alone.

Talks the documented protocol: registers commands over HTTP, identifies on the gateway, answers interactions.
"""
import base64
import http.client
import json
import os
import socket
import struct
import sys
import time
from urllib.parse import urlsplit

API, GATEWAY = urlsplit(os.environ["FAKE_DISCORD_API"]), urlsplit(os.environ["FAKE_DISCORD_GATEWAY"])


def call(method, path, body=None):
    conn = http.client.HTTPConnection(API.hostname, API.port, timeout=10)
    conn.request(method, "/api/v10" + path, json.dumps(body) if body is not None else None,
                 {"Authorization": "Bot " + os.environ["DISCORD_TOKEN"], "Content-Type": "application/json"})
    answer = conn.getresponse()
    data = answer.read()
    print(method, path.split("/callback")[0], answer.status, flush=True)
    return answer.status, json.loads(data) if data else None


class Gateway:
    def __init__(self):
        self.sock = socket.create_connection((GATEWAY.hostname, GATEWAY.port))
        self.sock.sendall((f"GET /gateway?v=10 HTTP/1.1\r\nHost: x\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           f"Sec-WebSocket-Key: {base64.b64encode(b'0' * 16).decode()}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        self.file = self.sock.makefile("rb")
        assert b"101" in self.file.readline()
        while self.file.readline().strip():
            pass

    def send(self, data):
        raw = json.dumps(data).encode()
        half = len(raw) // 2
        # Two masked frames, to test fragments too.
        for first, part in ((0x01, raw[:half]), (0x80, raw[half:])):
            mask = os.urandom(4)
            size = bytes([0x80 | len(part)]) if len(part) < 126 else b"\xfe" + struct.pack("!H", len(part))
            self.sock.sendall(bytes([first]) + size + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(part)))

    def recv(self):
        first, size = self.file.read(2)
        size = struct.unpack("!H", self.file.read(2))[0] if size == 126 else struct.unpack("!Q", self.file.read(8))[0] if size == 127 else size
        data = self.file.read(size)
        if first & 15 == 8:
            sys.exit(f"closed with {struct.unpack('!H', data[:2])[0]}")
        return json.loads(data)


status, me = call("GET", "/users/@me")
if status == 401:
    sys.exit("401")
option = {"type": 3, "name": "text", "description": "t", "autocomplete": True}
call("PUT", f"/applications/{me['id']}/commands", [
    {"name": "go", "description": "Go"}, {"name": "slow", "description": "Slow"}, {"name": "echo", "description": "Echo", "options": [option]},
    {"name": "pick", "description": "Pick", "options": [{"type": 3, "name": "what", "description": "w", "choices": [
        {"name": "Red wine", "value": "r"}, {"name": "Red bull", "value": "b"}, {"name": "Tea with milk", "value": "t"}]}]},
    {"name": "secret", "description": "Secret", "default_member_permissions": "8"}, {"name": "form", "description": "Form"}])
gateway = Gateway()
assert gateway.recv()["op"] == 10
gateway.send({"op": 2, "d": {"token": "x", "intents": int(os.environ.get("INTENTS", "513")), "properties": {}}})
while True:
    event = gateway.recv()
    d = event["d"]
    if event["t"] == "MESSAGE_CREATE" and not d["author"].get("bot"):
        call("POST", f"/channels/{d['channel_id']}/messages", {"content": f"read: {d['content'] or 'nothing'}"})
    if event["t"] != "INTERACTION_CREATE":
        continue
    answer, data, hook = f"/interactions/{d['id']}/{d['token']}/callback", d["data"], f"/webhooks/{me['id']}/{d['token']}"
    row = {"type": 1, "components": [{"type": 2, "style": 1, "label": "More", "custom_id": "more"},
                                       {"type": 2, "style": 2, "label": "Broken", "custom_id": "ignored"}]}
    if d["type"] == 4:
        call("POST", answer, {"type": 8, "data": {"choices": [{"name": data["options"][0]["value"] + "!", "value": "x"}]}})
    elif d["type"] == 3 and data["custom_id"] == "ignored":
        print("no answer to this click", flush=True)
    elif d["type"] == 3:
        call("POST", answer, {"type": 7, "data": {"content": "clicked"}})
    elif d["type"] == 5:
        call("POST", answer, {"type": 4, "data": {"content": "got " + data["components"][0]["component"]["value"], "flags": 64}})
    elif data["name"] == "go":
        call("POST", answer, {"type": 4, "data": {"content": "gone", "components": [row]}})
        call("POST", answer, {"type": 4, "data": {"content": "again"}})
        call("POST", hook, {"content": "x" * 2001})
    elif data["name"] == "slow":
        time.sleep(3.2)
        call("POST", answer, {"type": 4, "data": {"content": "late"}})
    elif data["name"] == "form":
        call("POST", answer, {"type": 9, "data": {"custom_id": "f", "title": "Form", "components": [
            {"type": 18, "label": "Name", "component": {"type": 4, "custom_id": "name", "style": 1, "min_length": 2}}]}})
    else:
        call("POST", answer, {"type": 5})
        call("PATCH", hook + "/messages/@original", {"content": f"echo {data['options'][0]['value']}"})
