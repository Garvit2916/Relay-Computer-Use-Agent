# Relay benchmark

[Architecture](ARCHITECTURE.md) · [Installation](README.md#quick-start) · [Raw paired trials](results/vision.csv)

**Question.** Can a browser agent respond within a second by overlapping observation, speech recognition and inference while keeping the model fixed?

**Result.** With local Qwen3.5 4B, every concurrent trial completed within a second of the end of the recorded command. The slowest was 998.44 ms, leaving very little margin. Twelve of twenty finished within a second of the first audio sample. Both versions selected the correct day in all 20 trials.

## Paired vision run

Each row below uses the same 20 recordings per mode. Times include browser acknowledgement of DOM dispatch. Page rendering and monitor refresh are outside the timer.

| Start of timer | Sequential median | Concurrent median | Sequential p95 | Concurrent p95 | Under 1 s, sequential → concurrent |
|---|---:|---:|---:|---:|---:|
| First audio sample | 1,067.79 ms | 984.31 ms | 1,400.83 ms | 1,222.20 ms | 7 → 12 |
| End of recording | 680.06 ms | 633.34 ms | 1,020.94 ms | 910.58 ms | 18 → 20 |
| Final transcript | 389.67 ms | 354.82 ms | 578.29 ms | 556.29 ms | 20 → 20 |

The end-of-recording median fell by 46.72 ms (6.9%). The p95 fell by 110.36 ms (10.8%). On a paired basis the concurrent version was faster in 13 of 20 cases. The median of those 20 signed differences was 42.75 ms. Some commands got slower. Thirteen clips in each arm yielded a nonempty partial before finalization, with varying amounts of time available for overlap. Both modes issued 20 planner requests for 20 trials, excluding startup.

## What changes when the command is explicit?

The exact-label planner uses the same Vosk model and browser checks. It matches a normalized command against visible labels and skips Qwen. This is a separate mode. Each comparison below holds its planner fixed.

| Workload | Pairs | Sequential median / p95 | Concurrent median / p95 | Correct per mode |
|---|---:|---:|---:|---:|
| Voice, from clip start | 20 | 662.76 / 869.55 ms | 639.89 / 811.25 ms | 20/20 |
| Voice, from clip end | 20 | 339.94 / 395.30 ms | 296.26 / 346.83 ms | 20/20 |
| Voice, from final transcript | 20 | 36.76 / 54.31 ms | 6.98 / 11.76 ms | 20/20 |
| Typed command | 50 | 44.47 / 56.41 ms | 7.99 / 13.08 ms | 50/50 |

For exact commands, screen capture accounts for much of the avoidable work after transcription. With vision enabled, decoding and speech endpoint detection still dominate. A practical next step is to route exact matches locally and reserve the vision model for ambiguous requests.

## Method

To repeat the main comparison, start Ollama with the local model installed, follow the [setup instructions](README.md#manual-setup), activate the environment and run these commands from the repository root.

```powershell
python benchmark.py --samples samples --model qwen3.5:4b --out results/replay.csv
python benchmark.py --samples samples --out results/labels.csv
python benchmark.py --n 50 --out results/keyboard.csv
python -m unittest discover -s tests -v
```

Every CSV row includes the pair ID, mode, expected day, resulting day, pass flag and planner calls. Compare rows with the same pair ID within a file. A short elapsed time paired with a failed action is a miss.

- **Hardware and software** — Windows, RTX 5050 Laptop GPU, Python 3.11.9, Chrome 159.0.8154.113, Playwright 1.64.1, Ollama 0.40.16, Vosk 0.3.45 with small English US 0.15. The vision model was local `qwen3.5:4b`, temperature zero, thinking disabled. The final run used a 480 × 300 JPEG derived from a 960 × 600 viewport, the same candidate list, prompt and output schema for each pair.
- **Inputs** — Recording zero for digits one to five for each of four speakers in the Free Spoken Digit Dataset. Each 8 kHz file is resampled to 16 kHz and delivered in paced 20 ms chunks. The recognizer receives quiet onset context and trailing silence. The default silence threshold is 320 ms, with earlier recognizer endpoints possible. A spoken digit requests its corresponding trip day. The initial selection is always a different day. The demo grammar and normalization are shared across modes.
- **Baseline** — Wait for the final transcript, capture a fresh screenshot and control map, request one model response, consume the complete stream and dispatch the validated action. The concurrent mode observes during speech, may speculate on partials and dispatches once both a complete command and final intent are available.
- **Controls** — Seeded shuffle, alternating which mode runs first per pair, shared browser and warmed model client. The initial warm-up request in the final vision run took 1.668 s and is excluded, as are loading the weights, browser startup, constructing the decoder and reading each WAV. A cold start can take substantially longer. The benchmark runs without the console video recorder.
- **Scoring** — A trial passes only if the browser reports dispatch and the page's selected day matches the expected digit. CSV field `ms` measures final transcript to dispatch acknowledgement. `from_end_ms` subtracts the original WAV duration from the measured replay-to-result interval. It includes the endpoint wait and scheduling overhead. The recording boundary approximates speech end. The median averages the middle values, and p95 uses nearest rank over correct trials. Failures remain in the raw files.

## What failed during development

The [first run](results/vision_initial.csv) used numeric model outputs. Both arms rejected four attempts to select Day 5. Speculation also increased calls to 24 versus 20. A [second run](results/vision_index.csv) reduced image size, changed the instructions and filtered unmatched partials. It removed the extra calls but still missed Day 5. Asking the model to copy the visible control name resolved these failures on this set. The final schema is identical across both benchmark arms.

A separate test moves a button while a planner is blocked. A fixed retry delay occasionally reused the old frame under load. The current implementation waits for a complete fresh capture after a stale rejection. The recorded final benchmark had zero stale retries. The live preview in the demo ran below the 30 FPS cap while recording. An automated pressure test changes page text at a requested 30 Hz during a 500 ms planner stall and checks that observation continues without triggering extra plans.

## Limits and evidence

These are small, development-set measurements on one warm machine. The same clips helped tune recognition and output formatting. They do not establish accuracy on unseen speakers, long dictation, arbitrary desktop tasks or noisy microphones. The physical microphone path was not exercised for these measurements. No inference credit charges were incurred. Model calls are counted, while GPU energy and token cost are unmeasured.

[Final vision trials](results/vision.csv) · [Exact voice trials](results/voice.csv) · [Exact text trials](results/text.csv) · [Benchmark code](benchmark.py) · [Recording credits](CREDITS.md)
