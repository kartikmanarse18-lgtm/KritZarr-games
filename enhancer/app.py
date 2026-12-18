#!/usr/bin/env python3
"""Dialogue Enhancer: chunked audio cleanup for long videos (FFmpeg + DeepFilterNet).

Web app:  python app.py
CLI:      python app.py movie.mp4 "Balanced"
"""
import os
import platform
import subprocess
import sys
import tempfile
import urllib.request
import wave
from pathlib import Path

import imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()
RATE, CHUNK, LEAD = 48000, 300 * 48000, 2 * 48000
VOICE = "equalizer=f=2800:t=q:w=1:g=4,acompressor=threshold=0.1:ratio=3:makeup=2"

# name: (FFmpeg filter before AI, DeepFilterNet max attenuation in dB or None, add voice boost)
PRESETS = {
    "Fast (no AI)": ("afftdn=nr=15:nf=-30", None, True),
    "Natural": (None, 12, False),
    "Balanced": (None, 24, True),
    "Noisy hall / HDTC": ("afftdn=nr=8:nf=-35", 40, True),
    "Maximum": ("afftdn=nr=12:nf=-30", 100, True),
}


def model_path(log):
    system = platform.system()
    arm = platform.machine().lower() in ("arm64", "aarch64")
    build = {
        "Windows": "x86_64-pc-windows-msvc.exe",
        "Darwin": "aarch64-apple-darwin" if arm else "x86_64-apple-darwin",
        "Linux": "aarch64-unknown-linux-gnu" if arm else "x86_64-unknown-linux-musl",
    }[system]
    base = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    folder = base / "bin"
    dest = folder / ("deep-filter.exe" if system == "Windows" else "deep-filter")
    if not dest.exists():
        log(0, "Downloading DeepFilterNet (one time)")
        folder.mkdir(exist_ok=True)
        part = dest.with_suffix(".part")
        urllib.request.urlretrieve(
            "https://github.com/Rikorose/DeepFilterNet/releases/download/v0.5.6/"
            f"deep-filter-0.5.6-{build}", part)
        part.chmod(0o755)
        part.replace(dest)
    return str(dest)


def run(cmd):
    r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True)
    if r.returncode:
        raise RuntimeError(r.stderr.decode(errors="replace")[-800:])


def enhance(src, preset, log):
    pre_filter, limit, boost = PRESETS[preset]
    src = Path(src).resolve()
    slug = "".join(c if c.isalnum() else "_" for c in preset)
    n, out = 1, src.with_name(f"{src.stem}_{slug}.mkv")
    while out.exists():
        n += 1
        out = src.with_name(f"{src.stem}_{slug}_{n}.mkv")
    model = model_path(log) if limit is not None else None

    with tempfile.TemporaryDirectory(prefix="enhancer_", dir=src.parent) as tmp:
        t = Path(tmp)
        raw, clean = t / "raw.wav", t / "clean.wav"
        log(0.02, "Extracting audio")
        cmd = [FF, "-y", "-i", str(src), "-map", "0:a:0", "-vn", "-ac", "1"]
        if pre_filter:
            cmd += ["-af", pre_filter]
        run(cmd + ["-ar", str(RATE), "-c:a", "pcm_s16le", str(raw)])

        if model:
            with wave.open(str(raw)) as r, wave.open(str(clean), "wb") as w:
                w.setparams(r.getparams())
                total = r.getnframes()
                for start in range(0, total, CHUNK):
                    pre, keep = min(LEAD, start), min(CHUNK, total - start)
                    r.setpos(start - pre)
                    piece = t / "chunk.wav"
                    with wave.open(str(piece), "wb") as c:
                        c.setparams(r.getparams())
                        c.writeframes(r.readframes(pre + keep + 4800))
                    run([model, "-D", "--atten-lim-db", str(limit),
                         "-o", str(t / "out"), str(piece)])
                    with wave.open(str(t / "out" / "chunk.wav")) as p:
                        p.readframes(pre)
                        data = p.readframes(keep)
                    w.writeframes(data + b"\0" * (keep * 2 - len(data)))
                    done = (start + keep) / total
                    log(0.05 + 0.8 * done, f"Removing noise: {done:.0%}")
            raw.unlink()
        else:
            raw.rename(clean)

        log(0.88, "Mastering and saving")
        af = "highpass=f=70," + (VOICE + "," if boost else "")
        af += f"loudnorm=I=-16:TP=-1.5:LRA=11,aresample={RATE}"
        final = t / "final.mkv"
        run([FF, "-y", "-i", str(src), "-i", str(clean), "-map", "0:v:0?", "-map", "1:a",
             "-c:v", "copy", "-af", af, "-c:a", "aac", "-b:a", "192k", str(final)])
        final.replace(out)
    log(1, "Done")
    return str(out)


def web():
    import gradio as gr

    def handler(path, preset, progress=gr.Progress()):
        if not path:
            raise gr.Error("Choose a video first")
        return enhance(path, preset, lambda f, m: progress(f, desc=m))

    gr.Interface(
        handler,
        [gr.File(label="Video", type="filepath"),
         gr.Radio(list(PRESETS), value="Balanced", label="Enhancement")],
        gr.File(label="Enhanced video"),
        title="Dialogue Enhancer",
        description="Noise removal and clearer dialogue. Long videos are processed in 5-minute chunks.",
        flagging_mode="never",
    ).queue(default_concurrency_limit=1).launch(
        server_name=os.getenv("HOST", "127.0.0.1"), server_port=int(os.getenv("PORT", "7860")))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(enhance(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "Balanced",
                      lambda f, m: print(f"[{f:4.0%}] {m}", flush=True)))
    else:
        web()
