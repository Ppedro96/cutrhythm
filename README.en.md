# cutrhythm

**Measures how a video is edited: cuts, speech and on-screen text, in numbers.**

"Make it more dynamic" does not tell an editor what to change. This tells you how many cuts there are every 10 seconds, when the first one lands, how much of the video has speech and how often the captions change. Measure your reference, measure your own video, see the difference.

Everything runs on your machine. Output and option names are in Portuguese.

## Install

Python 3.10 or newer and [ffmpeg](https://ffmpeg.org).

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

54 social media videos, 47 minutes. We have no hand count, so we compared with the two [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) detectors. Of the 340 cuts both agree on, it found 288 (85%). Of the 376 it reported, 14 were in neither. It misses changes between two similar dark screens and jump cuts on the same person, and may count a hand moving fast near the camera. `--limiar 0.12` finds more cuts and many more false alarms (about 3 in 10). If cuts are all you need, use PySceneDetect.

## Limits

- Fades and dissolves are not cuts. Neither are zooms or movement inside a shot.
- On-screen text takes about 1 second per second of video on an ordinary CPU.
- It measures pacing. It does not tell you whether the video is good.
- Tested on Linux with Python 3.14, not on Windows or macOS.

Text is read by [RapidOCR](https://github.com/RapidAI/RapidOCR) (Apache 2.0). Made at [Insight 360](https://insight360.marketing), São Paulo. [MIT](LICENSE).
