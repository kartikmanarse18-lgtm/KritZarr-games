# Voice Studio

Script with characters and expressions in, one WAV file out. Uses Qwen3-TTS (Apache 2.0).

## Setup
1. Copy the `voice_studio` folder into your repository and commit it.
2. With GitHub Pages on your domain, the editor is at `https://YOUR-DOMAIN/voice_studio/`.
3. Open `Voice_Studio.ipynb` in Google Colab. Set Runtime > Change runtime type > T4 GPU.
4. Run all, then upload your script when asked. `audio.wav` downloads at the end.

## Script format
- `@Name = preset: Ryan | style` (same voice every time; English presets: Ryan, Aiden)
- `@Name = design: description of the voice | style` (any voice; may vary a little between lines)
- `Name [expression]: words`
- `[pause 1.5]` (seconds)

Hindi is not supported by this model. Do not imitate a real person without permission.
