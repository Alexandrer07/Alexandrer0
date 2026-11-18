# Older Than Trees: a 40-second shark documentary (9:16)

A production kit for a cinematic, photoreal vertical short in five shots: the deep ocean, sharks 450 million years ago, a world without trees, the dinosaur-killing meteor, and a modern great white.

| Path | What it is |
|---|---|
| `docs/PROMPTS.md` | Prompts for each AI video clip: style block, negative prompt, camera moves, lengths, accuracy notes |
| `docs/SOUND_AND_NARRATION.md` | Voice-over script, sound design and a mixing recipe |
| `timeline.json` | Timings for every clip, transition and caption; the single source of truth |
| `tools/assemble.py` | Turns the generated clips into the finished 40 s, 1080×1920, 24 fps MP4 |
| `tools/render_animatic.py` | Draws the stylised animatic preview with code, for checking timing |
| `output/animatic_preview.mp4` | The animatic: the full 40 s edit with placeholder art (not photoreal) |

## Workflow

1. Watch `output/animatic_preview.mp4` to check pacing, camera moves, transitions and captions.
2. Generate the 7 clips with your AI video tool (Sora, Veo, Runway, Kling, Luma…) using `docs/PROMPTS.md`, and save them into `clips/` as `shot1.mp4`, `shot2.mp4`, `shot3.mp4`, `shot4a.mp4`, `shot4b.mp4`, `shot5a.mp4` and `shot5b.mp4`.
3. Assemble:
   ```bash
   python3 tools/assemble.py --print-lengths     # minimum length for each clip
   python3 tools/assemble.py                     # -> output/final.mp4
   python3 tools/assemble.py --audio soundtrack.wav --no-captions
   ```
   Requires Python 3 and ffmpeg. Clips of any size or aspect ratio are scaled and cropped to 9:16. To choose which part of a long clip is used, set `"trim_start"` on that segment in `timeline.json`. To stretch a clip that is too short, set `"speed"`.
4. To re-render the animatic after changing timings: `pip install numpy pillow && python3 tools/render_animatic.py`
