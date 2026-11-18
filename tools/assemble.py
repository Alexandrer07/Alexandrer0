#!/usr/bin/env python3
"""Assemble the generated shot clips into the final 40 s, 9:16 documentary.

Reads timeline.json (single source of truth for timing), normalises every clip
to 1080x1920 @ 24 fps, trims/pads it to exactly the length it needs, chains the
transitions with ffmpeg's xfade filter, adds a fade in/out and (optionally)
burned-in captions and a soundtrack.

Usage:
    python3 tools/assemble.py                       # clips/ -> output/final.mp4
    python3 tools/assemble.py --clips DIR --out FILE
    python3 tools/assemble.py --audio narration_and_music.wav
    python3 tools/assemble.py --no-captions
    python3 tools/assemble.py --print-lengths       # how long each clip must be

A clip that is longer than needed is trimmed (use "trim_start" on a segment in
timeline.json to choose which part is kept); a clip that is shorter is padded by
holding its last frame, so generate each clip at least as long as listed by
--print-lengths. If your generator caps out short (e.g. 8 s for an 11 s slot),
either use its "extend" feature or set "speed" on the segment (0.75 turns 8.25 s
into 11 s of slightly slower, still-smooth motion).
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/inter/Inter-SemiBold.otf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]


def load_timeline(path):
    with open(path) as f:
        return json.load(f)


def clip_lengths(tl):
    """Each clip covers its nominal duration plus half of each adjacent transition."""
    segs = tl["segments"]
    out = []
    for i, s in enumerate(segs):
        d_in = s.get("transition", {}).get("duration", 0.0) if i > 0 else 0.0
        d_out = segs[i + 1].get("transition", {}).get("duration", 0.0) if i + 1 < len(segs) else 0.0
        out.append(s["duration"] + d_in / 2 + d_out / 2)
    return out


def find_font():
    for f in FONT_CANDIDATES:
        if os.path.exists(f):
            return f
    return None


def esc(text):
    return text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\u2019").replace("%", "\\%")


def build(tl, clips_dir, out, audio=None, captions=True, crf=18):
    W, H, FPS = tl["width"], tl["height"], tl["fps"]
    segs = tl["segments"]
    lengths = clip_lengths(tl)
    total = sum(s["duration"] for s in segs)

    inputs, chains = [], []
    for i, (s, L) in enumerate(zip(segs, lengths)):
        path = os.path.join(clips_dir, s["file"])
        if not os.path.exists(path):
            sys.exit(f"missing clip: {path}")
        inputs += ["-i", path]
        ts = s.get("trim_start", 0.0)
        speed = s.get("speed", 1.0)  # <1 slows a short clip down instead of freezing its last frame
        chains.append(
            f"[{i}:v]trim=start={ts},setpts=(PTS-STARTPTS)/{speed},"
            f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},"
            f"fps={FPS},setsar=1,format=yuv420p,"
            f"tpad=stop_mode=clone:stop_duration={L:.3f},trim=duration={L:.3f},setpts=PTS-STARTPTS[v{i}]"
        )

    # chain the transitions
    prev, boundary = "v0", 0.0
    for i in range(1, len(segs)):
        boundary += segs[i - 1]["duration"]
        tr = segs[i].get("transition", {"type": "fade", "duration": 0.04})
        d = max(tr["duration"], 1.0 / FPS)
        lab = f"x{i}"
        chains.append(
            f"[{prev}][v{i}]xfade=transition={tr['type']}:duration={d:.3f}:offset={boundary - d / 2:.3f}[{lab}]"
        )
        prev = lab

    post = [f"trim=duration={total:.3f}"]
    if tl.get("fade_in"):
        post.append(f"fade=t=in:st=0:d={tl['fade_in']}")
    if tl.get("fade_out"):
        post.append(f"fade=t=out:st={total - tl['fade_out']:.3f}:d={tl['fade_out']}")
    font = find_font()
    if captions and tl.get("captions") and font:
        size = int(H * 0.027)
        for c in tl["captions"]:
            a, b, f = c["start"], c["end"], 0.5
            alpha = f"if(lt(t,{a + f}),(t-{a})/{f},if(gt(t,{b - f}),({b}-t)/{f},1))"
            post.append(
                f"drawtext=fontfile='{font}':text='{esc(c['text'])}':fontsize={size}:fontcolor=white:"
                f"x=(w-text_w)/2:y=h*0.80:shadowcolor=black@0.6:shadowx=2:shadowy=2:"
                f"alpha='{alpha}':enable='between(t,{a},{b})'"
            )
    elif captions and tl.get("captions"):
        print("warning: no font found, captions skipped", file=sys.stderr)
    chains.append(f"[{prev}]" + ",".join(post) + "[vout]")

    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *inputs]
    maps = ["-map", "[vout]"]
    if audio:
        cmd += ["-i", audio]
        maps += ["-map", f"{len(segs)}:a", "-c:a", "aac", "-b:a", "192k",
                 "-af", f"atrim=duration={total},afade=t=out:st={total - 1.0}:d=1.0"]
    cmd += ["-filter_complex", ";".join(chains), *maps,
            "-c:v", "libx264", "-preset", "slow", "-crf", str(crf), "-pix_fmt", "yuv420p",
            "-r", str(FPS), "-t", f"{total}", "-movflags", "+faststart", out]
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    subprocess.run(cmd, check=True)
    print(f"wrote {out} ({total:.1f} s, {W}x{H} @ {FPS} fps)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--timeline", default=os.path.join(ROOT, "timeline.json"))
    ap.add_argument("--clips", default=os.path.join(ROOT, "clips"))
    ap.add_argument("--out", default=os.path.join(ROOT, "output", "final.mp4"))
    ap.add_argument("--audio", help="optional soundtrack (narration + music + SFX), trimmed to 40 s")
    ap.add_argument("--no-captions", action="store_true")
    ap.add_argument("--crf", type=int, default=18)
    ap.add_argument("--print-lengths", action="store_true")
    a = ap.parse_args()

    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg not found on PATH")
    tl = load_timeline(a.timeline)
    if a.print_lengths:
        t = 0.0
        for s, L in zip(tl["segments"], clip_lengths(tl)):
            print(f"{s['file']:<12} {t:5.1f}-{t + s['duration']:5.1f} s on screen   generate >= {L:.2f} s")
            t += s["duration"]
        return
    build(tl, a.clips, a.out, a.audio, not a.no_captions, a.crf)


if __name__ == "__main__":
    main()
