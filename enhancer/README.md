# Dialogue Enhancer

Noise removal and clearer dialogue for long videos, on a PC. Uses Demucs, DeepFilterNet and FFmpeg.

> Status: Fast mode has been run end to end on a test clip (chunking, parallel chunks, join, mastering). Best mode (Demucs) has not been run yet. Try a 1-minute preview first.

## Modes

| Mode | What it does | Speed |
| --- | --- | --- |
| Best quality | Demucs splits voice from music/effects, DeepFilterNet cleans the voice, then everything is remixed | Slow on CPU, much faster on an NVIDIA GPU |
| Fast | DeepFilterNet on the whole mix, then voice EQ and compression | Many times faster, runs several chunks in parallel |

Both modes cut the audio into 5-minute chunks, can be stopped and resumed (run again and finished chunks are skipped), then join the chunks and normalise loudness once. The video stream is copied, not re-encoded.

## Setup

**Windows:** install Python 3.11 (tick "Add to PATH"), then double-click `run.bat`. It creates a virtual environment, installs the right packages (GPU build if an NVIDIA card is found) and opens the page.

**Manual:**

```bash
pip install -r requirements-web.txt   # CPU only
pip install -r requirements-gpu.txt   # NVIDIA GPU
python webui.py
```

Open http://127.0.0.1:7860, paste the path to a video, preview 1 minute, then enhance the full movie. Results are saved in `jobs/`. The first run downloads the models.

Command line, without the web page: `python auto.py "movie.mp4" best` (or `fast`).

Tuning (top of `auto.py`): `WORKERS` sets how many chunks run at once (0 = automatic), `DEVICE` can force `cpu` or `cuda`, `NR_DB` is noise-reduction strength, `MUSIC` is music/effects volume in Best mode.

## Remote access with Cloudflare Tunnel

Set a password first (username is `admin`) and confirm the page asks you to log in:

```bash
# Mac/Linux
APP_PASSWORD="a-long-password" python3 webui.py
```

```powershell
# Windows PowerShell
$env:APP_PASSWORD="a-long-password"
python webui.py
```

Then, in a second terminal: `cloudflared tunnel --url http://localhost:7860`

Anyone who logs in can point the app at files on your PC. Keep the password private.

## Files

- `run.bat`: Windows one-click launcher
- `webui.py`: web page with mode choice, preview and full-movie processing
- `auto.py`: chunked pipeline (best and fast modes), resumable, GPU-aware
- `app.py`: shared helpers, plus an older, simpler preset app (`pip install -r requirements.txt`)
