"""Generate the IVR voice clips once; the app only plays them back (no speech service during a call).

    pip install -r tools/requirements-tts.txt
    python tools/make_ivr_audio.py hi en     # Microsoft neural voices via edge-tts (needs internet once)
    python tools/make_ivr_audio.py or        # Meta MMS-TTS Odia model, runs locally (needs torch, transformers)

Every clip is trimmed of leading/trailing silence and saved as 8 kHz mono WAV (telephone quality), so clips
join with a short even gap. Only clips whose text changed are regenerated; assets/ivr/<lang>/manifest.json
records the text of each clip.
Voices: hi-IN-SwaraNeural, en-IN-NeerjaNeural (edge-tts, Microsoft's online read-aloud voices);
facebook/mms-tts-ory (CC-BY-NC 4.0, fine for this non-commercial prototype). A production deployment would
record a human voice or use Bhashini, the government's free Indian-language speech service.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from vasooli.ivr import ASSET_DIR, clip_texts  # noqa: E402

FORMAT = "wav-8k-trimmed"

EDGE_VOICE = {"hi": "hi-IN-SwaraNeural", "en": "en-IN-NeerjaNeural"}


def _finish(y, sr: int, path: Path) -> None:
    """Trim silence at both ends, resample to 8 kHz, normalise, save as 16-bit WAV."""
    import numpy as np
    import scipy.io.wavfile as wavfile
    from scipy.signal import resample_poly

    y = np.asarray(y, dtype="float64")
    if y.ndim > 1:
        y = y.mean(axis=1)
    loud = np.flatnonzero(np.abs(y) > 0.03 * max(1e-6, float(np.abs(y).max())))
    if len(loud):
        pad = int(0.04 * sr)
        y = y[max(0, loud[0] - pad): loud[-1] + pad]
    y = resample_poly(y, 8000, sr)
    y = (np.clip(y / max(1e-6, float(np.abs(y).max())) * 0.9, -1, 1) * 32767).astype("<i2")
    wavfile.write(path, 8000, y)


def _edge(lang: str, todo: dict[str, str], out: Path) -> None:
    import tempfile

    import edge_tts
    import soundfile as sf
    tmp = Path(tempfile.mkdtemp())

    async def one(name, text):
        for attempt in range(3):
            try:
                await edge_tts.Communicate(text, EDGE_VOICE[lang], rate="-5%").save(str(tmp / f"{name}.mp3"))
                return
            except Exception as e:  # network hiccup: retry
                if attempt == 2:
                    raise RuntimeError(f"{name}: {e}") from e
                await asyncio.sleep(2)

    async def run():
        sem = asyncio.Semaphore(4)

        async def guarded(n, t):
            async with sem:
                await one(n, t)
        await asyncio.gather(*(guarded(n, t) for n, t in todo.items()))
    asyncio.run(run())
    for name in todo:
        y, sr = sf.read(tmp / f"{name}.mp3")
        _finish(y, sr, out / f"{name}.wav")


def _mms(lang: str, todo: dict[str, str], out: Path) -> None:
    import torch
    from transformers import AutoTokenizer, VitsModel

    model_id = {"or": "facebook/mms-tts-ory", "hi": "facebook/mms-tts-hin"}[lang]
    model, tok = VitsModel.from_pretrained(model_id), AutoTokenizer.from_pretrained(model_id)
    torch.manual_seed(0)
    for name, text in todo.items():
        with torch.no_grad():
            y = model(**tok(text, return_tensors="pt")).waveform.squeeze().numpy()
        _finish(y, model.config.sampling_rate, out / f"{name}.wav")


def make(lang: str) -> None:
    out = ASSET_DIR / lang
    out.mkdir(parents=True, exist_ok=True)
    mf_path = out / "manifest.json"
    mf = json.loads(mf_path.read_text(encoding="utf-8")) if mf_path.exists() else {}
    texts = clip_texts(lang)
    todo = {n: t for n, t in texts.items()
            if mf.get(n, {}).get("text") != t or not (out / f"{n}.wav").exists()
            or mf.get(n, {}).get("format") != FORMAT}
    print(f"{lang}: {len(todo)} of {len(texts)} clips to generate")
    if todo:
        (_edge if lang in EDGE_VOICE else _mms)(lang, todo, out)
    engine = f"edge-tts:{EDGE_VOICE[lang]}" if lang in EDGE_VOICE else "facebook/mms-tts-ory"
    for n in todo:
        mf[n] = {"text": texts[n], "engine": engine, "format": FORMAT}
    for old in out.glob("*.mp3"):
        old.unlink()
    mf = {n: mf[n] for n in texts}   # drop clips no longer used
    mf_path.write_text(json.dumps(mf, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    for lang in sys.argv[1:] or ["hi", "en", "or"]:
        make(lang)
