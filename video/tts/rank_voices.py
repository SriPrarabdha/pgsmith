"""Rank candidate human reference voices (kyutai/tts-voices) for cloning: English, clean, and a gender mix.

    .venv-breeze/bin/python rank_voices.py   -> models/voices/ranked.json
For each clip: duration, DNSMOS (recording quality), Whisper base.en transcript and mean token log-prob
(confident English transcription ~ English speech), and median pitch (F0) as a rough voice-register tag.
"""
import json, pathlib
import numpy as np, librosa, torch
from speechmos import dnsmos
from transformers import WhisperForConditionalGeneration, WhisperProcessor

HERE = pathlib.Path(__file__).resolve().parent
V = HERE / "models/voices"
WD = HERE / "models/eval/whisper-base.en"
proc = WhisperProcessor.from_pretrained(WD)
asr = WhisperForConditionalGeneration.from_pretrained(WD).to("cuda").eval()

FRENCH = {"degaulle-2.wav", "developpeuse-3.wav", "fabieng-enhanced-v2.wav"}
cands = sorted(V.glob("voice-donations/*_enhanced.wav")) + sorted(V.glob("voice-zero/*.wav")) \
    + [p for p in sorted(V.glob("unmute-prod-website/*")) if p.suffix in (".wav", ".mp3") and p.name not in FRENCH] \
    + sorted(V.glob("alba-mackenna/*.wav")) + sorted(V.glob("ears/*/freeform_speech_01_enhanced.wav")) \
    + sorted(V.glob("expresso/*.wav"))

out = []
for p in cands:
    w, _ = librosa.load(p, sr=16000, mono=True)
    w = w[: 16000 * 25]
    if len(w) < 16000 * 4:
        continue
    f = proc(w[: 16000 * 30], sampling_rate=16000, return_tensors="pt").input_features.to("cuda")
    with torch.no_grad():
        g = asr.generate(f, max_new_tokens=200, return_dict_in_generate=True, output_scores=True)
    lp = [torch.log_softmax(s[0].float(), -1).max().item() for s in g.scores]
    text = proc.batch_decode(g.sequences, skip_special_tokens=True)[0].strip()
    d = dnsmos.run(w, 16000, return_df=False)
    f0, vflag, _ = librosa.pyin(w[: 16000 * 12], fmin=60, fmax=400, sr=16000)
    f0 = float(np.nanmedian(f0)) if np.any(~np.isnan(f0)) else 0.0
    out.append({"path": str(p.relative_to(V)), "seconds": round(len(w) / 16000, 1), "ovrl": round(d["ovrl_mos"], 2),
                "sig": round(d["sig_mos"], 2), "bak": round(d["bak_mos"], 2), "logprob": round(float(np.mean(lp)), 3),
                "f0": round(f0), "text": text})
    print(f"{out[-1]['path']:60} {out[-1]['seconds']:5}s OVRL {out[-1]['ovrl']:.2f} lp {out[-1]['logprob']:.2f} f0 {out[-1]['f0']:3}  {text[:60]}", flush=True)
(V / "ranked.json").write_text(json.dumps(out, indent=1))
