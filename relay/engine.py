"""Event driven speculative inference with an explicit final-intent barrier."""

import asyncio
import time
from contextlib import suppress
from dataclasses import dataclass, field

from .planner import parse


@dataclass
class Intent:
    text: str
    result: asyncio.Future
    confirmed: asyncio.Event = field(default_factory=asyncio.Event)
    start: float = 0


class Agent:
    def __init__(self, screen, planner, parallel=True, log=lambda *args: None):
        self.screen, self.planner, self.parallel, self.log = screen, planner, parallel, log
        self.intent = None
        self.wake = asyncio.Event()
        self.actions = asyncio.Queue(maxsize=1)
        self.tasks = []
        self.job = None
        self.rejected = 0

    async def __aenter__(self):
        if self.parallel:
            self.tasks.append(asyncio.create_task(self.screen.observe()))
            await asyncio.wait_for(self.screen.ready.wait(), 8)
        self.tasks += [asyncio.create_task(self.infer()), asyncio.create_task(self.execute())]
        return self

    async def __aexit__(self, *exc):
        self.cancel()
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)

    def finish(self, it, status, name=""):
        if not it or it.result.done():
            return
        ms = round(1000 * (time.perf_counter() - it.start), 2) if it.start else None
        it.result.set_result(dict(status=status, target=name, ms=ms))
        self.log(status, name, ms)
        if self.intent is it:
            self.intent = None

    def cancel(self):
        self.finish(self.intent, "superseded")
        # A UI task can itself be cancelled while it awaits the result Future.
        self.intent = None
        if self.job and not self.job.done():
            self.job.cancel()
        if not self.actions.empty():
            self.actions.get_nowait()

    def hear(self, text, final=True):
        text = " ".join(text.split())[:200]
        if not text or text.lower() in {"stop", "cancel", "never mind", "nevermind"}:
            self.cancel()
            return
        it = self.intent
        if not it or it.text != text:
            self.cancel()
            it = self.intent = Intent(text, asyncio.get_running_loop().create_future())
            self.log("final" if final else "partial", text, None)
            if final or self.parallel:
                self.wake.set()
        if final and not it.confirmed.is_set():
            it.start = time.perf_counter()
            it.confirmed.set()
            if not self.parallel:
                self.wake.set()
        return it.result

    async def infer(self):
        while True:
            await self.wake.wait()
            self.wake.clear()
            it = self.intent
            if it:
                self.job = asyncio.create_task(self.plan(it))
                with suppress(asyncio.CancelledError):
                    await self.job
                if asyncio.current_task().cancelling():
                    return

    async def plan(self, it):
        try:
            if not it.confirmed.is_set():
                # Short debounce for unstable, rapidly changing speech hypotheses.
                with suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(it.confirmed.wait(), 0.030)
                if not it.confirmed.is_set():
                    label, _ = parse(it.text)
                    if not any(t["name"].lower() == label for t in self.screen.latest.targets):
                        await it.confirmed.wait()
            for attempt in range(3):
                if it is not self.intent:
                    return
                if self.parallel:
                    frame = self.screen.latest
                    if not frame or time.perf_counter() - frame.when > 0.35:
                        frame = await self.screen.next_frame()
                else:
                    frame = await self.screen.capture()
                    if not frame:
                        continue
                self.log("planning", it.text, None)
                cmd = await asyncio.wait_for(self.planner.choose(frame, it.text, self.parallel), 45)
                await it.confirmed.wait()
                if it is not self.intent:
                    return
                if not cmd:
                    return self.finish(it, "no match", it.text)
                if time.perf_counter() - frame.when > 3:
                    self.log("expired", "Refreshing screen", None)
                    continue
                ack = asyncio.get_running_loop().create_future()
                await self.actions.put((it, cmd, ack))
                if await ack:
                    return
                self.rejected += 1
                self.log("stale", "Target changed", None)
                if self.parallel and attempt < 2:
                    await self.screen.next_frame()
            self.finish(it, "stale", "Retry limit")
        except Exception as exc:
            self.finish(it, "error", str(exc)[:140])

    async def execute(self):
        while True:
            it, (target, value), ack = await self.actions.get()
            if it is not self.intent or not it.confirmed.is_set():
                if not ack.done():
                    ack.set_result(False)
                continue
            try:
                ok = await self.screen.act(target, value)
                if ok:
                    self.finish(it, "acted", target["name"])
            except Exception as exc:
                self.finish(it, "error", str(exc)[:140])
                ok = True
            if not ack.done():
                ack.set_result(ok)
