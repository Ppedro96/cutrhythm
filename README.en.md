# cutrhythm

**Measures how a video is edited: cuts, speech and on-screen text, in numbers.**

"Make it more dynamic" does not tell an editor what to change. This tells you how many cuts there are every 10 seconds, when the first one lands, how much of the video has speech and how often the captions change. Measure your reference, measure your own video, see the difference.

Everything runs on your machine. Output and option names are in Portuguese.

## Install

Python 3.10 or newer and [ffmpeg](https://ffmpeg.org) 4.3 or newer.

```bash
pip install "cutrhythm[ocr] @ git+https://github.com/Ppedro96/cutrhythm"
```

Without `[ocr]` it measures cuts and speech and skips on-screen text.

## Use

```bash
cutrhythm video.mp4                       # one video, or a folder
cutrhythm --comparar references/ mine/    # medians of two folders side by side
cutrhythm video.mp4 --json                # everything as JSON, with the time of each cut
cutrhythm video.mp4 --sem-ocr             # no on-screen text, much faster
```

Speech comes from an `.srt` with the same name as the video (or `--srt file`). Any Whisper can make one.

| In the output | Meaning |
|---|---|
| `cortes a cada 10 s` | cuts every 10 s |
| `plano médio` | average shot length |
| `primeiro corte` | time of the first cut |
| `fala` | speech: start, share of the video, words per minute |
| `texto na tela` | on-screen text: share of time, position, letter height, changes every 10 s |
| `fixo na tela` | text present in 60% of the frames or more (handles, watermarks), left out of the count |

## How good is the cut detection

54 social media videos, 47 minutes. A frame counts as a cut when it changes at least 8% and at least twice as much as the frames right before and after it. Gestures and handheld shake change several frames in a row, a cut changes one.

We have no hand count for all of them, so we compared with the two [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) detectors. Of the 341 cuts both agree on, it found 292 (86%). Of the 359 it reported, 7 were in neither. Four videos were checked frame by frame: it found 55 of 56 cuts. The rule was tuned on those same four, so expect less on yours.

Version 0.1.0 took fast gestures for cuts in 24 fps footage exported at 30 fps, which has repeated frames. In one video it reported 35 cuts and 25 were gestures. Now it reports 24, with 4 gestures.

It still misses changes between two dark screens and transitions with effects (zoom, blur, iris), and may count a very abrupt gesture. `--limiar 5` finds a few more cuts (89%) and many more false alarms (55 of 461). If cuts are all you need, use PySceneDetect.

## Limits

- Fades and dissolves are not cuts. Neither are zooms or movement inside a shot.
- On-screen text takes about 1 second per second of video on an ordinary CPU.
- It measures pacing. It does not tell you whether the video is good.
- Tested on Linux with Python 3.14, not on Windows or macOS.

Text is read by [RapidOCR](https://github.com/RapidAI/RapidOCR) (Apache 2.0). Made at [Insight 360](https://insight360.marketing), São Paulo. [MIT](LICENSE).
