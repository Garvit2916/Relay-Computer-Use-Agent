import asyncio
import time
from dataclasses import dataclass
from pathlib import Path

from playwright.async_api import Error

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = (ROOT / "web" / "ground.js").read_text(encoding="utf-8")
SIZE = {"width": 960, "height": 600}


@dataclass
class Frame:
    jpeg: str
    targets: list
    when: float
    serial: int


class Screen:
    def __init__(self, page, cdp):
        self.page, self.cdp = page, cdp
        self.latest = None
        self.captures = self.changes = 0
        self.ready = asyncio.Event()

    @classmethod
    async def open(cls, browser, url=None):
        context = await browser.new_context(
            viewport=SIZE, accept_downloads=False, service_workers="block"
        )
        page = await context.new_page()
        if url:
            await page.goto(url)
        else:
            await page.goto((ROOT / "web" / "trip.html").as_uri())
        return cls(page, await context.new_cdp_session(page))

    async def capture(self):
        # One outstanding capture. Never enqueue screenshots behind inference.
        before = await self.page.evaluate(SCRIPT)
        jpeg = (
            await self.cdp.send(
                "Page.captureScreenshot",
                {
                    "format": "jpeg",
                    "quality": 85,
                    "clip": dict(x=0, y=0, scale=1, **SIZE),
                    "captureBeyondViewport": False,
                },
            )
        )["data"]
        after = await self.page.evaluate(SCRIPT)
        self.captures += 1
        if before != after:
            return None
        if not self.latest or jpeg != self.latest.jpeg or after != self.latest.targets:
            self.changes += 1
        self.latest = Frame(jpeg, after, time.perf_counter(), self.changes)
        self.ready.set()
        return self.latest

    async def next_frame(self, timeout=1.5):
        # One observer publishes complete, internally consistent snapshots.
        # Clearing before waiting is atomic with respect to that asyncio task.
        self.ready.clear()
        await asyncio.wait_for(self.ready.wait(), timeout)
        return self.latest

    async def observe(self, fps=30):
        while True:
            start = time.perf_counter()
            try:
                await self.capture()
            except Error:
                if self.page.is_closed():
                    return
                # Navigation can invalidate a document between the two snapshots.
                await asyncio.sleep(0.1)
            await asyncio.sleep(max(0, 1 / fps - (time.perf_counter() - start)))

    async def act(self, target, value):
        return await self.page.evaluate(SCRIPT, {"target": target, "value": value})
