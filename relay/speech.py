"""Offline streaming recognition. Microphone and real-time WAV replay use one decoder."""

import asyncio
import json
import math
import os
import time
import wave
from array import array
from pathlib import Path

from .browser import ROOT

MODEL = "vosk-model-small-en-us-0.15"
STEP = 0.02
SAMPLES = 320
SILENCE = bytes(2 * SAMPLES)
PHRASES = [
    "one",
    "two",
    "three",
    "four",
    "five",
    "day one",
    "day two",
    "day three",
    "day four",
    "day five",
    "next day",
    "saved",
    "cancel",
    "stop",
    "actually",
    "click",
    "open",
    "go to",
    "select",
    "show",
    "save tea ceremony",
    "remove tea ceremony",
    "save forest walk",
    "save street food tour",
    "save castle gardens",
    "[unk]",
]


def load_model():
    import vosk

    vosk.SetLogLevel(-1)
    path = Path(os.getenv("RELAY_VOSK", ROOT / "models" / MODEL))
    if not path.is_dir():
        raise RuntimeError("Run python setup_voice.py to install the English model.")
    return vosk.Model(str(path))


class Decoder:
    def __init__(self, model, free=False):
        from vosk import KaldiRecognizer

        self.rec = KaldiRecognizer(model, 16000, *([] if free else [json.dumps(PHRASES)]))
        self.last = ""
        self.silent = self.ticks = 0
        self.rec.AcceptWaveform(bytes(6400))  # 200 ms quiet onset context for clipped audio

    def feed(self, pcm):
        samples = memoryview(pcm).cast("h")
        rms = math.sqrt(sum(v * v for v in samples) / len(samples))
        if rms >= 220:
            self.silent = 0
            self.ticks += 1
        elif not self.ticks:
            return
        else:
            self.silent += 1
        ended = self.rec.AcceptWaveform(pcm)
        if ended or self.silent >= 16 or self.ticks > 400:
            data = self.rec.Result() if ended else self.rec.FinalResult()
            value = json.loads(data)["text"].strip()
            self.rec.Reset()
            self.rec.AcceptWaveform(bytes(6400))
            self.last = ""
            self.silent = self.ticks = 0
            return ("" if "[unk]" in value else value, True)
        value = json.loads(self.rec.PartialResult())["partial"].strip()
        if value != self.last:
            self.last = value
            return ("" if "[unk]" in value else value, False)


async def microphone(agent, model, free=False):
    import sounddevice as sd

    loop = asyncio.get_running_loop()
    decoder = Decoder(model, free)
    chunks = asyncio.Queue(25)

    def offer(data):
        if chunks.full() or data is None:
            while not chunks.empty():
                chunks.get_nowait()
            chunks.put_nowait(None)
        else:
            chunks.put_nowait(data)

    def callback(data, frames, clock, status):
        loop.call_soon_threadsafe(offer, None if status else bytes(data))

    with sd.RawInputStream(
        samplerate=16000, blocksize=SAMPLES, dtype="int16", channels=1, callback=callback
    ):
        agent.log("listening", "On-device recognition", None)
        while True:
            pcm = await chunks.get()
            if pcm is None:
                agent.cancel()
                decoder = Decoder(model, free)
                continue
            result = await asyncio.to_thread(decoder.feed, pcm)
            if result is not None:
                agent.hear(*result)


def read_pcm(path):
    with wave.open(str(path), "rb") as wf:
        assert wf.getsampwidth() == 2 and wf.getnchannels() == 1
        raw = wf.readframes(wf.getnframes())
        if wf.getframerate() == 16000:
            return raw
        assert wf.getframerate() == 8000
        xs = array("h", raw)
        return array(
            "h", (v for i, x in enumerate(xs) for v in (x, (x + xs[min(i + 1, len(xs) - 1)]) // 2))
        ).tobytes()


async def replay(agent, model, path):
    decoder = Decoder(model)
    pcm = read_pcm(path)
    duration = len(pcm) / 32000
    padded = pcm + bytes(32000)
    start = time.perf_counter()
    first = None
    for offset in range(0, len(padded) - 639, 640):
        await asyncio.sleep(max(0, start + (offset + 640) / 32000 - time.perf_counter()))
        event = await asyncio.to_thread(decoder.feed, padded[offset : offset + 640])
        if event is None:
            continue
        text, final = event
        result = agent.hear(text, final)
        if not final:
            if text and not first:
                first = time.perf_counter()
            continue
        endpoint = time.perf_counter()
        outcome = await result if result else dict(status="unrecognized", target="", ms=None)
        break
    else:
        agent.cancel()
        endpoint = time.perf_counter()
        outcome = dict(status="unrecognized", target="", ms=None)
        text = ""
    elapsed = time.perf_counter() - start
    return dict(
        **outcome,
        transcript=text,
        from_start_ms=round(elapsed * 1000, 2),
        from_end_ms=round((elapsed - duration) * 1000, 2),
        partial_lead_ms=round((endpoint - first) * 1000, 2) if first else None,
    )
