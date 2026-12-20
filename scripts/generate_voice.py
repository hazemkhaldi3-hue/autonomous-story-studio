import asyncio
import glob
import json
import math
import os
import struct
import subprocess
import wave
import requests

BUILD_DIR = "build"
VOICE_DIR = os.path.join(BUILD_DIR, "voice")
SFX_DIR = os.path.join(VOICE_DIR, "sfx")
SAMPLE_RATE = 44100


def probe_duration(path: str) -> float:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", path,
        ],
        text=True,
    ).strip()
    return float(out)


def write_tone_wav(path: str, samples: list[float], sr: int = SAMPLE_RATE):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for s in samples:
            clamped = max(-1.0, min(1.0, s))
            frames.extend(struct.pack("<h", int(clamped * 32767)))
        wf.writeframes(bytes(frames))


def ensure_sfx_library():
    os.makedirs(SFX_DIR, exist_ok=True)
    specs = {
        "whoosh": (0.22, 520, 140),
        "pop": (0.11, 320, 680),
        "ding": (0.35, 1046, 1318),
        "level_up": (0.45, 440, 1174),
        "shock": (0.30, 880, 220),
        "alarm": (0.40, 920, 620),
        "boing": (0.28, 210, 560),
    }
    for name, (dur, f0, f1) in specs.items():
        p = os.path.join(SFX_DIR, f"{name}.wav")
        if os.path.exists(p):
            continue
        n = int(SAMPLE_RATE * dur)
        samples = []
        for i in range(n):
            t = i / SAMPLE_RATE
            env = math.sin(math.pi * (i / max(1, n - 1))) ** 1.4
            freq = f0 + (f1 - f0) * (i / max(1, n - 1))
            val = math.sin(2 * math.pi * freq * t)
            if name == "alarm":
                val = 1.0 if val >= 0 else -1.0
            samples.append(0.35 * env * val)
        write_tone_wav(p, samples)


def call_custom_tts(text: str, out_path: str) -> bool:
    url = os.environ.get("CUSTOM_TTS_URL", "").strip()
    if not url:
        return False
    headers = {"Content-Type": "application/json"}
    token = os.environ.get("CUSTOM_TTS_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    resp = requests.post(
        url,
        headers=headers,
        json={"text": text, "style": "energetic_storyteller", "language": "ar"},
        timeout=120,
    )
    resp.raise_for_status()
    content_type = resp.headers.get("content-type", "")
    if "application/json" in content_type:
        data = resp.json()
        audio_url = data.get("audio_url") or data.get("url")
        if not audio_url:
            return False
        audio_resp = requests.get(audio_url, timeout=120)
        audio_resp.raise_for_status()
        raw_bytes = audio_resp.content
    else:
        raw_bytes = resp.content
    raw_file = out_path + ".bin"
    with open(raw_file, "wb") as f:
        f.write(raw_bytes)
    subprocess.run(
        ["ffmpeg", "-y", "-i", raw_file, "-ar", str(SAMPLE_RATE), "-ac", "1", out_path],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return True


def call_provider_tts(provider: str, text: str, out_path: str) -> bool:
    provider = provider.strip().lower()
    if provider in ("", "none", "custom"):
        return False
    if provider == "piper":
        model_path = os.environ.get("PIPER_MODEL_PATH", "").strip()
        if not model_path or not os.path.exists(model_path):
            return False
        subprocess.run(
            ["piper", "--model", model_path, "--output_file", out_path],
            input=text.encode("utf-8"),
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return True
    if provider == "edge":
        if os.environ.get("ALLOW_EDGE_FALLBACK", "false").lower() != "true":
            return False
        import edge_tts
        mp3 = out_path + ".mp3"
        asyncio.run(edge_tts.Communicate(text, voice="ar-SA-HamedNeural", rate="+8%").save(mp3))
        subprocess.run(
            ["ffmpeg", "-y", "-i", mp3, "-ar", str(SAMPLE_RATE), "-ac", "1", out_path],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return True
    return False


def transcribe_words_groq(audio_path: str) -> list[dict]:
    api_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not api_key:
        return []
    with open(audio_path, "rb") as f:
        r = requests.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {api_key}"},
            files={"file": (os.path.basename(audio_path), f, "audio/wav")},
            data={
                "model": "whisper-large-v3-turbo",
                "response_format": "verbose_json",
                "timestamp_granularities[]": "word",
                "language": "ar",
            },
            timeout=120,
        )
    if not r.ok:
        return []
    payload = r.json()
    words = []
    for w in payload.get("words") or []:
        tok = str(w.get("word", "")).strip()
        if tok:
            words.append({
                "word": tok,
                "start": float(w.get("start", 0.0)),
                "end": float(w.get("end", 0.0)),
            })
    return words


def fallback_words_from_scenes(scenes: list[dict], total_dur: float) -> list[dict]:
    tokens = []
    for sc in scenes:
        for tok in str(sc.get("text", "")).split():
            tokens.append(tok)
    if not tokens:
        return []
    step = total_dur / len(tokens)
    return [
        {"word": tok, "start": round(i * step, 3), "end": round((i + 1) * step, 3)}
        for i, tok in enumerate(tokens)
    ]


def main():
    os.makedirs(VOICE_DIR, exist_ok=True)
    ensure_sfx_library()

    with open(os.path.join(BUILD_DIR, "script.json"), "r", encoding="utf-8") as f:
        script = json.load(f)

    scenes = script.get("scenes", [])
    narration_full = (script.get("narration_full") or " ".join(s.get("text", "") for s in scenes)).strip()

    raw_voice_wav = os.path.join(VOICE_DIR, "tts_raw.wav")
    provider = os.environ.get("TTS_PROVIDER", "custom")

    tts_ok = False
    try:
        tts_ok = call_custom_tts(narration_full, raw_voice_wav)
    except Exception as exc:
        print(f"CUSTOM_TTS_URL failed: {exc}")

    if not tts_ok:
        try:
            tts_ok = call_provider_tts(provider, narration_full, raw_voice_wav)
        except Exception as exc:
            print(f"TTS_PROVIDER={provider} failed: {exc}")

    if not tts_ok and os.environ.get("ALLOW_EDGE_FALLBACK", "false").lower() == "true":
        tts_ok = call_provider_tts("edge", narration_full, raw_voice_wav)

    if not tts_ok:
        raise RuntimeError(
            "No expressive TTS succeeded. Set CUSTOM_TTS_URL or TTS_PROVIDER (e.g. piper), "
            "or explicitly set ALLOW_EDGE_FALLBACK=true."
        )

    proc_voice_wav = os.path.join(VOICE_DIR, "voice_processed.wav")
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", raw_voice_wav,
            "-af",
            "silenceremove=start_periods=1:start_silence=0.15:start_threshold=-45dB,"
            "acompressor=threshold=-18dB:ratio=3:attack=10:release=120,"
            "atempo=1.07,loudnorm=I=-15:TP=-1.5:LRA=10",
            "-ar", str(SAMPLE_RATE), "-ac", "1", proc_voice_wav,
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    total_dur = probe_duration(proc_voice_wav)
    words = transcribe_words_groq(proc_voice_wav)
    if not words:
        words = fallback_words_from_scenes(scenes, total_dur)

    # توزيع أزمنة المشاهد بناءً على الكلمات أو بالتناسب
    scene_durations = []
    n_sc = max(1, len(scenes))
    base_dur = total_dur / n_sc
    scene_durations = [round(base_dur, 3) for _ in scenes]
    scene_starts = []
    cur = 0.0
    for d in scene_durations:
        scene_starts.append(round(cur, 3))
        cur += d

    # دمج المؤثرات الصوتية SFX + موسيقى خلفية اختيارية
    inputs = ["-i", proc_voice_wav]
    filters = ["[0:a]volume=1.0[voice]"]
    mix_labels = ["[voice]"]
    idx = 1

    for i, sc in enumerate(scenes):
        sfx_name = sc.get("sfx", "none")
        sfx_file = os.path.join(SFX_DIR, f"{sfx_name}.wav")
        if sfx_name != "none" and os.path.exists(sfx_file):
            delay_ms = int(scene_starts[i] * 1000)
            inputs.extend(["-i", sfx_file])
            lbl = f"[sfx{idx}]"
            filters.append(f"[{idx}:a]volume=0.35,adelay={delay_ms}|{delay_ms}{lbl}")
            mix_labels.append(lbl)
            idx += 1

    music_matches = sorted(
        glob.glob("assets/music/*.mp3") + glob.glob("assets/music/*.wav") + glob.glob("assets/music/*.ogg")
    )
    if music_matches:
        inputs.extend(["-stream_loop", "-1", "-i", music_matches[0]])
        filters.append(f"[{idx}:a]volume=0.10[music]")
        mix_labels.append("[music]")
        idx += 1

    final_audio = os.path.join(BUILD_DIR, "audio_final.wav")
    if len(mix_labels) == 1:
        subprocess.run(["cp", proc_voice_wav, final_audio], check=True)
    else:
        filters.append(
            f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=2[out]"
        )
        subprocess.run(
            ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filters), "-map", "[out]", "-ar", str(SAMPLE_RATE), "-ac", "2", final_audio],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

    meta = {
        "audio_path": final_audio,
        "duration": total_dur,
        "scene_starts": scene_starts,
        "scene_durations": scene_durations,
        "words": words,
    }
    with open(os.path.join(BUILD_DIR, "voice_timestamps.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print(f"Voice pipeline done: {total_dur:.2f}s, {len(words)} words.")


if __name__ == "__main__":
    main()
