import gc, re, sys
import numpy as np

MODELS = {'preset': ('Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice', 'generate_custom_voice'),
          'design': ('Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign', 'generate_voice_design')}
PRESETS = ['Vivian', 'Serena', 'Uncle_Fu', 'Dylan', 'Eric', 'Ryan', 'Aiden', 'Ono_Anna', 'Sohee']

def parse(text):
    cast, items = {}, []
    for n, raw in enumerate(text.lstrip('\ufeff').splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        if m := re.fullmatch(r'@(\w+)\s*=\s*(preset|design)\s*:\s*([^|]+?)\s*(?:\|\s*(.*))?', line):
            name, mode, voice, style = m.groups()
            if mode == 'preset' and voice not in PRESETS:
                sys.exit(f'Line {n}: preset must be one of {", ".join(PRESETS)}')
            cast[name] = (mode, voice, style or '')
        elif m := re.fullmatch(r'\[pause\s+([\d.]+)\]', line):
            items.append(('pause', float(m[1])))
        elif m := re.fullmatch(r'(\w+)\s*(?:\[(.*?)\])?\s*:\s*(.+)', line):
            name, feel, speech = m.groups()
            if name not in cast:
                sys.exit(f'Line {n}: add "@{name} = ..." at the top')
            items.append(('line', name, feel or '', speech))
        else:
            sys.exit(f'Line {n}: cannot read "{line}"')
    if not any(i[0] == 'line' for i in items):
        sys.exit('The script has no spoken lines.')
    return cast, items

def generate(path, out='audio.wav', language='English', seed=7):
    import torch, soundfile
    from qwen_tts import Qwen3TTSModel
    cast, items = parse(open(path, encoding='utf-8').read())
    audio, rate = {}, 24000
    for mode, (model_id, method) in MODELS.items():   # one model in memory at a time
        todo = [(i, x) for i, x in enumerate(items) if x[0] == 'line' and cast[x[1]][0] == mode]
        if not todo:
            continue
        model = Qwen3TTSModel.from_pretrained(model_id, device_map='cuda:0',
                                              dtype=torch.float32, attn_implementation='sdpa')
        for i, (_, name, feel, speech) in todo:
            _, voice, style = cast[name]
            torch.manual_seed(seed + list(cast).index(name))
            how = '. '.join(p for p in (style, feel) if p)
            if mode == 'preset':
                args = dict(speaker=voice, instruct=how)
            else:
                args = dict(instruct='. '.join(p for p in (voice, how) if p))
            wavs, rate = getattr(model, method)(text=speech, language=language, **args)
            audio[i] = np.asarray(wavs[0], dtype=np.float32)
            print(f'{name}: {speech[:50]}')
        del model
        gc.collect()
        torch.cuda.empty_cache()
    parts = []
    for i, item in enumerate(items):
        if item[0] == 'pause':
            parts.append(np.zeros(int(item[1] * rate), np.float32))
        else:
            parts += [audio[i], np.zeros(int(0.35 * rate), np.float32)]
    soundfile.write(out, np.concatenate(parts), rate)
    return out
