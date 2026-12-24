"""Paired real browser benchmark. No mocked inference or injected model delays."""

import argparse
import asyncio
import csv
import math
import random
import statistics
import time
from pathlib import Path

from playwright.async_api import async_playwright

from relay.browser import ROOT, Screen
from relay.engine import Agent
from relay.planner import Planner
from relay.speech import load_model, replay


def summary(rows):
    for mode in ("sequential", "concurrent"):
        subset = [r for r in rows if r["mode"] == mode]
        ok = [r for r in subset if r["correct"]]
        print(mode, len(ok), "/", len(subset), "correct", sum(r["calls"] for r in subset), "plans")
        for key in ("ms", "from_end_ms", "from_start_ms"):
            values = sorted(r[key] for r in ok if r.get(key) is not None)
            if values:
                print(
                    key,
                    "p50",
                    round(statistics.median(values), 2),
                    "p95",
                    values[math.ceil(len(values) * 0.95) - 1],
                    "below 1s",
                    sum(t < 1000 for t in values),
                )


async def benchmark(args):
    voice = load_model() if args.samples else None
    trials = sorted(args.samples.glob("*.wav")) if voice else list(range(args.n))
    if not trials:
        raise SystemExit("No WAV samples. Run python setup_voice.py --samples")
    rng = random.Random(176)
    rng.shuffle(trials)
    planner = Planner(args.model)
    rows = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(channel=args.channel)
        print("Browser", browser.version, "Planner", args.model or "labels")
        screen = await Screen.open(browser)
        # Warm up outside timing. The same HTTP client and loaded weights serve both arms.
        begin = time.perf_counter()
        if args.model:
            planner.http.timeout = 180
        print(
            "Warm-up",
            bool(await planner.choose(await screen.capture(), "Day 2", False)),
            round(time.perf_counter() - begin, 3),
            "s",
        )
        if args.model:
            planner.http.timeout = 45
        for i, item in enumerate(trials):
            num = int(item.name.split("_")[0]) if voice else (item % 5) + 1
            start_day = num % 5 + 1
            for parallel in [True, False] if i % 2 else [False, True]:
                await screen.page.evaluate("n=>choose(n)", start_day)
                screen.ready.clear()
                prior = planner.calls
                async with Agent(screen, planner, parallel) as agent:
                    if voice:
                        result = await replay(agent, voice, item)
                    else:
                        result = await agent.hear("click day " + str(num))
                    actual = await screen.page.evaluate("day")
                    row = dict(
                        pair=i,
                        mode="concurrent" if parallel else "sequential",
                        source=item.name if voice else "text",
                        expected=num,
                        actual=actual,
                        correct=actual == num and result["status"] == "acted",
                        calls=planner.calls - prior,
                        stale=agent.rejected,
                        **result,
                    )
                    rows.append(row)
                    print(row, flush=True)
                with args.out.open("w", newline="", encoding="utf-8") as f:
                    writer = csv.DictWriter(f, fieldnames=rows[0].keys())
                    writer.writeheader()
                    writer.writerows(rows)
        await planner.close()
        await browser.close()
    summary(rows)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--model", help="Ollama vision model, e.g. qwen3.5:4b")
    cli.add_argument("--channel", default="chrome")
    cli.add_argument("--samples", type=Path, help="Run real-time voice replay from this directory")
    cli.add_argument("--n", type=int, default=50, help="Number of paired text trials")
    cli.add_argument("--out", type=Path, default=ROOT / "results" / "run.csv")
    asyncio.run(benchmark(cli.parse_args()))
