import asyncio
import glob
import json
import os
import subprocess

BUILD_DIR = "build"
VOICE_DIR = os.path.join(BUILD_DIR, "voice")
MIN_DURATION = 45.0


def probe_duration(path: str) -> float:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", path,
        ],
        text=True,
    ).strip()
    return float(out)


def pick_ambient() -> str | None:
    for pattern in ("assets/ambient/*.mp3", "assets/ambient/*.wav", "assets/ambient/*.ogg"):
        matches = sorted(glob.glob(pattern))
        if matches:
            return matches[0]
    return None


async def synth_segment(text: str, voice: str, rate: str, pitch: str, out_mp3: str):
    import edge_tts
    comm = edge_tts.Communicate(text, voice=voice, rate=rate, pitch=pitch)
    await comm.save(out_mp3)


def main():
    os.makedirs(VOICE_DIR, exist_ok=True)
    with open(os.path.join(BUILD_DIR, "script.json"), "r", encoding="utf-8") as f:
        script = json.load(f)

    premise = {}
    if os.path.exists("config/story_premise.json"):
        with open("config/story_premise.json", "r", encoding="utf-8") as f:
            premise = json.load(f)

    voices = premise.get("voices", {})
    narrator_voice = voices.get("narrator", "ar-SA-HamedNeural")
    alt_voice = voices.get("alt_character", "ar-EG-SalmaNeural")
    fallback_voice = voices.get("fallback_narrator", "ar-JO-TaimNeural")

    scenes = script.get("scenes", [])
    durations = []
    concat_entries = []

    for i, sc in enumerate(scenes):
        text = (sc.get("narration") or sc.get("caption") or "").strip()
        speaker = sc.get("speaker", "narrator")
        emotion = sc.get("emotion", "calm")

        voice = alt_voice if speaker in ("rival", "mentor") else narrator_voice
        rate = sc.get("rate") or ("+10%" if emotion in ("tension", "shock") else "-3%")
        pitch = sc.get("pitch") or ("+12Hz" if emotion == "shock" else ("-10Hz" if emotion == "calm" else "+0Hz"))

        seg_mp3 = os.path.join(VOICE_DIR, f"seg_{i:02d}.mp3")
        seg_wav = os.path.join(VOICE_DIR, f"seg_{i:02d}.wav")
        pause_wav = os.path.join(VOICE_DIR, f"pause_{i:02d}.wav")

        synth_ok = False
        if text:
            for v in (voice, narrator_voice, fallback_voice):
                try:
                    asyncio.run(synth_segment(text, v, rate, pitch, seg_mp3))
                    subprocess.run(
                        ["ffmpeg", "-y", "-i", seg_mp3, "-ar", "44100", "-ac", "1", seg_wav],
                        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    )
                    synth_ok = True
                    break
                except Exception:
                    continue

        if not synth_ok:
            dur = 6.0
            subprocess.run(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", str(dur), seg_wav],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            durations.append(dur)
        else:
            durations.append(max(3.5, probe_duration(seg_wav)))

        pause_dur = 0.55 if emotion in ("tension", "shock") else 0.35
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", str(pause_dur), pause_wav],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        durations[-1] += pause_dur

        concat_entries.append(f"file '{os.path.abspath(seg_wav)}'")
        concat_entries.append(f"file '{os.path.abspath(pause_wav)}'")

    total = sum(durations)
    if total < MIN_DURATION:
        extra = MIN_DURATION - total
        pad_wav = os.path.join(VOICE_DIR, "pad_end.wav")
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", str(extra), pad_wav],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        concat_entries.append(f"file '{os.path.abspath(pad_wav)}'")
        durations[-1] += extra

    list_file = os.path.join(VOICE_DIR, "concat.txt")
    with open(list_file, "w", encoding="utf-8") as f:
        f.write("\n".join(concat_entries))

    raw_voice = os.path.join(VOICE_DIR, "voice_raw.wav")
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", list_file,
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
            "-ar", "44100", "-ac", "2", raw_voice,
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    final_voice = os.path.join(BUILD_DIR, "voice_final.wav")
    ambient_path = pick_ambient()
    total_dur = probe_duration(raw_voice)

    if ambient_path:
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-i", raw_voice,
                "-stream_loop", "-1", "-i", ambient_path,
                "-t", str(total_dur),
                "-filter_complex", "[1:a]volume=0.12[amb];[0:a][amb]amix=inputs=2:duration=first:dropout_transition=2[out]",
                "-map", "[out]", "-ar", "44100", "-ac", "2", final_voice,
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    else:
        subprocess.run(["cp", raw_voice, final_voice], check=True)

    with open(os.path.join(BUILD_DIR, "voice_meta.json"), "w", encoding="utf-8") as f:
        json.dump({"durations": durations, "total_duration": total_dur}, f, ensure_ascii=False, indent=2)

    print(f"Voice ready: {total_dur:.2f}s across {len(scenes)} scenes (ambient={bool(ambient_path)})")


if __name__ == "__main__":
    main()
