"""Casting round 4: voices like the Kyutai "developer" (ranked by rank_voices + likeness), cloned by VoxCPM2, Drama 3 and Ming.

    .venv-breeze/bin/python round4.py refs  |  .venv-voxcpm/bin/python round4.py voxcpm
    .venv-ming/bin/python   round4.py ming  |  .venv-breeze/bin/python round4.py drama3   (server on :8091)
"""
import json, pathlib, sys
import numpy as np, soundfile as sf

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from realvoices import EXCERPT, spoken, trim  # noqa: E402

V = HERE / "models/voices"
OUT = HERE.parent / "public/casting4"
(OUT / "raw").mkdir(parents=True, exist_ok=True)
(OUT / "refs").mkdir(parents=True, exist_ok=True)
REFS_P = OUT / "refs.json"
K = 4
PICKS = {  # id: (file in kyutai/tts-voices, label, licence)
    "ears-p074": ("ears/p074/freeform_speech_01_enhanced.wav", "EARS speaker p074", "CC BY-NC 4.0"),
    "ears-p091": ("ears/p091/freeform_speech_01_enhanced.wav", "EARS speaker p091", "CC BY-NC 4.0"),
    "ears-p009": ("ears/p009/freeform_speech_01_enhanced.wav", "EARS speaker p009", "CC BY-NC 4.0"),
    "ears-p001": ("ears/p001/freeform_speech_01_enhanced.wav", "EARS speaker p001", "CC BY-NC 4.0"),
    "ears-p042": ("ears/p042/freeform_speech_01_enhanced.wav", "EARS speaker p042", "CC BY-NC 4.0"),
    "ears-p088": ("ears/p088/freeform_speech_01_enhanced.wav", "EARS speaker p088", "CC BY-NC 4.0"),
    "donor-jeremy": ("voice-donations/Jeremy_Q_enhanced.wav", "Donor “Jeremy_Q”", "CC0"),
    "donor-dwp": ("voice-donations/dwp_enhanced.wav", "Donor “dwp”", "CC0"),
}


def pick(make, ref_wav):
    import judge
    top = None
    for i in range(K):
        w, sr = make(5000 + i)
        s = judge.score(w, sr, EXCERPT)
        sim = judge.similarity(w, sr, ref_wav)
        key = (s["wer"] > 0.02, -(sim + 0.15 * s["ovrl"]))
        if top is None or key < top[0]:
            top = (key, w, sr, {**s, "sim": sim})
    return top[1], top[2], top[3]


def save(model, vid, w, sr, s):
    peak = float(np.abs(w).max())
    if peak > 0.999:
        w = w * (0.98 / peak)
    sf.write(OUT / "raw" / f"{model}--{vid}.wav", w, sr)
    p = OUT / "takes.json"
    d = json.loads(p.read_text()) if p.exists() else {}
    d[f"{model}--{vid}"] = {"wer": s["wer"], "ovrl": round(s["ovrl"], 2), "sim": round(s["sim"], 3), "heard": s["hyp"]}
    p.write_text(json.dumps(d, indent=1))
    print(f"{model:7} {vid:13} {len(w) / sr:5.1f}s  similarity {s['sim']:.3f}  WER {s['wer']:.2f}  OVRL {s['ovrl']:.2f}", flush=True)


def run_refs():
    import librosa, torch
    from transformers import WhisperForConditionalGeneration, WhisperProcessor
    wd = HERE / "models/eval/whisper-large-v3-turbo"
    proc = WhisperProcessor.from_pretrained(wd)
    asr = WhisperForConditionalGeneration.from_pretrained(wd, torch_dtype=torch.float16).to("cuda").eval()
    refs = {}
    for vid, (src, label, lic) in PICKS.items():
        w, sr = librosa.load(V / src, sr=None, mono=True)
        dst = OUT / "refs" / f"{vid}.wav"
        sf.write(dst, w, sr)
        feats = proc(librosa.resample(w, orig_sr=sr, target_sr=16000), sampling_rate=16000, return_tensors="pt").input_features.to("cuda", torch.float16)
        with torch.no_grad():
            text = proc.batch_decode(asr.generate(feats, language="en", task="transcribe", max_new_tokens=200), skip_special_tokens=True)[0].strip()
        refs[vid] = {"wav": str(dst), "text": text, "label": label, "licence": lic, "source": f"kyutai/tts-voices: {src}"}
        print(f"{vid:13} {text}", flush=True)
    REFS_P.write_text(json.dumps(refs, indent=1))


def run_voxcpm():
    import torch
    from voxcpm import VoxCPM
    m = VoxCPM.from_pretrained(str(HERE / "models/VoxCPM2"), load_denoiser=False)
    sr = m.tts_model.sample_rate
    for vid, r in json.loads(REFS_P.read_text()).items():
        def make(seed):
            torch.manual_seed(seed)
            w = m.generate(text=spoken(EXCERPT), prompt_wav_path=r["wav"], prompt_text=r["text"], reference_wav_path=r["wav"],
                           cfg_value=2.0, inference_timesteps=25)
            return trim(np.asarray(w, dtype=np.float32).reshape(-1), sr), sr
        save("voxcpm2", vid, *pick(make, r["wav"]))


def run_ming():
    import torch, gen_ming as gm
    m = gm.load()
    sr = m.sample_rate
    for vid, r in json.loads(REFS_P.read_text()).items():
        def make(seed):
            torch.manual_seed(seed)
            w = m.synthesize(task="TTS", text=spoken(EXCERPT), language_id="English", prompt_wav_path=r["wav"],
                             prompt_text=r["text"], use_spk_emb=True, max_length=400)
            return trim(gm.to_np(w), sr), sr
        save("ming", vid, *pick(make, r["wav"]))


def run_drama3():
    import base64, io, urllib.request
    for vid, r in json.loads(REFS_P.read_text()).items():
        b64 = base64.b64encode(pathlib.Path(r["wav"]).read_bytes()).decode()

        def make(seed):
            body = {"model": "models/drama-3", "input": spoken(EXCERPT), "voice": "default", "ref_audio": "data:audio/wav;base64," + b64,
                    "ref_text": r["text"], "response_format": "wav", "seed": seed}
            rq = urllib.request.Request("http://127.0.0.1:8091/v1/audio/speech", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(rq, timeout=600) as resp:
                w, sr = sf.read(io.BytesIO(resp.read()), dtype="float32")
            return trim(w.mean(axis=1) if w.ndim > 1 else w, sr), sr
        save("drama3", vid, *pick(make, r["wav"]))


if __name__ == "__main__":
    {"refs": run_refs, "voxcpm": run_voxcpm, "ming": run_ming, "drama3": run_drama3}[sys.argv[1]]()
