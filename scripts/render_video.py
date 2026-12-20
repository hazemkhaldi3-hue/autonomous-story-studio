import asyncio
import json
import math
import os
import subprocess
from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 1080, 1920
FPS = 30
MIN_DURATION = 45.0

SETTINGS_BG = {
    "city": ((24, 36, 64), (71, 85, 105)),
    "forest": ((15, 46, 36), (34, 94, 72)),
    "lab": ((16, 34, 56), (45, 82, 118)),
    "night": ((10, 14, 30), (35, 25, 65)),
    "arena": ((58, 18, 28), (30, 27, 56)),
}


def shape_ar(text: str) -> str:
    if not text:
        return ""
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
        return get_display(arabic_reshaper.reshape(text))
    except Exception:
        return text


def load_font(size: int):
    for p in [
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                pass
    return ImageFont.load_default()


def hex_to_rgb(h: str, fallback=(59, 130, 246)):
    try:
        h = h.lstrip("#")
        return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))
    except Exception:
        return fallback


def probe_duration(path: str) -> float:
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", path
    ], text=True).strip()
    return float(out)


async def synth_tts(text: str, out_mp3: str, voice: str = "ar-SA-HamedNeural"):
    import edge_tts
    comm = edge_tts.Communicate(text, voice=voice, rate="+6%")
    await comm.save(out_mp3)


def build_voice(scenes: list[dict], build_dir: str) -> tuple[str, list[float]]:
    voice_dir = os.path.join(build_dir, "voice")
    os.makedirs(voice_dir, exist_ok=True)
    durations, lines = [], []

    has_edge = False
    try:
        import edge_tts  # noqa: F401
        has_edge = True
    except Exception:
        has_edge = False

    for i, sc in enumerate(scenes):
        seg_mp3 = os.path.join(voice_dir, f"seg_{i}.mp3")
        seg_wav = os.path.join(voice_dir, f"seg_{i}.wav")
        narration = (sc.get("narration") or sc.get("caption") or "").strip()
        ok = False
        if has_edge and narration:
            try:
                asyncio.run(synth_tts(narration, seg_mp3))
                subprocess.run([
                    "ffmpeg", "-y", "-i", seg_mp3, "-ar", "44100", "-ac", "1", seg_wav
                ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                ok = True
            except Exception:
                ok = False

        if not ok:
            dur = 7.5
            subprocess.run([
                "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                "-t", str(dur), seg_wav
            ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            durations.append(dur)
        else:
            durations.append(max(4.0, probe_duration(seg_wav)))

        pause_wav = os.path.join(voice_dir, f"pause_{i}.wav")
        subprocess.run([
            "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
            "-t", "0.35", pause_wav
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        durations[-1] += 0.35

        lines.append(f"file '{os.path.abspath(seg_wav)}'")
        lines.append(f"file '{os.path.abspath(pause_wav)}'")

    total = sum(durations)
    if total < MIN_DURATION:
        extra = MIN_DURATION - total
        pad_wav = os.path.join(voice_dir, "pad_end.wav")
        subprocess.run([
            "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
            "-t", str(extra), pad_wav
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        lines.append(f"file '{os.path.abspath(pad_wav)}'")
        durations[-1] += extra

    concat_list = os.path.join(voice_dir, "list.txt")
    with open(concat_list, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    full_wav = os.path.join(build_dir, "voice_full.wav")
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list,
        "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
        "-ar", "44100", "-ac", "2", full_wav
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return full_wav, durations


def draw_roblox_rig(draw: ImageDraw.ImageDraw, cx: int, ground_y: int, ch: dict, t: float, action: str, is_focus: bool):
    skin = hex_to_rgb(ch.get("skin_color", "#F3C69F"))
    hair = hex_to_rgb(ch.get("hair_color", "#1E293B"))
    shirt = hex_to_rgb(ch.get("shirt_color", "#2563EB"))
    pants = hex_to_rgb(ch.get("pants_color", "#0F172A"))
    outline = (15, 23, 42)

    scale = 1.12 if is_focus else 0.96
    swing = math.sin(t * (8.0 if action == "walk" else 3.5)) * (26 if action == "walk" else 10)
    bob = abs(math.sin(t * 6.0)) * (-16 if action in ("walk", "celebrate") else -5)

    leg_w, leg_h = int(58 * scale), int(155 * scale)
    torso_w, torso_h = int(136 * scale), int(165 * scale)
    arm_w, arm_h = int(52 * scale), int(150 * scale)
    head_s = int(118 * scale)

    # ظل على الأرض
    draw.ellipse([cx - int(95 * scale), ground_y - 14, cx + int(95 * scale), ground_y + 18], fill=(8, 12, 24))

    y_hip = int(ground_y - leg_h + bob)
    # الساقان
    draw.rounded_rectangle([cx - leg_w - 6, y_hip + int(swing * 0.4), cx - 6, y_hip + leg_h], radius=10, fill=pants, outline=outline, width=4)
    draw.rounded_rectangle([cx + 6, y_hip - int(swing * 0.4), cx + leg_w + 6, y_hip + leg_h], radius=10, fill=pants, outline=outline, width=4)

    # الجذع
    y_torso = y_hip - torso_h
    draw.rounded_rectangle([cx - torso_w // 2, y_torso, cx + torso_w // 2, y_hip], radius=14, fill=shirt, outline=outline, width=5)

    # الذراعان
    arm_lift = -55 if action == "celebrate" else int(swing * 0.5)
    draw.rounded_rectangle([cx - torso_w // 2 - arm_w - 6, y_torso + 10 + arm_lift, cx - torso_w // 2 - 6, y_torso + 10 + arm_h + arm_lift], radius=10, fill=skin, outline=outline, width=4)
    draw.rounded_rectangle([cx + torso_w // 2 + 6, y_torso + 10 - int(swing * 0.4), cx + torso_w // 2 + arm_w + 6, y_torso + 10 + arm_h - int(swing * 0.4)], radius=10, fill=skin, outline=outline, width=4)

    # الرأس بأسلوب Roblox
    y_head = y_torso - head_s - 10
    draw.rounded_rectangle([cx - head_s // 2, y_head, cx + head_s // 2, y_head + head_s], radius=24, fill=skin, outline=outline, width=5)
    # الشعر العلوي
    draw.rounded_rectangle([cx - head_s // 2 - 4, y_head - 12, cx + head_s // 2 + 4, y_head + 36], radius=18, fill=hair, outline=outline, width=4)

    # العيون والفم
    eye_y = y_head + int(head_s * 0.54)
    draw.ellipse([cx - 28, eye_y - 10, cx - 10, eye_y + 12], fill=(15, 23, 42))
    draw.ellipse([cx + 10, eye_y - 10, cx + 28, eye_y + 12], fill=(15, 23, 42))
    if action == "shock":
        draw.ellipse([cx - 12, eye_y + 24, cx + 12, eye_y + 46], fill=(15, 23, 42))
    else:
        draw.arc([cx - 24, eye_y + 20, cx + 24, eye_y + 42], start=0, end=180, fill=(15, 23, 42), width=5)


def main():
    os.makedirs("build/frames", exist_ok=True)
    with open("build/script.json", "r", encoding="utf-8") as f:
        script = json.load(f)

    chars = script.get("characters", [])
    scenes = script.get("scenes", [])
    title = script.get("episode_title") or script.get("arc_title") or "قصة روبلوكس"

    voice_wav, durations = build_voice(scenes, "build")
    title_font = load_font(52)
    cap_font = load_font(42)

    sample_fps = 10
    frame_idx = 0

    for idx, sc in enumerate(scenes):
        dur = durations[idx]
        n_frames = max(1, int(dur * sample_fps))
        c1, c2 = SETTINGS_BG.get(sc.get("setting", "city"), ((24, 36, 64), (71, 85, 105)))
        action = sc.get("action", "talk")
        focus = int(sc.get("focus_char", 0) or 0)
        caption = shape_ar((sc.get("caption") or "")[:55])
        title_ar = shape_ar(title[:36])

        for k in range(n_frames):
            t = k / sample_fps
            frame = Image.new("RGB", (WIDTH, HEIGHT))
            draw = ImageDraw.Draw(frame)

            # خلفية متدرجة + حركة أفقية خفيفة
            pan = int(math.sin(t * 0.8 + idx) * 28)
            for y in range(HEIGHT):
                ratio = y / max(1, HEIGHT - 1)
                r = int(c1[0] * (1 - ratio) + c2[0] * ratio)
                g = int(c1[1] * (1 - ratio) + c2[1] * ratio)
                b = int(c1[2] * (1 - ratio) + c2[2] * ratio)
                draw.line([(0, y), (WIDTH, y)], fill=(r, g, b))

            ground_y = 1230
            draw.rectangle([0, ground_y, WIDTH, HEIGHT], fill=(20, 27, 45))

            # شريط عنوان علوي ضمن منطقة الأمان
            draw.rounded_rectangle([65, 130, WIDTH - 65, 235], radius=24, fill=(15, 23, 42))
            draw.text((105, 155), title_ar, fill=(248, 250, 252), font=title_font)

            # رسم شخصيات Roblox
            shown = chars[:3] if chars else [{}]
            spacing = WIDTH // (len(shown) + 1)
            for i, ch in enumerate(shown):
                cx = spacing * (i + 1) + (pan if i == focus % len(shown) else 0)
                draw_roblox_rig(draw, cx, ground_y, ch, t + idx * 1.3, action, i == focus % len(shown))

            # صندوق نص سفلي بعيد عن أزرار Shorts
            draw.rounded_rectangle([65, 1330, WIDTH - 65, 1530], radius=28, fill=(15, 23, 42))
            draw.text((105, 1400), caption, fill=(241, 245, 249), font=cap_font)

            frame.save(f"build/frames/f_{frame_idx:05d}.png")
            frame_idx += 1

    subprocess.run([
        "ffmpeg", "-y",
        "-framerate", str(sample_fps), "-i", "build/frames/f_%05d.png",
        "-i", voice_wav,
        "-vf", f"fps={FPS},scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2",
        "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-shortest",
        "build/short.mp4"
    ], check=True)

    with open("build/meta.json", "w", encoding="utf-8") as f:
        json.dump({"title": title[:95]}, f, ensure_ascii=False)

    print(f"Rendered build/short.mp4 ({frame_idx} frames)")


if __name__ == "__main__":
    main()
