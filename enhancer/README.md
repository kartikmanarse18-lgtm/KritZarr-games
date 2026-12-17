# Dialogue Enhancer

Noise removal and clearer dialogue for long videos, on a CPU. Uses Demucs, DeepFilterNet and FFmpeg.

> Status: untested first draft. None of this code has been run yet. Try a 1-minute preview first.

## Setup

Python 3.11:

```bash
pip install -r requirements-web.txt
python webui.py
```

Open http://127.0.0.1:7860, paste the path to a video, preview 1 minute, then enhance the full movie. Results are saved in `jobs/`. The first run downloads the models.

Command line, without the web page: `python auto.py "movie.mp4"`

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

- `webui.py`: web page with preview and full-movie processing
- `auto.py`: Demucs + DeepFilterNet pipeline, resumable
- `app.py`: shared helpers, plus an older, simpler preset app (`pip install -r requirements.txt`)
