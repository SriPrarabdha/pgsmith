"""Voice casting: the same ~15 s excerpt in several personas and models, so a person can pick the narrator.

Personas are written descriptions (no real person's voice is cloned). Breeze TTS 2 voices each persona
directly from its description; Drama 3 then speaks the excerpt in that designed voice (gen_drama3-style,
from a separate reference sentence); Ming adds its built-in voices.

    .venv-breeze/bin/python personas.py breeze        # Breeze clips + persona reference clips
    .venv-ming/bin/python   personas.py ming          # Ming built-in voices
    .venv-breeze/bin/python personas.py drama3        # needs the Drama 3 server on :8091
Output: ../public/casting/raw/*.wav and ../public/casting/takes.json
"""
from __future__ import annotations

import json
import pathlib
import sys

import numpy as np
import soundfile as sf

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parent / "public/casting/raw"
OUT.mkdir(parents=True, exist_ok=True)
LOG = HERE.parent / "public/casting/takes.json"

EXCERPT = ("This is a Flagsmith feature flag, evaluated inside Postgres. No SDK. No network call. Just SQL. "
           "Flip a flag in Flagsmith, and Postgres has it in under a second. Meet P G smith.")
REF_TEXT = ("I spent the last few weeks building something I'm really excited about. It lets your database "
            "read feature flags directly, and honestly, it changed how I ship.")
SAY = {"Flagsmith": "Flag-smith", "Postgres": "Post-gres"}

PERSONAS = {
    "keynote-us-m": "A confident American man in his thirties giving a product keynote on stage: polished, energetic "
                    "and clear, with a smile in his voice.",
    "engineer-us-f": "A warm, friendly American woman in her late twenties, a software engineer showing a teammate "
                     "something she built: natural, conversational and quietly excited.",
    "documentary-uk-m": "A calm British man in his forties with a deep, rich voice narrating a technology documentary: "
                        "measured, authoritative and unhurried.",
    "creator-us-f": "An upbeat young American woman making a fast-paced tech explainer video: energetic, playful, "
                    "expressive and fun.",
    "engineer-in-m": "A confident Indian man in his late twenties with a clear Indian English accent, presenting his "
                     "open-source project at a developer conference: warm, articulate and enthusiastic.",
    "presenter-uk-f": "A crisp, articulate British woman in her thirties presenting a tech product: confident, "
                      "polished and friendly.",
    "radio-us-m": "A smooth, low-voiced American man in his thirties with a relaxed late-night radio style: warm, "
                  "intimate and calm.",
    "founder-us-f": "An energetic American woman in her thirties, a startup founder pitching her product to "
                    "investors: persuasive, bright and confident.",
}


def spoken(t):
    for a, b in SAY.items():
        t = t.replace(a, b)
    return t


def log(entry):
    data = json.loads(LOG.read_text()) if LOG.exists() else {}
    data[entry["id"]] = entry
    LOG.write_text(json.dumps(data, indent=1))


def best(make, text, k):
    import judge
    top = None
    for i in range(k):
        w, sr = make(1000 + i)
        s = judge.score(w, sr, text)
        key = (round(s["wer"], 3), -s["ovrl"])
        if top is None or key < top[0]:
            top = (key, w, sr, s)
        if s["wer"] == 0 and s["ovrl"] > 3.45:
            break
    return top[1], top[2], top[3]


def run_breeze():
    import gen_breeze as gb
    for pid, desc in PERSONAS.items():
        # the persona speaking the excerpt, designed straight from its description
        w, sr, s = best(lambda seed: (gb.generate(spoken(EXCERPT), instruction=desc, seed=seed), gb.SR), EXCERPT, 4)
        sf.write(OUT / f"breeze--{pid}.wav", w, sr)
        log({"id": f"breeze--{pid}", "model": "Breeze TTS 2", "persona": pid, "desc": desc, "wer": s["wer"], "ovrl": s["ovrl"], "heard": s["hyp"]})
        # a reference sentence in the same voice, for Drama 3
        r, sr, s2 = best(lambda seed: (gb.generate(REF_TEXT, instruction=desc, seed=seed), gb.SR), REF_TEXT, 4)
        sf.write(OUT / f"ref--{pid}.wav", r, sr)
        print(f"breeze {pid}: {len(w) / sr:.1f}s WER {s['wer']:.2f} OVRL {s['ovrl']:.2f} | ref WER {s2['wer']:.2f}", flush=True)


def run_ming():
    import gen_ming as gm
    m = gm.load()
    for ip in ("US_Emma", "UK_George", "UK_Charlotte"):
        w, sr, s = best(lambda seed: (gm.synth(m, f"ip:{ip}", EXCERPT, sr=m.sample_rate), m.sample_rate), EXCERPT, 1)
        sf.write(OUT / f"ming--{ip}.wav", w, sr)
        log({"id": f"ming--{ip}", "model": "Ming-3.0-tts", "persona": ip, "desc": "built-in voice", "wer": s["wer"], "ovrl": s["ovrl"], "heard": s["hyp"]})
        print(f"ming {ip}: {len(w) / sr:.1f}s WER {s['wer']:.2f} OVRL {s['ovrl']:.2f}", flush=True)


def run_drama3():
    import base64, io, urllib.request
    url = "http://127.0.0.1:8091/v1/audio/speech"

    def speak(text, ref, seed):
        body = {"model": "models/drama-3", "input": text, "voice": "default",
                "ref_audio": "data:audio/wav;base64," + base64.b64encode(ref.read_bytes()).decode(),
                "ref_text": REF_TEXT, "response_format": "wav", "seed": seed}
        rq = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(rq, timeout=600) as r:
            w, sr = sf.read(io.BytesIO(r.read()), dtype="float32")
        w = w.mean(axis=1) if w.ndim > 1 else w
        idx = np.where(np.abs(w) > 10 ** (-50 / 20))[0]
        return (w[max(0, idx[0] - int(0.05 * sr)): idx[-1] + int(0.08 * sr)] if len(idx) else w), sr

    for pid, desc in PERSONAS.items():
        ref = OUT / f"ref--{pid}.wav"
        w, sr, s = best(lambda seed: speak(spoken(EXCERPT), ref, seed), EXCERPT, 4)
        sf.write(OUT / f"drama3--{pid}.wav", w, sr)
        log({"id": f"drama3--{pid}", "model": "Fish Audio Drama 3", "persona": pid, "desc": desc, "wer": s["wer"], "ovrl": s["ovrl"], "heard": s["hyp"]})
        print(f"drama3 {pid}: {len(w) / sr:.1f}s WER {s['wer']:.2f} OVRL {s['ovrl']:.2f}", flush=True)


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    if sys.argv[1] != "phonon":
        {"breeze": run_breeze, "ming": run_ming, "drama3": run_drama3}[sys.argv[1]]()


def run_phonon():
    import subprocess, tempfile, os
    voices = {"Easton": "punchy, crisp, made to cut through a music bed", "Miles": "resonant and decisive, wide dynamic range",
              "Harper": "modern, confident and friendly American", "Pippa": "confident, upbeat British English"}
    for v, desc in voices.items():
        def make(seed):
            f = tempfile.mktemp(suffix=".wav")
            subprocess.run([str(HERE / ".venv-phonon/bin/ptts"), "-l", "en", "-m", "hf://gradium/phonon-31m-en", "-q", "q8",
                            "-v", v, "-s", str(seed), "-o", f, spoken(EXCERPT)], check=True, capture_output=True, env=os.environ)
            w, sr = sf.read(f, dtype="float32"); os.unlink(f)
            idx = np.where(np.abs(w) > 10 ** (-50 / 20))[0]
            return (w[max(0, idx[0] - int(0.05 * sr)): idx[-1] + int(0.08 * sr)] if len(idx) else w), sr
        w, sr, s = best(make, EXCERPT, 3)
        sf.write(OUT / f"phonon--{v}.wav", w, sr)
        log({"id": f"phonon--{v}", "model": "Phonon 31M", "persona": v, "desc": desc, "wer": s["wer"], "ovrl": s["ovrl"], "heard": s["hyp"]})
        print(f"phonon {v}: {len(w) / sr:.1f}s WER {s['wer']:.2f} OVRL {s['ovrl']:.2f}", flush=True)


if __name__ == "__main__" and sys.argv[1] == "phonon":
    run_phonon()
