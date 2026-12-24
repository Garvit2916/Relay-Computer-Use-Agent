import asyncio
import unittest

from playwright.async_api import async_playwright

from app import Console, options
from relay.browser import Screen
from relay.engine import Agent
from relay.planner import Planner, decode, parse


class ProtocolTests(unittest.TestCase):
    def test_incomplete_command(self):
        for prefix in ("[", '["Day 2"', '["Day'):
            self.assertIsNone(decode(prefix, ["Day 2"]))
        self.assertEqual(decode('["Day 2"]', ["Day 2"]), 1)
        self.assertEqual(decode('[""]', ["Day 2"]), 0)

    def test_untrusted_output(self):
        for body in ("[1]", "[true]", "[]", '["click","type"]', '["Unknown"]', "{}"):
            with self.assertRaises(ValueError):
                decode(body, ["Day 2"])
        with self.assertRaises(ValueError):
            decode('["a"]', ["a", "a"])

    def test_correction(self):
        self.assertEqual(parse("click day two actually day four"), ("day 4", None))
        self.assertEqual(parse("type Hello into search"), ("search", "Hello"))


class RuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.pw = await async_playwright().start()
        self.browser = await self.pw.chromium.launch(channel="chrome")
        self.screen = await Screen.open(self.browser)
        self.page = self.screen.page
        self.agent = await Agent(self.screen, Planner()).__aenter__()

    async def asyncTearDown(self):
        await self.agent.__aexit__()
        await self.browser.close()
        await self.pw.stop()

    async def test_partial_correction_and_stop(self):
        a = self.agent
        pending = a.hear("Day 2", False)
        await asyncio.sleep(0.18)
        self.assertEqual(await self.page.evaluate("day"), 1)
        self.assertEqual((await a.hear("Day 3"))["status"], "acted")
        self.assertEqual((await pending)["status"], "superseded")
        self.assertEqual(await self.page.evaluate("day"), 3)
        cancel = a.hear("Day 5", False)
        a.hear("stop")
        self.assertEqual((await cancel)["status"], "superseded")
        self.assertEqual(await self.page.evaluate("day"), 3)

    async def test_stale_move_during_inference(self):
        a = self.agent
        started = asyncio.Event()
        release = asyncio.Event()
        orig = a.planner.choose

        async def blocked(*args):
            started.set()
            await release.wait()
            return await orig(*args)

        a.planner.choose = blocked
        result = a.hear("Day 3")
        await started.wait()
        await self.page.evaluate("tabs.style.transform='translateY(8px)'")
        release.set()
        self.assertEqual((await asyncio.wait_for(result, 3))["status"], "acted")
        self.assertGreaterEqual(a.rejected, 1)
        self.assertEqual(await self.page.evaluate("day"), 3)

    async def test_blocked_and_replaced_targets(self):
        target = self.screen.latest.targets[2]
        await self.page.evaluate(
            "() => {let el=document.createElement('div'); el.id='shield';el.style='position:fixed;inset:0;background:black';document.body.append(el)}"
        )
        self.assertFalse(await self.screen.act(target, None))
        await self.page.evaluate("() => {shield.remove();render()}")
        self.assertFalse(await self.screen.act(target, None))
        self.assertEqual(await self.page.evaluate("day"), 1)

    async def test_no_idle_planning(self):
        n = self.screen.captures
        await asyncio.sleep(0.35)
        self.assertGreater(self.screen.captures, n)
        self.assertEqual(self.agent.planner.calls, 0)
        self.assertEqual(self.agent.actions.maxsize, 1)

    async def test_typed_command(self):
        result = await self.agent.hear("type tea in search")
        self.assertEqual(result["status"], "acted")
        self.assertIn("Tea ceremony", await self.page.inner_text("#items"))

    async def test_frame_pressure_and_cancelled_waiter(self):
        # A slow planner must not block observation, or consume a queue of old images.
        a = self.agent
        seen = []
        orig = a.planner.choose

        async def slow(frame, *args):
            seen.append(frame)
            await asyncio.sleep(0.5)
            return await orig(frame, *args)

        a.planner.choose = slow
        start = self.screen.captures
        result = a.hear("Day 3")
        await self.page.evaluate("""() => {
          let i=0;const timer=setInterval(()=>{caption.textContent=String(++i);
          if (i===12) clearInterval(timer)},1000/30)
        }""")
        self.assertEqual((await asyncio.wait_for(result, 3))["status"], "acted")
        self.assertGreater(self.screen.captures - start, 1)
        self.assertGreater(self.screen.latest.serial, seen[0].serial)
        future = a.hear("Day 2", False)
        future.cancel()
        a.cancel()
        self.assertIsNone(a.intent)
        self.assertEqual(len(seen), 1)

    async def test_ui(self):
        page = await self.browser.new_page()
        console = Console(self.agent, page, options([]))
        task = asyncio.create_task(console.run())
        try:
            await page.wait_for_selector("#view[src]", timeout=5000)
            await page.get_by_text("Click day three", exact=True).click()
            await page.wait_for_selector(".entry.acted", timeout=3000)
            self.assertEqual(await self.page.evaluate("day"), 3)
            await page.click("#run")
            await page.keyboard.press("Escape")
            await asyncio.sleep(0.1)
            self.assertIsNone(console.demo)
        finally:
            await page.close()
            await task
