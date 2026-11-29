"""Casting round 3: the two voices the user liked, cloned as closely as possible.

    .venv-voxcpm/bin/python improve.py voxcpm   # VoxCPM2, 25 diffusion steps
    .venv-breeze/bin/python improve.py drama3   # Drama 3 (server on :8091)
Six takes per voice; takes with any word error are dropped, then the take whose CAM++ speaker embedding is
closest to the original recording wins (DNSMOS breaks ties). Output: ../public/casting3/raw + takes.json
"""
import json, pathlib, sys
import numpy as np, soundfile as sf

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import judge  # noqa: E402
from realvoices import EXCERPT, spoken, trim  # noqa: E402

OUT = HERE.parent / "public/casting3"
(OUT / "raw").mkdir(parents=True, exist_ok=True)
REFS = json.loads((HERE.parent / "public/casting2/refs.json").read_text())
VOICES = ["m-kyutai-dev", "m-ears-p085-long"]
# p085: the clean 10 s clip drives the acoustics (prompt); the 25 s session excerpt adds identity (reference)
PROMPT = {"m-ears-p085-long": "m-ears-p085"}
K = 6


def pick(make, ref_wav):
    top = None
    for i in range(K):
        w, sr = make(3000 + i)
        s = judge.score(w, sr, EXCERPT)
        sim = judge.similarity(w, sr, ref_wav)
        key = (s["wer"] > 0.02, -(sim + 0.15 * s["ovrl"]))   # sound like the person, and stay clean
        if top is None or key < top[0]:
            top = (key, w, sr, {**s, "sim": sim})
    return top[1], top[2], top[3]


def save(model, vid, w, sr, s):
    sf.write(OUT / "raw" / f"{model}--{vid}.wav", w, sr)
    p = OUT / "takes.json"
    d = json.loads(p.read_text()) if p.exists() else {}
    d[f"{model}--{vid}"] = {"wer": s["wer"], "ovrl": round(s["ovrl"], 2), "sim": round(s["sim"], 3), "heard": s["hyp"]}
    p.write_text(json.dumps(d, indent=1))
    print(f"{model} {vid:18} {len(w) / sr:5.1f}s  similarity {s['sim']:.3f}  WER {s['wer']:.2f}  OVRL {s['ovrl']:.2f}", flush=True)


def run_voxcpm():
    import torch
    from voxcpm import VoxCPM
    m = VoxCPM.from_pretrained(str(HERE / "models/VoxCPM2"), load_denoiser=False)
    sr = m.tts_model.sample_rate
    for vid in VOICES:
        r = REFS[vid]

        def make(seed):
            torch.manual_seed(seed)
            pr = REFS[PROMPT.get(vid, vid)]
            w = m.generate(text=spoken(EXCERPT), prompt_wav_path=pr["wav"], prompt_text=pr["text"], reference_wav_path=r["wav"],
                           cfg_value=2.0, inference_timesteps=25)
            return trim(np.asarray(w, dtype=np.float32).reshape(-1), sr), sr
        save("voxcpm2", vid, *pick(make, REFS[PROMPT.get(vid, vid)]["wav"]))


def run_drama3():
    import base64, io, urllib.request
    for vid in VOICES:
        r = REFS[PROMPT.get(vid, vid)]          # one reference only: use the clean clip
        b64 = base64.b64encode(pathlib.Path(r["wav"]).read_bytes()).decode()

        def make(seed):
            body = {"model": "models/drama-3", "input": spoken(EXCERPT), "voice": "default", "ref_audio": "data:audio/wav;base64," + b64,
                    "ref_text": r["text"], "response_format": "wav", "seed": seed}
            rq = urllib.request.Request("http://127.0.0.1:8091/v1/audio/speech", data=json.dumps(body).encode(),
                                        headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(rq, timeout=600) as resp:
                w, sr = sf.read(io.BytesIO(resp.read()), dtype="float32")
            w = w.mean(axis=1) if w.ndim > 1 else w
            return trim(w, sr), sr
        save("drama3", vid, *pick(make, r["wav"]))


if __name__ == "__main__":
    if sys.argv[1] != "ming":
        {"voxcpm": run_voxcpm, "drama3": run_drama3}[sys.argv[1]]()


def run_ming():
    import torch, gen_ming as gm
    m = gm.load()
    sr = m.sample_rate
    for vid in VOICES:
        pr = REFS[PROMPT.get(vid, vid)]          # Ming clones from one prompt clip (+ its transcript)

        def make(seed):
            torch.manual_seed(seed)
            w = m.synthesize(task="TTS", text=spoken(EXCERPT), language_id="English", prompt_wav_path=pr["wav"],
                             prompt_text=pr["text"], use_spk_emb=True, max_length=400)
            return trim(gm.to_np(w), sr), sr
        save("ming", vid, *pick(make, pr["wav"]))


if __name__ == "__main__" and sys.argv[1] == "ming":
    run_ming()
