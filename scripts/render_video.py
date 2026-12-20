import json
import math
import os
import subprocess
import wave
import arabic_reshaper
from bidi.algorithm import get_display
from PIL import Image, ImageDraw, ImageFilter, ImageFont

WIDTH, HEIGHT = 1080, 1920
FPS = 30
SAMPLE_FPS = 15


def shape_ar(text: str) -> str:
    if not text:
        return ""
    try:
        return get_display(arabic_reshaper.reshape(text))
    except Exception:
        return text


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansArabic-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                pass
    return ImageFont.load_default()


def hex_rgb(value: str, default=(59, 130, 246)) -> tuple[int, int, int]:
    try:
        v = value.lstrip("#")
        return tuple(int(v[i : i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return default


def load_audio_envelope(wav_path: str, total_dur: float, fps: int) -> list[float]:
    n_frames = max(1, int(total_dur * fps))
    if not os.path.exists(wav_path):
        return [0.0] * n_frames
    try:
        with wave.open(wav_path, "rb") as wf:
            sr = wf.getframerate()
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            raw = wf.readframes(wf.getnframes())
        if sw != 2:
            return [0.3] * n_frames
        import struct
        total_samples = len(raw) // (2 * ch)
        samples = struct.unpack(f"<{total_samples * ch}h", raw)
        if ch > 1:
            samples = samples[0::ch]
        step = max(1, sr // fps)
        env = []
        for i in range(n_frames):
            start = i * step
            chunk = samples[start : start + step]
            if not chunk:
                env.append(0.0)
            else:
                rms = math.sqrt(sum(s * s for s in chunk) / len(chunk)) / 32767.0
                env.append(min(1.0, rms * 3.5))
        return env
    except Exception:
        return [0.3] * n_frames


def draw_environment(location: str, board_text: str, t: float, font_sign) -> Image.Image:
    palettes = {
        "school_exterior": ((56, 149, 211), (186, 230, 253), (153, 59, 44), (34, 197, 94)),
        "classroom": ((241, 245, 249), (186, 230, 253), (20, 83, 45), (180, 120, 60)),
        "court": ((37, 99, 235), (147, 197, 253), (234, 88, 12), (30, 64, 175)),
        "city_street": ((30, 41, 59), (100, 116, 139), (51, 65, 85), (250, 204, 21)),
        "graveyard": ((15, 13, 36), (67, 56, 202), (30, 27, 75), (167, 139, 250)),
        "secret_lab": ((6, 24, 38), (8, 145, 178), (15, 23, 42), (34, 211, 238)),
        "office": ((30, 27, 46), (124, 58, 237), (49, 46, 129), (251, 191, 36)),
    }
    sky_top, sky_bot, main_col, accent = palettes.get(location, palettes["classroom"])
    img = Image.new("RGB", (WIDTH, HEIGHT), sky_top)
    draw = ImageDraw.Draw(img)

    for y in range(0, 1220, 6):
        r = y / 1220.0
        col = tuple(int(sky_top[i] * (1 - r) + sky_bot[i] * r) for i in range(3))
        draw.line([(0, y), (WIDTH, y)], fill=col, width=6)

    # سحب متحركة
    drift = int((t * 25) % 1200)
    for cx in (-180, 420, 960):
        x = (cx + drift) % 1280 - 100
        draw.ellipse([x, 150, x + 220, 230], fill=(255, 255, 255))

    # مبنى/غرفة خلفية
    draw.rectangle([40, 340, WIDTH - 40, 1380], fill=main_col, outline=(15, 23, 42), width=6)

    # لوحة / سبورة / لافتة عربية
    draw.rounded_rectangle([130, 410, WIDTH - 130, 565], radius=22, fill=(15, 23, 42), outline=accent, width=6)
    if board_text:
        shaped = shape_ar(board_text)
        bbox = draw.textbbox((0, 0), shaped, font=font_sign)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text(((WIDTH - tw) // 2, 410 + (155 - th) // 2), shaped, fill=(255, 255, 255), font=font_sign)

    # أرضية بمنظور 2.5D
    draw.polygon([(0, 1360), (WIDTH, 1360), (WIDTH, HEIGHT), (0, HEIGHT)], fill=(17, 24, 39))
    draw.line([(0, 1360), (WIDTH, 1360)], fill=accent, width=8)
    return img.filter(ImageFilter.GaussianBlur(radius=1.2))


def draw_roblox_character(
    canvas: Image.Image,
    char_cfg: dict,
    expression: str,
    badge_text: str,
    badge_style: str,
    t: float,
    mouth_open: float,
    font_badge,
):
    layer = Image.new("RGBA", (620, 980), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    skin = hex_rgb(char_cfg.get("skin", "#F3C69F"))
    hair = hex_rgb(char_cfg.get("hair", "#1E293B"))
    hoodie = hex_rgb(char_cfg.get("hoodie", "#2563EB"))
    trim = hex_rgb(char_cfg.get("hoodie_trim", "#93C5FD"))
    pants = hex_rgb(char_cfg.get("pants", "#0F172A"))
    outline = (10, 15, 28, 255)

    bounce = int(math.sin(t * 7.0) * 14)
    cx = 310

    # ظل أرضي
    d.ellipse([cx - 165, 870, cx + 165, 935], fill=(0, 0, 0, 120))

    # أرجل
    d.rounded_rectangle([cx - 115, 670 + bounce, cx - 12, 895], radius=22, fill=pants + (255,), outline=outline, width=6)
    d.rounded_rectangle([cx + 12, 670 - bounce, cx + 115, 895], radius=22, fill=pants + (255,), outline=outline, width=6)

    # هوديز / جذع
    d.rounded_rectangle([cx - 150, 415 + bounce, cx + 150, 695 + bounce], radius=34, fill=hoodie + (255,), outline=outline, width=7)
    d.line([(cx, 435 + bounce), (cx, 680 + bounce)], fill=trim + (255,), width=10)

    # أذرع
    arm_dy = int(math.cos(t * 5.5) * 18)
    d.rounded_rectangle([cx - 220, 430 + bounce + arm_dy, cx - 150, 675 + bounce + arm_dy], radius=22, fill=skin + (255,), outline=outline, width=6)
    d.rounded_rectangle([cx + 150, 430 + bounce - arm_dy, cx + 220, 675 + bounce - arm_dy], radius=22, fill=skin + (255,), outline=outline, width=6)

    # رأس Roblox
    hy = 185 + bounce
    d.rounded_rectangle([cx - 128, hy, cx + 128, hy + 235], radius=48, fill=skin + (255,), outline=outline, width=7)
    d.rounded_rectangle([cx - 134, hy - 22, cx + 134, hy + 72], radius=32, fill=hair + (255,), outline=outline, width=6)

    # تعابير الوجه
    ey = hy + 122
    if expression == "shocked_stars":
        for ex in (cx - 56, cx + 56):
            d.ellipse([ex - 26, ey - 26, ex + 26, ey + 26], fill=(250, 204, 21, 255), outline=outline, width=5)
    elif expression == "angry":
        d.line([(cx - 82, ey - 24), (cx - 24, ey + 2)], fill=outline, width=10)
        d.line([(cx + 82, ey - 24), (cx + 24, ey + 2)], fill=outline, width=10)
        d.ellipse([cx - 72, ey - 4, cx - 36, ey + 24], fill=outline)
        d.ellipse([cx + 36, ey - 4, cx + 72, ey + 24], fill=outline)
    elif expression == "crying":
        d.ellipse([cx - 72, ey - 10, cx - 34, ey + 20], fill=outline)
        d.ellipse([cx + 34, ey - 10, cx + 72, ey + 20], fill=outline)
        d.rectangle([cx - 64, ey + 20, cx - 44, ey + 95], fill=(56, 189, 248, 220))
        d.rectangle([cx + 44, ey + 20, cx + 64, ey + 95], fill=(56, 189, 248, 220))
    else:
        d.ellipse([cx - 70, ey - 14, cx - 36, ey + 20], fill=outline)
        d.ellipse([cx + 36, ey - 14, cx + 70, ey + 20], fill=outline)

    if expression == "worried_sweat":
        d.ellipse([cx + 104, hy + 48, cx + 132, hy + 98], fill=(56, 189, 248, 235))

    # فم يتزامن مع الصوت
    mouth_h = int(10 + mouth_open * 38)
    my = hy + 178
    if expression == "laugh":
        d.chord([cx - 56, my - 18, cx + 56, my + 32], start=0, end=180, fill=(127, 29, 29, 255), outline=outline, width=5)
    elif expression == "smug":
        d.arc([cx - 45, my - 10, cx + 45, my + 20], start=10, end=170, fill=outline, width=7)
    else:
        d.rounded_rectangle([cx - 32, my - mouth_h // 2, cx + 32, my + mouth_h // 2], radius=12, fill=(127, 29, 29, 255), outline=outline, width=4)

    # شارة عائمة فوق الرأس
    if badge_text:
        border_col = (250, 204, 21, 255) if badge_style == "gold_glow" else ((239, 68, 68, 255) if badge_style == "danger" else (148, 163, 184, 255))
        pill_box = [cx - 145, 22, cx + 145, 118]
        if badge_style == "gold_glow":
            d.rounded_rectangle([pill_box[0] - 8, pill_box[1] - 8, pill_box[2] + 8, pill_box[3] + 8], radius=48, fill=(250, 204, 21, 110))
        d.rounded_rectangle(pill_box, radius=42, fill=(15, 23, 42, 235), outline=border_col, width=7)
        shaped_b = shape_ar(badge_text)
        bbox = d.textbbox((0, 0), shaped_b, font=font_badge)
        bw, bh = bbox[2] - bbox[0], bbox[3] - bbox[1]
        d.text((cx - bw // 2, 22 + (96 - bh) // 2), shaped_b, fill=(255, 255, 255, 255), font=font_badge)

    canvas.paste(layer, (WIDTH // 2 - 310, 620), layer)


def draw_effect_overlay(frame: Image.Image, effect: str, t: float) -> Image.Image:
    if effect == "none":
        return frame
    ov = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    cx, cy = WIDTH // 2, HEIGHT // 2 - 40
    if effect == "speed_lines":
        for i in range(36):
            ang = (2 * math.pi * i / 36) + (t * 2.5)
            r0, r1 = 360, 1280
            x0, y0 = cx + math.cos(ang) * r0, cy + math.sin(ang) * r0
            x1, y1 = cx + math.cos(ang) * r1, cy + math.sin(ang) * r1
            d.line([(x0, y0), (x1, y1)], fill=(255, 255, 255, 115), width=6)
    elif effect == "flash_white":
        alpha = int(max(0, 1.0 - t * 3.5) * 220)
        d.rectangle([0, 0, WIDTH, HEIGHT], fill=(255, 255, 255, alpha))
    elif effect == "red_alert":
        pulse = int((0.5 + 0.5 * math.sin(t * 14)) * 120)
        d.rectangle([0, 0, WIDTH, HEIGHT], fill=(220, 38, 38, pulse))
    return Image.alpha_composite(frame.convert("RGBA"), ov).convert("RGB")


def active_word_at(words: list[dict], t_abs: float) -> str:
    for w in words:
        if float(w.get("start", 0.0)) <= t_abs <= float(w.get("end", 0.0)) + 0.08:
            return str(w.get("word", "")).strip()
    return ""


def main():
    os.makedirs("build/frames", exist_ok=True)
    with open("build/script.json", "r", encoding="utf-8") as f:
        script = json.load(f)
    with open("build/voice_timestamps.json", "r", encoding="utf-8") as f:
        voice_meta = json.load(f)
    with open("config/characters.json", "r", encoding="utf-8") as f:
        chars_db = (json.load(f).get("characters") or {})

    scenes = script.get("scenes", [])
    starts = voice_meta.get("scene_starts", [])
    durations = voice_meta.get("scene_durations", [])
    total_dur = float(voice_meta.get("duration", sum(durations) or 45.0))
    words = voice_meta.get("words", [])
    audio_path = voice_meta.get("audio_path", "build/audio_final.wav")

    envelope = load_audio_envelope(audio_path, total_dur, SAMPLE_FPS)
    font_sign = load_font(54)
    font_badge = load_font(52)
    font_word = load_font(92)

    frame_idx = 0
    for idx, sc in enumerate(scenes):
        t0 = starts[idx] if idx < len(starts) else 0.0
        dur = durations[idx] if idx < len(durations) else (total_dur / max(1, len(scenes)))
        n_frames = max(1, int(dur * SAMPLE_FPS))
        char_cfg = chars_db.get(sc.get("character", "main hero")) or next(iter(chars_db.values()), {})

        for k in range(n_frames):
            t_local = k / SAMPLE_FPS
            t_abs = t0 + t_local
            env_idx = min(len(envelope) - 1, int(t_abs * SAMPLE_FPS))
            mouth = envelope[env_idx] if envelope else 0.0

            bg = draw_environment(sc.get("location", "classroom"), sc.get("sign_or_board_text", ""), t_abs, font_sign)

            cam = sc.get("camera", "zoom_in")
            prog = k / max(1, n_frames - 1)
            zoom = 1.0 + (0.14 * prog if cam in ("zoom_in", "close_up") else (0.12 * (1.0 - prog) if cam == "zoom_out" else 0.05))
            pan_x = int(math.sin(prog * math.pi) * (90 if cam == "pan_right" else (-90 if cam == "pan_left" else 0)))
            shake_x = int(math.sin(t_abs * 42) * 18) if cam == "shake" else 0
            shake_y = int(math.cos(t_abs * 38) * 14) if cam == "shake" else 0

            zw, zh = int(WIDTH * zoom), int(HEIGHT * zoom)
            bg_z = bg.resize((zw, zh), Image.Resampling.LANCZOS)
            cx0 = max(0, min(zw - WIDTH, (zw - WIDTH) // 2 + pan_x + shake_x))
            cy0 = max(0, min(zh - HEIGHT, (zh - HEIGHT) // 2 + shake_y))
            frame = bg_z.crop((cx0, cy0, cx0 + WIDTH, cy0 + HEIGHT))

            draw_roblox_character(
                frame,
                char_cfg,
                sc.get("expression", "normal"),
                sc.get("badge_text", ""),
                sc.get("badge_style", "default"),
                t_abs,
                mouth,
                font_badge,
            )
            frame = draw_effect_overlay(frame, sc.get("effect", "none"), t_local)

            # ترجمة كلمة واحدة بحجم كبير في الأسفل الأوسط مع pop خفيف
            word = active_word_at(words, t_abs) or str(sc.get("text", "")).split()[0]
            if word:
                shaped_w = shape_ar(word)
                pop_scale = 1.0 + 0.14 * math.sin(min(1.0, (k % 6) / 6.0) * math.pi)
                w_font = load_font(int(92 * pop_scale))
                draw = ImageDraw.Draw(frame)
                bbox = draw.textbbox((0, 0), shaped_w, font=w_font)
                ww, wh = bbox[2] - bbox[0], bbox[3] - bbox[1]
                wx = (WIDTH - ww) // 2
                wy = 1530 + (92 - wh) // 2
                for ox, oy in ((-5, 0), (5, 0), (0, -5), (0, 5), (-4, -4), (4, 4), (4, -4), (-4, 4)):
                    draw.text((wx + ox, wy + oy), shaped_w, fill=(0, 0, 0), font=w_font)
                draw.text((wx + 5, wy + 7), shaped_w, fill=(15, 23, 42), font=w_font)
                draw.text((wx, wy), shaped_w, fill=(255, 255, 255), font=w_font)

            frame.save(f"build/frames/f_{frame_idx:05d}.png")
            frame_idx += 1

    out_video = "build/final_short.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-framerate", str(SAMPLE_FPS), "-i", "build/frames/f_%05d.png",
            "-i", audio_path,
            "-vf", f"fps={FPS},scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-shortest",
            out_video,
        ],
        check=True,
    )
    subprocess.run(["cp", out_video, "build/short.mp4"], check=True)

    with open("build/meta.json", "w", encoding="utf-8") as f:
        json.dump(
            {
                "title": script.get("title", "قصة روبلوكس")[:95],
                "description": script.get("description", ""),
                "tags": script.get("tags", []),
                "topic_key": script.get("topic_key", ""),
            },
            f,
            ensure_ascii=False,
            indent=2,
        )

    print(f"Rendered {out_video} ({frame_idx} sampled frames).")


if __name__ == "__main__":
    main()
