"""Relay local desktop console. No web server and no default microphone access."""

import argparse
import asyncio
import time
from collections import deque
from contextlib import suppress
from pathlib import Path
from urllib.parse import urlparse

from playwright.async_api import Error, async_playwright

from relay.browser import ROOT, Screen
from relay.engine import Agent
from relay.planner import Planner
from relay.speech import load_model, microphone, replay


class Console:
    def __init__(self, agent, page, options):
        self.agent, self.page, self.options = agent, page, options
        agent.log = self.log
        self.events = deque(maxlen=12)
        self.mic = self.demo = self.model = None
        self.scenario = ""
        self.voice_ms = None
        self.last = None
        self.rate = 0
        self.prev = (time.perf_counter(), agent.screen.captures)

    def log(self, kind, msg, ms=None):
        if kind == "acted":
            self.voice_ms = None
        self.events.append((kind, msg, ms, time.strftime("%H:%M:%S")))

    async def refresh(self):
        s = self.agent.screen
        frame = s.latest
        now = time.perf_counter()
        if now - self.prev[0] >= 1:
            self.rate = round((s.captures - self.prev[1]) / (now - self.prev[0]))
            self.prev = (now, s.captures)
        data = dict(
            rate=self.rate,
            events=list(self.events),
            scenario=self.scenario,
            calls=self.agent.planner.calls,
            external=bool(self.options.url),
            model=(self.options.model or "Exact labels") + "  /  Vosk offline",
            mic=bool(self.mic),
            demo=bool(self.demo),
            voice=self.voice_ms,
        )
        self.events.clear()
        if frame and self.last != frame.serial:
            data["jpeg"] = frame.jpeg
            self.last = frame.serial
        await self.page.evaluate("update", data)

    async def get_voice(self):
        if self.model is None:
            self.log("voice", "Loading English model")
            self.model = await asyncio.to_thread(load_model)
        return self.model

    async def listen(self):
        try:
            await microphone(self.agent, await self.get_voice(), self.options.free_speech)
        except Exception as error:
            self.log("error", str(error))
        finally:
            self.mic = None

    async def walkthrough(self):
        try:
            self.scenario = "Starting a fresh trip"
            await self.agent.screen.page.evaluate("() => {bookmarks.clear();choose(1)}")
            await asyncio.sleep(1.2)
            sample = self.options.samples / "3_jackson_0.wav"
            if sample.exists():
                model = await self.get_voice()
                self.scenario = "Voice replay  /  “three”"
                self.log("voice replay", "Recorded speech · FSDD")
                result = await replay(self.agent, model, sample)
                if result["status"] != "acted" or result["target"] != "Day 3":
                    raise RuntimeError("Voice did not select Day 3")
                self.voice_ms = result["from_end_ms"]
            else:
                self.scenario = "Text  /  Click day three"
                await self.agent.hear("Click day three")
            await asyncio.sleep(2.4)
            for cmd in ("Save tea ceremony", "Open saved"):
                self.scenario = "Text  /  " + cmd
                await self.agent.hear(cmd)
                await asyncio.sleep(1.9)
            self.scenario = "Partial  /  Click day two"
            self.agent.hear("Click day two", False)
            await asyncio.sleep(1.25)
            self.scenario = "Correction  /  Click day four"
            await self.agent.hear("Click day four")
            await asyncio.sleep(2.1)
            self.scenario = "Text  /  Type park in search"
            await self.agent.hear("Type park in search")
            await asyncio.sleep(2.0)
            self.scenario = "Demo complete"
            self.log("ready", "Try another command")
        except Exception as error:
            self.log("error", str(error))
        finally:
            self.demo = None

    async def stop(self):
        for task in (self.mic, self.demo):
            if task:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
        self.mic = self.demo = None
        self.scenario = ""
        self.agent.cancel()

    async def send(self, kind, text):
        if kind == "stop":
            await self.stop()
            self.log("stopped", "Mic off · pending work cancelled")
        elif kind == "demo" and not self.options.url:
            await self.stop()
            self.demo = asyncio.create_task(self.walkthrough())
        elif kind == "mic":
            active = bool(self.mic)
            await self.stop()
            if not active:
                self.mic = asyncio.create_task(self.listen())
        elif kind == "cmd":
            if self.demo:
                await self.stop()
            self.scenario = ""
            self.agent.hear(text)

    async def run(self):
        await self.page.expose_function("send", self.send)
        await self.page.goto((ROOT / "web" / "console.html").as_uri())
        self.log("ready", "Watching browser viewport")
        try:
            while not self.page.is_closed():
                await self.refresh()
                await asyncio.sleep(0.05)
        except Error:
            if not self.page.is_closed():
                raise
        finally:
            await self.stop()


async def main(args):
    planner = Planner(args.model)
    async with async_playwright() as p:
        target = await p.chromium.launch(channel=args.channel)
        screen = await Screen.open(target, args.url)
        if args.model:
            print("Warming up local vision model...")
            planner.http.timeout = 180
            await planner.choose(await screen.capture(), "Day 2", False)
            planner.http.timeout = 45
        chrome = await p.chromium.launch(
            channel=args.channel, headless=False, args=["--window-size=1400,990"]
        )
        ui = await chrome.new_page(no_viewport=True)
        try:
            async with Agent(screen, planner) as agent:
                await Console(agent, ui, args).run()
        finally:
            await planner.close()
            await chrome.close()
            await target.close()


def options(argv=None):
    cli = argparse.ArgumentParser()
    cli.add_argument("--model", help="Use local Ollama vision, e.g. qwen3.5:4b")
    cli.add_argument("--samples", type=Path, default=ROOT / "samples")
    cli.add_argument("--channel", default="chrome")
    cli.add_argument(
        "--free-speech", action="store_true", help="Open dictation instead of demo grammar"
    )
    cli.add_argument("--url", help="Trusted local test app, e.g. http://localhost:3000/")
    args = cli.parse_args(argv)
    if args.url:
        url = urlparse(args.url)
        if url.scheme not in ("http", "https") or url.hostname not in (
            "localhost",
            "127.0.0.1",
            "::1",
        ):
            cli.error("Use a trusted localhost HTTP app")
    return args


if __name__ == "__main__":
    asyncio.run(main(options()))
