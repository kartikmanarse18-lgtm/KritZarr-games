#!/usr/bin/env python3
"""Automatic CPU dialogue enhancer: Demucs -> DeepFilterNet -> remix -> loudnorm.

Usage: python auto.py "movie.mp4"
Stopped halfway? Run the same command again; finished chunks are skipped.
Keep app.py in the same folder.
"""
import shutil
import sys
import time
import wave
from pathlib import Path

from app import FF, RATE, model_path, run

CHUNK = 300      # seconds per chunk
LEAD = 2         # seconds of context before each chunk, trimmed off afterwards
MUSIC = 0.5      # music/effects level, 0.5 is about -6 dB
NR_DB = 30       # DeepFilterNet max noise reduction on the voice track


def frames(path):
    with wave.open(str(path)) as w:
        return w.getnframes()


def process_chunk(raw, done, work, index, total, model):
    start = index * CHUNK * RATE
    keep = min(CHUNK * RATE, total - start)
    pre = min(LEAD * RATE, start)
    t = work / "current"
    shutil.rmtree(t, ignore_errors=True)
    t.mkdir()

    piece = t / "piece.wav"
    with wave.open(str(raw)) as r, wave.open(str(piece), "wb") as w:
        w.setparams(r.getparams())
        r.setpos(start - pre)
        w.writeframes(r.readframes(pre + keep))

    run([sys.executable, "-m", "demucs", "--two-stems", "vocals", "-n", "htdemucs",
         "-d", "cpu", "-o", str(t / "sep"), str(piece)])
    stems = t / "sep" / "htdemucs" / "piece"

    voice = t / "voice.wav"
    run([FF, "-y", "-i", str(stems / "vocals.wav"), "-ac", "1", "-ar", str(RATE),
         "-c:a", "pcm_s16le", str(voice)])
    run([model, "-D", "--atten-lim-db", str(NR_DB), "-o", str(t / "clean"), str(voice)])

    graph = (
        f"[0:a]aresample={RATE},highpass=f=70,"
        "equalizer=f=2800:t=q:w=1:g=3,acompressor=threshold=0.1:ratio=2.5:makeup=1.5,"
        "aformat=channel_layouts=mono,pan=stereo|c0=c0|c1=c0[v];"
        f"[1:a]aresample={RATE},aformat=channel_layouts=stereo,volume={MUSIC}[m];"
        "[v][m]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.95:level=false,"
        f"apad,atrim=start_sample={pre}:end_sample={pre + keep},asetpts=N/SR/TB[out]"
    )
    mixed = t / "mixed.wav"
    run([FF, "-y", "-i", str(t / "clean" / "voice.wav"), "-i", str(stems / "no_vocals.wav"),
         "-filter_complex", graph, "-map", "[out]", "-ar", str(RATE),
         "-c:a", "pcm_s16le", str(mixed)])
    mixed.replace(done)
    shutil.rmtree(t)


def main(video):
    src = Path(video).resolve()
    if not src.is_file():
        sys.exit(f"File not found: {src}")
    work = src.with_name(f"{src.stem}_{src.stat().st_size}_work")
    work.mkdir(exist_ok=True)
    model = model_path(lambda f, m: print(m))

    raw = work / "raw.wav"
    if not raw.exists():
        print("Extracting audio...")
        part = work / "raw_part.wav"
        run([FF, "-y", "-i", str(src), "-map", "0:a:0", "-vn", "-ac", "2", "-ar", str(RATE),
             "-c:a", "pcm_s16le", str(part)])
        part.replace(raw)

    total = frames(raw)
    count = -(-total // (CHUNK * RATE))
    parts = [work / f"done_{i:04}.wav" for i in range(count)]
    began, worked = time.time(), 0
    for i, done in enumerate(parts):
        if done.exists():
            continue
        print(f"Chunk {i + 1}/{count}...", flush=True)
        process_chunk(raw, done, work, i, total, model)
        worked += 1
        left = (time.time() - began) / worked * sum(not p.exists() for p in parts)
        print(f"  done. About {left / 60:.0f} min left", flush=True)

    print("Joining and mastering...")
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
    print(f"Finished: {result}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit('Usage: python auto.py "movie.mp4"')
    main(sys.argv[1])
