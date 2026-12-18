#!/usr/bin/env python3
"""Automatic dialogue enhancer for PC.

Two modes:
  best  Demucs (separates voice from music/effects) -> DeepFilterNet -> remix -> loudnorm
  fast  DeepFilterNet only -> voice EQ/compression -> loudnorm  (many times faster)

Uses an NVIDIA GPU for Demucs automatically when PyTorch can see one.
Several chunks are processed at the same time when the PC has enough CPU cores.

Usage: python auto.py "movie.mp4" [best|fast]
Stopped halfway? Run the same command again; finished chunks are skipped.
Keep app.py in the same folder.
"""
import os
import shutil
import subprocess
import sys
import time
import wave
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from app import FF, RATE, model_path

CHUNK = 300      # seconds per chunk
LEAD = 2         # seconds of context before each chunk, trimmed off afterwards
MUSIC = 0.5      # music/effects level, 0.5 is about -6 dB (best mode only)
NR_DB = 30       # DeepFilterNet max noise reduction on the voice track
MODE = "best"    # "best" or "fast"
DEVICE = "auto"  # "auto", "cuda" or "cpu" (Demucs only)
WORKERS = 0      # chunks processed at once, 0 = choose automatically


def run(cmd, env=None):
    r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, env=env,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode:
        raise RuntimeError(r.stderr.decode(errors="replace")[-800:])


def detect_device():
    if DEVICE != "auto":
        return DEVICE
    try:
        import torch
        return "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


def pick_workers(device):
    if WORKERS > 0:
        return WORKERS
    cores = os.cpu_count() or 2
    if MODE == "fast":
        return max(1, min(8, cores // 2))   # DeepFilterNet barely uses more than one core
    if device == "cuda":
        return 1                            # one chunk already keeps the GPU busy
    return 2 if cores >= 12 else 1          # Demucs on CPU already uses every core


def frames(path):
    with wave.open(str(path)) as w:
        return w.getnframes()


def cut_piece(raw, piece, start, pre, keep):
    with wave.open(str(raw)) as r, wave.open(str(piece), "wb") as w:
        w.setparams(r.getparams())
        r.setpos(start - pre)
        w.writeframes(r.readframes(pre + keep))


def process_chunk(raw, done, work, index, total, model, device, threads):
    start = index * CHUNK * RATE
    keep = min(CHUNK * RATE, total - start)
    pre = min(LEAD * RATE, start)
    t = work / f"tmp_{index:04}"
    shutil.rmtree(t, ignore_errors=True)
    t.mkdir()

    piece = t / "piece.wav"
    cut_piece(raw, piece, start, pre, keep)
    trim = f"apad,atrim=start_sample={pre}:end_sample={pre + keep},asetpts=N/SR/TB"
    voice_chain = ("highpass=f=70,equalizer=f=2800:t=q:w=1:g=3,"
                   "acompressor=threshold=0.1:ratio=2.5:makeup=1.5,")
    mixed = t / "mixed.wav"

    if MODE == "fast":
        mono = t / "voice.wav"
        run([FF, "-y", "-i", str(piece), "-ac", "1", "-ar", str(RATE),
             "-c:a", "pcm_s16le", str(mono)])
        run([model, "-D", "--atten-lim-db", str(NR_DB), "-o", str(t / "clean"), str(mono)])
        run([FF, "-y", "-i", str(t / "clean" / "voice.wav"), "-af",
             voice_chain + "pan=stereo|c0=c0|c1=c0," + trim,
             "-ar", str(RATE), "-c:a", "pcm_s16le", str(mixed)])
    else:
        env = {**os.environ, "OMP_NUM_THREADS": str(threads), "MKL_NUM_THREADS": str(threads)}
        run([sys.executable, "-m", "demucs", "--two-stems", "vocals", "-n", "htdemucs",
             "-d", device, "-o", str(t / "sep"), str(piece)], env=env)
        stems = t / "sep" / "htdemucs" / "piece"

        voice = t / "voice.wav"
        run([FF, "-y", "-i", str(stems / "vocals.wav"), "-ac", "1", "-ar", str(RATE),
             "-c:a", "pcm_s16le", str(voice)])
        run([model, "-D", "--atten-lim-db", str(NR_DB), "-o", str(t / "clean"), str(voice)])

        graph = (
            f"[0:a]aresample={RATE},{voice_chain}"
            "aformat=channel_layouts=mono,pan=stereo|c0=c0|c1=c0[v];"
            f"[1:a]aresample={RATE},aformat=channel_layouts=stereo,volume={MUSIC}[m];"
            "[v][m]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.95:level=false,"
            f"{trim}[out]"
        )
        run([FF, "-y", "-i", str(t / "clean" / "voice.wav"), "-i", str(stems / "no_vocals.wav"),
             "-filter_complex", graph, "-map", "[out]", "-ar", str(RATE),
             "-c:a", "pcm_s16le", str(mixed)])

    mixed.replace(done)
    shutil.rmtree(t, ignore_errors=True)


def main(video):
    src = Path(video).resolve()
    if not src.is_file():
        sys.exit(f"File not found: {src}")
    work = src.with_name(f"{src.stem}_{src.stat().st_size}_{MODE}_work")
    work.mkdir(exist_ok=True)
    model = model_path(lambda f, m: print(m))
    device = detect_device() if MODE == "best" else "cpu"
    workers = pick_workers(device)
    threads = max(1, (os.cpu_count() or 2) // workers)
    print(f"Mode: {MODE} | device: {device} | chunks at once: {workers}", flush=True)

    raw = work / "raw.wav"
    if not raw.exists():
        print("Extracting audio...", flush=True)
        part = work / "raw_part.wav"
        run([FF, "-y", "-i", str(src), "-map", "0:a:0", "-vn", "-ac", "2", "-ar", str(RATE),
             "-c:a", "pcm_s16le", str(part)])
        part.replace(raw)

    total = frames(raw)
    count = -(-total // (CHUNK * RATE))
    parts = [work / f"done_{i:04}.wav" for i in range(count)]
    todo = [i for i, p in enumerate(parts) if not p.exists()]
    began, finished = time.time(), 0
    print(f"{len(todo)} of {count} chunks to process", flush=True)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = {pool.submit(process_chunk, raw, parts[i], work, i, total, model, device, threads): i
                for i in todo}
        for job in as_completed(jobs):
            job.result()   # raises if a chunk failed; finished chunks are kept for the next run
            finished += 1
            left = (time.time() - began) / finished * (len(todo) - finished)
            print(f"Chunk {jobs[job] + 1}/{count} done ({finished}/{len(todo)}). "
                  f"About {left / 60:.0f} min left", flush=True)

    print("Joining and mastering...", flush=True)
    joined = work / "joined.wav"
    with wave.open(str(joined), "wb") as out:
        for n, p in enumerate(parts):
            with wave.open(str(p)) as r:
                if n == 0:
                    out.setparams(r.getparams())
                out.writeframes(r.readframes(r.getnframes()))

    final = work / "final.mkv"
    run([FF, "-y", "-i", str(src), "-i", str(joined), "-map", "0:v:0?", "-map", "1:a",
         "-c:v", "copy", "-af", f"loudnorm=I=-16:TP=-1.5:LRA=11,aresample={RATE}",
         "-c:a", "aac", "-b:a", "256k", str(final)])
    result = src.with_name(f"{src.stem}_enhanced.mkv")
    n = 2
    while result.exists():
        result = src.with_name(f"{src.stem}_enhanced_{n}.mkv")
        n += 1
    final.replace(result)
    shutil.rmtree(work)
    print(f"Finished: {result}", flush=True)


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3) or (len(sys.argv) == 3 and sys.argv[2] not in ("best", "fast")):
        sys.exit('Usage: python auto.py "movie.mp4" [best|fast]')
    if len(sys.argv) == 3:
        MODE = sys.argv[2]
    main(sys.argv[1])
