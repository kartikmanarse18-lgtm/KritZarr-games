#!/usr/bin/env python3
"""Local web page for auto.py. Run: python webui.py  (keep app.py and auto.py beside it)"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import gradio as gr

from app import FF, run

HERE = Path(__file__).resolve().parent
JOBS = HERE / "jobs"
MODES = {"Best quality (Demucs + DeepFilterNet)": "best",
         "Fast (DeepFilterNet only, much quicker)": "fast"}


def hardware():
    import auto
    return f"Processing device for Demucs: **{auto.detect_device().upper()}**, CPU cores: **{os.cpu_count()}**"


def pipeline(job, music, noise, mode):
    """Run auto.py on job, yielding its log lines."""
    code = ("import sys, auto; auto.MUSIC=float(sys.argv[2]); "
            "auto.NR_DB=int(sys.argv[3]); auto.MODE=sys.argv[4]; auto.main(sys.argv[1])")
    proc = subprocess.Popen(
        [sys.executable, "-u", "-c", code, str(job), str(music), str(int(noise)), mode],
        cwd=HERE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    lines = []
    for line in proc.stdout:
        lines.append(line.rstrip())
        yield "\n".join(lines[-25:])
    if proc.wait():
        raise RuntimeError("\n".join(lines[-25:]))


def source_of(upload, path):
    chosen = path.strip().strip('"') or upload
    if not chosen or not Path(chosen).is_file():
        raise gr.Error("Upload a video or paste a valid file path")
    return Path(chosen).resolve()


def preview(upload, path, minute, music, noise, mode):
    src = source_of(upload, path)
    d = JOBS / "preview"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    clip = d / "clip.mkv"
    before, after = d / "before.mp3", d / "after.mp3"
    try:
        run([FF, "-y", "-ss", str(minute * 60), "-i", str(src), "-t", "60",
             "-map", "0:a:0", "-vn", "-c:a", "pcm_s16le", str(clip)])
        run([FF, "-y", "-i", str(clip), str(before)])
        for log in pipeline(clip, music, noise, MODES[mode]):
            yield str(before), None, log
        run([FF, "-y", "-i", str(d / "clip_enhanced.mkv"), str(after)])
    except RuntimeError as e:
        yield None, None, f"Error:\n{e}"
        return
    yield str(before), str(after), "Preview ready. Compare the two."


def full(upload, path, music, noise, mode):
    src = source_of(upload, path)
    # settings are part of the name, so a resumed job never mixes two settings
    d = JOBS / f"{src.stem}_{src.stat().st_size}_m{music}_n{int(noise)}_{MODES[mode]}"
    d.mkdir(parents=True, exist_ok=True)
    job = d / src.name
    result = d / f"{src.stem}_enhanced.mkv"
    if result.exists():
        yield f"Already done:\n{result}"
        return
    if not job.exists() or job.stat().st_size != src.stat().st_size:
        yield "Copying the video into the jobs folder..."
        shutil.copy2(src, job)
    try:
        for log in pipeline(job, music, noise, MODES[mode]):
            yield log
    except RuntimeError as e:
        yield f"Error:\n{e}"
        return
    job.unlink()
    yield f"Finished! Your video is here:\n{result}"


with gr.Blocks(title="Dialogue Enhancer") as ui:
    gr.Markdown("# Dialogue Enhancer\nRuns on your PC. Nothing is uploaded to the internet.")
    gr.Markdown(hardware())
    mode = gr.Radio(list(MODES), value=list(MODES)[0], label="Mode")
    path = gr.Textbox(label="Paste the video's file path (best for big movies)")
    upload = gr.File(label="...or drop a smaller video here", type="filepath")
    with gr.Row():
        music = gr.Slider(0, 1, value=0.5, step=0.05, label="Music and effects volume")
        noise = gr.Slider(5, 100, value=30, step=5, label="Noise removal strength")
    minute = gr.Number(value=10, minimum=0, label="Preview 1 minute starting at (minute)")
    with gr.Row():
        b1 = gr.Button("1. Preview")
        b2 = gr.Button("2. Enhance full movie", variant="primary")
    with gr.Row():
        before = gr.Audio(label="Before", type="filepath")
        after = gr.Audio(label="After", type="filepath")
    status = gr.Textbox(label="Progress", lines=10)
    b1.click(preview, [upload, path, minute, music, noise, mode], [before, after, status],
             concurrency_id="job", concurrency_limit=1)
    b2.click(full, [upload, path, music, noise, mode], status,
             concurrency_id="job", concurrency_limit=1)

if __name__ == "__main__":
    password = os.getenv("APP_PASSWORD")
    if not password:
        print("No APP_PASSWORD set. Fine for local use, but do NOT open a Cloudflare Tunnel to this.")
    ui.queue().launch(server_name="127.0.0.1", server_port=7860, inbrowser=True,
                      auth=("admin", password) if password else None)
