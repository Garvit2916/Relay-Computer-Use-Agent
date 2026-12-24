# Relay

Relay is a local voice-controlled browser agent. It watches a dedicated Chrome viewport while listening, starts planning on stable partial speech, and holds the action until the transcript is final. Try it on the included travel planner, or point it at your own trusted localhost test app.

[Watch the 26-second demo](media/Relay-demo.mp4) · [Architecture](ARCHITECTURE.md) · [Benchmarks and limitations](BENCHMARKS.md) · [Raw trials](results/vision.csv)

![Relay using a recorded spoken command to select Kyoto](media/preview.jpg)

## What the prototype achieved

On 20 paired recordings with Vosk and local Qwen3.5 4B, the concurrent pipeline selected the correct day 20 times. Median latency from the end of the clip to browser acknowledgement was **633 ms**, compared with **680 ms** sequentially. The respective 95th percentiles were **911 ms** and **1,021 ms**. From the first audio sample, 12 concurrent trials finished in under a second. These results cover short, closed-domain commands on one laptop.

## Quick start

Windows, Python 3.11 and Google Chrome were used for the demo. Extract the archive first. Double-click **Run Relay.cmd**, then click **Run demo**. On a fresh copy the launcher creates a virtual environment, installs the Python dependencies, and downloads the English speech model. The bundled recordings let the demo run with the microphone off.

The launcher starts the exact-label planner, which needs no model server. To run the multimodal version in the video, start Ollama with the local `qwen3.5:4b` model available, then run the following in PowerShell from the project directory.

```powershell
ollama pull qwen3.5:4b
& ".\Run Relay.cmd" --model qwen3.5:4b
```

Skip the pull if the model is installed. The vision planner sends a screenshot, visible labels and a normalized request to local Ollama. Its initial warm-up may take much longer than a subsequent request. The endpoint defaults to `http://127.0.0.1:11434` and can be set with `RELAY_OLLAMA`. Keep it local for screen privacy.

### Manual setup

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe setup_voice.py
.\.venv\Scripts\python.exe app.py
```

The default model path is `models/vosk-model-small-en-us-0.15`. Set `RELAY_VOSK` to reuse an existing extracted model. The default browser channel is `chrome`. For Playwright Chromium install it with `python -m playwright install chromium` in your environment and pass `--channel chromium`.

## Try it

- Choose **Mic off** to enable local streaming recognition. Say “day three”, pause, then say “save tea ceremony” and “open saved”. The default grammar is tuned to this demo. Use **Stop** or **Esc** to disable the mic and cancel pending work.
- Type `click day four` or `type park in search`. A bare digit maps to the corresponding day. Use `--free-speech` for unconstrained English dictation.
- **Run demo** resets the trip, replays the recorded word “three”, then submits scripted text events. The partial “click day two” is superseded by “click day four”. Only the final choice should execute. The last step fills the search input.
- The top-right timing usually starts at the final transcript. The recorded voice step uses the end of the WAV file. The browser preview refreshes separately.
- To test another app, run `python app.py --url http://localhost:3000/ --free-speech` in the environment. Use a disposable, trusted page with clearly labeled buttons and fields. The built-in walkthrough is disabled in this mode. Demo-specific suggestion buttons still refer to the travel page.

## How the four loops work

| Loop | What it does |
|---|---|
| Observe | Captures the active page up to 30 times per second. Checks controls on both sides of each screenshot. One latest-frame slot replaces old frames, regardless of planner speed. |
| Listen | Feeds 20 ms PCM chunks to Vosk in a worker thread. A bounded queue resets on overflow. A silence gate and recognizer endpoints finalize speech. |
| Infer | Starts after a 30 ms debounce if a partial matches a visible control. An intent change cancels the previous job. The vision path reuses one HTTP client and parses a constrained JSON array as soon as it closes. |
| Execute | Accepts only a confirmed, current intent. A one-slot queue passes a proposed action to the browser. The browser checks target identity, geometry, name, state and hit testing in the same JavaScript turn as dispatch. A rejected target triggers fresh observation and replanning, with three attempts total. |

The screen alone never initiates an inference. No model request runs on unchanged idle screens after the optional warm-up. Only the browser session is captured. Audio stays in memory during mic mode. The app does not write microphone recordings or screenshot logs.

## Reproduce the tests

From an activated environment, run the following. Each benchmark writes a new CSV to the specified path. The 20 test WAVs are included.

```powershell
python -m unittest discover -s tests -v
python benchmark.py --samples samples --model qwen3.5:4b --out results/my-vision.csv
python benchmark.py --samples samples --out results/my-voice.csv
python benchmark.py --n 50 --out results/my-text.csv
```

The browser tests use installed Chrome and the exact-label planner. They exercise slow inference, replacement and occlusion, corrections, stop, typing, idle cost, invalid model output and the console. The benchmark verifies the page's selected day after every action.

## Boundaries

The target is a dedicated Playwright browser page. Relay performs one DOM click or text-field replacement per command. It cannot operate native desktop apps, cross-origin frames, arbitrary canvas widgets or controls outside the visible viewport. It uses synthetic browser events, which some applications reject. The user can stop pending work, but a dispatched action cannot be recalled. A localhost entry point is not a network sandbox. Avoid real accounts, sensitive content and consequential actions.

The demo uses a fictional trip. See [third-party credits](CREDITS.md) for the speech files, model sources and demo licensing.
