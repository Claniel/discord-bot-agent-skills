"""Loaded by Python at startup, because the runner puts this folder on PYTHONPATH.

Points discord.py at the fake Discord and blocks the real one, so the bot under
test needs no change and a real token can never leave this computer.
Does nothing when FAKE_DISCORD_API is not set.
"""
import importlib.util
import os
import socket
import sys

API, GATEWAY = os.environ.get("FAKE_DISCORD_API"), os.environ.get("FAKE_DISCORD_GATEWAY")
REAL = ("discord.com", "discord.gg", "discord.media", "discordapp.com", "discordapp.net")


def patch_http(module):
    module.Route.BASE = f"{API}/v{module.INTERNAL_API_VERSION}"


def patch_gateway(module):
    module.DiscordWebSocket.DEFAULT_GATEWAY = module.yarl.URL(GATEWAY)


def patch_resolver(module):
    # With aiodns installed, aiohttp asks the name server itself. Python's own lookup goes through the guard below.
    module.DefaultResolver = module.ThreadedResolver


class Finder:
    """Import hook: let Python load a module, then patch it."""

    patches = {"discord.http": patch_http, "discord.gateway": patch_gateway, "aiohttp.resolver": patch_resolver}

    def find_spec(self, name, path=None, target=None):
        patch = self.patches.pop(name, None)
        if not patch:
            return None
        spec = importlib.util.find_spec(name)
        run = spec.loader.exec_module

        def exec_module(module):
            run(module)
            patch(module)

        spec.loader.exec_module = exec_module
        return spec


def guard(real):
    def getaddrinfo(host, *args, **kwargs):
        name = host.decode() if isinstance(host, bytes) else str(host or "")
        if ("." + name.rstrip(".").lower()).endswith(tuple("." + domain for domain in REAL)):
            raise socket.gaierror(socket.EAI_NONAME, f"fake Discord: blocked a connection to the real {name}")
        return real(host, *args, **kwargs)
    return getaddrinfo


if API:
    sys.meta_path.insert(0, Finder())
    socket.getaddrinfo = guard(socket.getaddrinfo)
