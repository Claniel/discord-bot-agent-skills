"""Tries to reach the real Discord with aiohttp. Under the fake this has to fail before anything leaves the computer."""
import asyncio

import aiohttp


async def main():
    async with aiohttp.ClientSession() as session:
        try:
            await session.get("https://discord.com/api/v10/gateway")
        except aiohttp.ClientConnectorError as error:
            assert "fake Discord: blocked" in str(error), error
            print("blocked:", error)
        else:
            raise SystemExit("reached the real Discord")

asyncio.run(main())
