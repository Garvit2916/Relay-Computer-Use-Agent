# How Relay turns speech into a browser action

Relay starts work before the speaker finishes. It can prepare a click while a phrase is still changing, but only a final transcript can authorize dispatch. A second check in Chrome ties that action to the element that was visible when planning began.

The prototype operates one page in an isolated browser context. It uses a screenshot and visible DOM controls together. The demo console is a separate page so that rendering the agent’s own activity log cannot trigger a feedback loop.

## Runtime

```mermaid
flowchart LR
  P[Target Chrome page] --> O[Capture and inspect]
  O --> F[(Latest valid frame)]
  M[Mic or paced WAV] --> V[Vosk decoder]
  V --> I[Current intent]
  T[Typed command] --> I
  I --> A[Plan one action]
  F --> A
  A --> B{Current and final?}
  B -->|Yes| Q[One action slot]
  B -->|Changed| D[Discard]
  Q --> H{Same target still visible?}
  H -->|Yes| P
  H -->|No| R[Wait for fresh frame]
  R --> A
```

[app.py](app.py) creates the browser, planner and console. Three long-lived asyncio tasks handle observation, inference scheduling and execution. The fourth task runs while the microphone is enabled. Replay and typed input use the same intent interface. The preview polls the latest published state approximately every 50 ms, independently of model calls.

### 1. Observe without building a backlog

[Screen.capture](relay/browser.py) reads visible controls, captures a 960 × 600 JPEG with the Chrome DevTools Protocol, then reads the controls again. A changed control map invalidates that capture. Otherwise it replaces the previous snapshot and records a monotonic timestamp. A serial number advances only if pixels or control metadata changed.

There is one capture in flight and one latest-frame slot. A slow planner holds a reference to its starting frame while observation continues. If 15 frames arrive during a 500 ms request, the next plan can read the newest one immediately. Capture is capped at 30 Hz. Actual throughput depends on the browser and hardware. Idle observation uses CPU and memory but schedules no new model calls.

### 2. Listen and revise

[The speech module](relay/speech.py) streams mono 16 kHz PCM in 20 ms chunks. The microphone callback forwards chunks to a 25-slot queue. If the queue overflows or the device reports an error, the listener discards pending chunks, cancels the outstanding intent and resets the decoder. Vosk runs in a worker thread. Recognition ends on a Vosk endpoint, a 320 ms quiet interval after activity, or the activity limit.

[Agent.hear](relay/engine.py) creates a new intent object for each changed transcript. Replacing it cancels pending inference and clears an unexecuted action. A matching final transcript sets the existing intent’s confirmation event. A partial that survives 30 ms may start planning if its label already appears on the page. Other partials wait for confirmation.

**Example.** “Click day two” arrives as a partial. The planner may finish before the next word. When “click day four” replaces it, the first intent loses authority. Only the plan for Day 4 can proceed. Stop and Escape cancel work that has not yet been dispatched. A browser action already in progress cannot be recalled.

### 3. Choose one visible target

[Planner.choose](relay/planner.py) parses one click or field replacement. For typing, the user’s text stays separate from the control label. The default planner accepts a unique exact match. The optional vision planner downsizes the screenshot to 480 × 300 and sends it with candidate names and the normalized request to local Ollama over a reused HTTP client.

Qwen3.5 4B runs at temperature zero with thinking disabled. Its output is constrained to a one-element JSON array such as `["Day 3"]`. An empty label means abstention. The parser rejects malformed structures, unknown or duplicate names, and contradictions of a known exact match. Once a complete array arrives, concurrent mode can stop reading. No model-generated code executes. A completed speculative plan still waits for the final transcript.

### 4. Validate before dispatch

[The executor](relay/engine.py) consumes a one-slot action queue. It rechecks intent identity and confirmation. [ground.js](web/ground.js) then rebuilds the visible-control map and matches the original target in the same JavaScript turn as the click or input update. It checks document and element identity, label, type, rounded position and size, link destination, pressed state and whether the target still owns its center point.

| Failure | Response |
|---|---|
| Latest frame is over 350 ms old at planning time | Await a new complete capture for up to 1.5 seconds. |
| Starting frame is over three seconds old after planning | Discard the result and try again. |
| A target moved, was covered or was replaced | Reject dispatch, await a new observation and replan. The entire request gets up to three attempts. |
| The model abstains or returns invalid data | Report no match or an error. No fallback click is issued. |
| The user revises or cancels the command | Drop work associated with the old intent. |

## What the benchmark isolates

[benchmark.py](benchmark.py) supplies identical recordings and initial page states to both modes. Sequential mode waits for the final transcript, captures a fresh frame and reads the entire model response before acting. Concurrent mode overlaps capture and partial planning with speech and can accept the first complete command. The model, prompt, action validation and success check are shared. See [BENCHMARKS.md](BENCHMARKS.md) for the measured difference and [tests](tests/test_relay.py) for the race conditions exercised independently.

## Scope and trust

The demo uses local model inference and keeps microphone buffers in memory. A custom Ollama endpoint receives the screenshot and request. Use only trusted endpoints and disposable test pages. The optional localhost URL check limits the starting URL and does not isolate later network requests. Only visible, labeled controls in the top-level document are eligible. DOM dispatch cannot establish that a downstream operation succeeded, so the benchmark verifies the resulting page state separately.

This prototype was developed with assistance from OpenAI Codex. The recorded demo uses a human speech sample followed by scripted commands. No live microphone or native desktop control is claimed in the benchmark.
