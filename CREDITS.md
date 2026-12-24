# Sources and credits

## Speech recordings

The 20 original WAV files under `samples/` are from the [Free Spoken Digit Dataset](https://github.com/Jakobovski/free-spoken-digit-dataset) by Z. Jackson and contributors, distributed under [Creative Commons Attribution-ShareAlike 4.0 International](https://creativecommons.org/licenses/by-sa/4.0/). The speakers are identified by the dataset as jackson, nicolas, theo and yweweler. The filenames preserve the digit, speaker and take number. The original files are unmodified. The recognition pipeline resamples them in memory. The optional `python setup_voice.py --samples` command retrieves these takes again from the upstream recordings directory.

The video uses [3_jackson_0.wav](https://github.com/Jakobovski/free-spoken-digit-dataset/blob/master/recordings/3_jackson_0.wav) synchronized to the speech replay and encoded as AAC. The remaining commands are scripted text. The video includes a results card. The demo video and the speech files are available under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). No endorsement by the speakers is implied.

## Models and runtime

- [Vosk small English US 0.15](https://alphacephei.com/vosk/models) is downloaded separately by the setup helper and listed under Apache 2.0 by its publisher.
- [Qwen3.5 4B](https://ollama.com/library/qwen3.5:4b) is an optional model served by [Ollama](https://ollama.com/). Its weights are outside this repository.
- The prototype uses Playwright, HTTPX, Pillow, Vosk and sounddevice. See `requirements.txt`. The demo page's itinerary and vector illustration are part of this project.
