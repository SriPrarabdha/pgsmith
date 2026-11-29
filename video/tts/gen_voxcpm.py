"""Voice-over with VoxCPM2 (OpenBMB, Apache-2.0), cloning a real voice from public/casting2/refs.json.

    .venv-voxcpm/bin/python gen_voxcpm.py --voice m-kyutai-dev --tag vx-kyutai [--takes 3] [--only a,b]
    .venv-voxcpm/bin/python gen_voxcpm.py --voice m-ears-p085-long --prompt m-ears-p085 --tag vx-p085
Each sentence: TAKES takes at 25 diffusion steps; takes with word errors (Whisper) are dropped, then the one
closest to the real speaker (CAM++ similarity) and cleanest (DNSMOS) wins. Output: public/vo-<tag>/*.wav and
src/data/vo-<tag>.json (scene timings).
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

import numpy as np
import soundfile as sf
import torch

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import judge  # noqa: E402

LINES = json.loads((HERE.parent / "script/vo.json").read_text())
REFS = {**json.loads((HERE.parent / "public/casting2/refs.json").read_text()),
        **json.loads((HERE.parent / "public/casting4/refs.json").read_text())}
SAY = {"Flagsmith": "Flag-smith", "Postgres": "Post-gres", "Supabase": "Soopa-base", "And it's fast:": "And it is fast,"}


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def spoken(t):
    for a, b in SAY.items():
        t = t.replace(a, b)
    return t


def sentences(text):
    """sentences, with short ones (< 40 chars) grouped with their neighbour: tiny fragments clone badly"""
    parts = [p for p in re.split(r"(?<=[.?!])\s+(?=[A-Z])", text.strip()) if p]
    units = []
    for p in parts:
        if units and (len(units[-1]) < 40 or len(p) < 20):
            units[-1] = units[-1] + " " + p
        else:
            units.append(p)
    return units


def trim(w, sr):
    idx = np.where(np.abs(w) > 10 ** (-50 / 20))[0]
    return w[max(0, idx[0] - int(0.05 * sr)): idx[-1] + int(0.08 * sr)] if len(idx) else w


def main():
    from voxcpm import VoxCPM
    voice, tag, takes = arg("--voice"), arg("--tag"), int(arg("--takes", 3))
    ref, prompt = REFS[voice], REFS[arg("--prompt", voice)]
    m = VoxCPM.from_pretrained(str(HERE / "models/VoxCPM2"), load_denoiser=False)
    sr = m.tts_model.sample_rate
    out = HERE.parent / f"public/vo-{tag}"
    out.mkdir(parents=True, exist_ok=True)
    meta_path = HERE.parent / f"src/data/vo-{tag}.json"
    only = set(arg("--only").split(",")) if arg("--only") else None
    meta = json.loads(meta_path.read_text()) if (only and meta_path.exists()) else {}
    log = []
    for ln in LINES:
        if only and ln["id"] not in only:
            continue
        parts, sents = [], sentences(ln["text"])
        for j, sent in enumerate(sents):
            top = None
            for k in range(takes):
                torch.manual_seed(4000 + k)
                w = m.generate(text=spoken(sent), prompt_wav_path=prompt["wav"], prompt_text=prompt["text"],
                               reference_wav_path=ref["wav"], cfg_value=2.0, inference_timesteps=25)
                w = trim(np.asarray(w, dtype=np.float32).reshape(-1), sr)
                s = judge.score(w, sr, sent)
                sim = judge.similarity(w, sr, prompt["wav"])
                key = (s["wer"] > 0.02, -(sim + 0.15 * s["ovrl"]))
                if top is None or key < top[0]:
                    top = (key, w, {**s, "sim": sim})
            log.append({"line": ln["id"], "sentence": sent, "wer": top[2]["wer"], "sim": round(top[2]["sim"], 3),
                        "ovrl": round(top[2]["ovrl"], 2), "heard": top[2]["hyp"]})
            parts.append(top[1])
            if j < len(sents) - 1:
                parts.append(np.zeros(int((0.18 if sent.endswith((".", "!")) else 0.26) * sr), dtype=np.float32))
        wav = np.concatenate(parts)
        sf.write(out / f"{ln['id']}.wav", wav, sr)
        meta[ln["id"]] = {"file": f"{out.name}/{ln['id']}.wav", "seconds": round(len(wav) / sr, 3), "text": ln["text"]}
        print(f"{ln['id']:>9} {len(wav) / sr:6.2f}s", flush=True)
    meta_path.write_text(json.dumps(meta, indent=1))
    (out / "_takes.json").write_text(json.dumps(log, indent=1))
    print("total", round(sum(v["seconds"] for v in meta.values()), 1), "s;",
          sum(1 for x in log if x["wer"] > 0.02), "of", len(log), "sentences with word errors; mean similarity",
          round(float(np.mean([x["sim"] for x in log])), 3))


if __name__ == "__main__":
    main()
