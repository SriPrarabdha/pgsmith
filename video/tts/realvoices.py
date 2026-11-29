"""Casting round 2: real human reference voices (openly licensed, consenting speakers) cloned by the strongest models.

    .venv-breeze/bin/python realvoices.py refs      # copy refs, transcribe them with Whisper large-v3-turbo
    .venv-voxcpm/bin/python realvoices.py voxcpm    # VoxCPM2 "ultimate cloning" (reference + transcript)
    .venv-breeze/bin/python realvoices.py drama3    # Drama 3 (server on :8091)
Output: ../public/casting2/raw/*.wav, ../public/casting2/refs.json, ../public/casting2/takes.json
"""
from __future__ import annotations

import json
import pathlib
import shutil
import sys

import numpy as np
import soundfile as sf

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
V = HERE / "models/voices"
OUT = HERE.parent / "public/casting2"
RAW = OUT / "raw"
RAW.mkdir(parents=True, exist_ok=True)
REFS = OUT / "refs.json"
TAKES = OUT / "takes.json"

EXCERPT = ("This is a Flagsmith feature flag, evaluated inside Postgres. No SDK. No network call. Just SQL. "
           "Flip a flag in Flagsmith, and Postgres has it in under a second. Meet P G smith.")
SAY = {"Flagsmith": "Flag-smith", "Postgres": "Post-gres"}

# id: (source file, voice, licence)
VOICES = {
    "m-virtu": ("voice-donations/virtu_enhanced.wav", "male · voice donor", "CC0"),
    "m-oldnerd": ("voice-donations/oldNerd3_enhanced.wav", "male · voice donor", "CC0"),
    "m-librivox-bill": ("voice-zero/bill_boerst.wav", "male · LibriVox audiobook narrator", "CC0"),
    "m-kyutai-dev": ("unmute-prod-website/developer-1.mp3", "male · Kyutai 'developer' voice", "CC0"),
    "m-ears-p085": ("ears/p085/freeform_speech_01_enhanced.wav", "male · EARS studio, unscripted", "CC BY-NC 4.0"),
    "f-librivox-caro": ("voice-zero/caro_davy.wav", "female · LibriVox audiobook narrator", "CC0"),
    "f-donor-4b70": ("voice-donations/4b70_enhanced.wav", "female · voice donor", "CC0"),
    "f-ears-p062": ("ears/p062/freeform_speech_01_enhanced.wav", "female · EARS studio, unscripted", "CC BY-NC 4.0"),
    "f-ears-p106": ("ears/p106/freeform_speech_01_enhanced.wav", "female · EARS studio, unscripted", "CC BY-NC 4.0"),
    "f-expresso-narr": ("unmute-prod-website/ex04_narration_longform_00001.wav", "female · Expresso storytelling narrator", "CC BY-NC 4.0"),
}


def spoken(t):
    for a, b in SAY.items():
        t = t.replace(a, b)
    return t


def log(entry):
    data = json.loads(TAKES.read_text()) if TAKES.exists() else {}
    data[entry["id"]] = entry
    TAKES.write_text(json.dumps(data, indent=1))


def best(make, k):
    import judge
    top = None
    for i in range(k):
        w, sr = make(2000 + i)
        s = judge.score(w, sr, EXCERPT)
        key = (round(s["wer"], 3), -s["ovrl"])
        if top is None or key < top[0]:
            top = (key, w, sr, s)
        if s["wer"] == 0 and s["ovrl"] > 3.5:
            break
    return top[1], top[2], top[3]


def trim(w, sr):
    idx = np.where(np.abs(w) > 10 ** (-50 / 20))[0]
    return w[max(0, idx[0] - int(0.05 * sr)): idx[-1] + int(0.08 * sr)] if len(idx) else w


def run_refs():
    import librosa, torch
    from transformers import WhisperForConditionalGeneration, WhisperProcessor
    wd = HERE / "models/eval/whisper-large-v3-turbo"
    proc = WhisperProcessor.from_pretrained(wd)
    asr = WhisperForConditionalGeneration.from_pretrained(wd, torch_dtype=torch.float16).to("cuda").eval()
    refs = {}
    for vid, (src, desc, lic) in VOICES.items():
        w, sr = librosa.load(V / src, sr=None, mono=True)
        w = w[: int(sr * 15)]                      # at most 15 s of reference
        dst = OUT / "refs" / f"{vid}.wav"
        dst.parent.mkdir(exist_ok=True)
        sf.write(dst, w, sr)
        w16 = librosa.resample(w, orig_sr=sr, target_sr=16000)
        feats = proc(w16, sampling_rate=16000, return_tensors="pt").input_features.to("cuda", torch.float16)
        with torch.no_grad():
            ids = asr.generate(feats, language="en", task="transcribe", max_new_tokens=200)
        text = proc.batch_decode(ids, skip_special_tokens=True)[0].strip()
        refs[vid] = {"wav": str(dst), "text": text, "desc": desc, "licence": lic, "source": f"kyutai/tts-voices: {src}"}
        print(f"{vid:18} {len(w) / sr:4.1f}s  {text}", flush=True)
    REFS.write_text(json.dumps(refs, indent=1))


def run_voxcpm():
    from voxcpm import VoxCPM
    import torch
    m = VoxCPM.from_pretrained(str(HERE / "models/VoxCPM2"), load_denoiser=False)
    sr = m.tts_model.sample_rate
    refs = json.loads(REFS.read_text())
    for vid, r in refs.items():
        def make(seed):
            torch.manual_seed(seed)
            w = m.generate(text=spoken(EXCERPT), prompt_wav_path=r["wav"], prompt_text=r["text"], reference_wav_path=r["wav"],
                           cfg_value=2.0, inference_timesteps=10)
            return trim(np.asarray(w, dtype=np.float32).reshape(-1), sr), sr
        w, sr_, s = best(make, 3)
        sf.write(RAW / f"voxcpm2--{vid}.wav", w, sr_)
        log({"id": f"voxcpm2--{vid}", "model": "VoxCPM2", "voice": vid, "desc": r["desc"], "licence": r["licence"],
             "wer": s["wer"], "ovrl": s["ovrl"], "heard": s["hyp"]})
        print(f"voxcpm2 {vid:18} {len(w) / sr_:5.1f}s WER {s['wer']:.2f} OVRL {s['ovrl']:.2f}", flush=True)


def run_drama3():
    import base64, io, urllib.request
    refs = json.loads(REFS.read_text())

    def speak(text, r, seed):
        body = {"model": "models/drama-3", "input": text, "voice": "default",
                "ref_audio": "data:audio/wav;base64," + base64.b64encode(pathlib.Path(r["wav"]).read_bytes()).decode(),
                "ref_text": r["text"], "response_format": "wav", "seed": seed}
        rq = urllib.request.Request("http://127.0.0.1:8091/v1/audio/speech", data=json.dumps(body).encode(),
                                    headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(rq, timeout=600) as resp:
            w, sr = sf.read(io.BytesIO(resp.read()), dtype="float32")
        w = w.mean(axis=1) if w.ndim > 1 else w
        return trim(w, sr), sr

    for vid, r in refs.items():
        w, sr, s = best(lambda seed: speak(spoken(EXCERPT), r, seed), 3)
        sf.write(RAW / f"drama3--{vid}.wav", w, sr)
        log({"id": f"drama3--{vid}", "model": "Fish Audio Drama 3", "voice": vid, "desc": r["desc"], "licence": r["licence"],
             "wer": s["wer"], "ovrl": s["ovrl"], "heard": s["hyp"]})
        print(f"drama3 {vid:18} {len(w) / sr:5.1f}s WER {s['wer']:.2f} OVRL {s['ovrl']:.2f}", flush=True)


if __name__ == "__main__":
    {"refs": run_refs, "voxcpm": run_voxcpm, "drama3": run_drama3}[sys.argv[1]]()
