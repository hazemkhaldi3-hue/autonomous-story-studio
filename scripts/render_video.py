import glob
import json
import math
import os
import subprocess
from PIL import Image, ImageDraw, ImageFilter

WIDTH, HEIGHT = 1080, 1920
FPS = 30
SAMPLE_FPS = 12

PALETTES = {
    "cobalt": ((16, 26, 56), (56, 189, 248)),
    "crimson": ((54, 15, 28), (244, 63, 94)),
    "emerald": ((12, 46, 38), (52, 211, 153)),
    "amber": ((56, 32, 12), (251, 191, 36)),
}

SETTINGS = {
    "city": ((15, 23, 42), (51, 65, 85), (148, 163, 184)),
    "night": ((8, 12, 28), (30, 27, 75), (129, 140, 248)),
    "market": ((45, 24, 16), (146, 64, 14), (251, 191, 36)),
    "ruins": ((28, 25, 23), (87, 83, 78), (214, 211, 209)),
    "lab": ((9, 30, 46), (14, 116, 144), (103, 232, 249)),
}


def ass_time(sec: float) -> str:
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def find_asset(paths: list[str]) -> str | None:
    for p in paths:
        if os.path.exists(p):
            return p
        matches = sorted(glob.glob(p))
        if matches:
            return matches[0]
    return None


def build_ass(scenes: list[dict], durations: list[float], out_ass: str):
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {WIDTH}\n"
        f"PlayResY: {HEIGHT}\n"
        "WrapStyle: 2\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Caption,Noto Sans Arabic,62,&H00FFFFFF,&H000F172A,&H96000000,-1,0,0,0,100,100,0,0,3,4,2,2,80,80,290,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    events = []
    cur = 0.0
    for sc, dur in zip(scenes, durations):
        text = (sc.get("caption") or "").strip().replace("\n", " ")
        if text:
            start_s = ass_time(cur + 0.1)
            end_s = ass_time(max(cur + 0.4, cur + dur - 0.25))
            events.append(f"Dialogue: 0,{start_s},{end_s},Caption,,0,0,0,,{text}")
        cur += dur

    with open(out_ass, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(events) + "\n")


def render_fallback_city(setting: str, t: float) -> Image.Image:
    sky_c, mid_c, accent = SETTINGS.get(setting, SETTINGS["city"])
    img = Image.new("RGB", (WIDTH, HEIGHT), sky_c)
    draw = ImageDraw.Draw(img)

    # سماء متدرجة + هالة قمر/أفق
    for y in range(0, 1280, 4):
        ratio = y / 1280.0
        r = int(sky_c[0] * (1 - ratio) + mid_c[0] * ratio)
        g = int(sky_c[1] * (1 - ratio) + mid_c[1] * ratio)
        b = int(sky_c[2] * (1 - ratio) + mid_c[2] * ratio)
        draw.line([(0, y), (WIDTH, y)], fill=(r, g, b))

    moon_x = 830 + int(math.sin(t * 0.2) * 18)
    draw.ellipse([moon_x - 90, 260 - 90, moon_x + 90, 260 + 90], fill=accent)

    # طبقة مباني خلفية
    pan_far = int(math.sin(t * 0.4) * 24)
    for i in range(-1, 8):
        bx = i * 170 + pan_far
        bh = 340 + ((i * 97) % 240)
        draw.rectangle([bx, 1260 - bh, bx + 150, 1260], fill=(24, 34, 54))

    # طبقة مباني متوسطة مع نوافذ
    pan_mid = int(math.sin(t * 0.8) * 45)
    for i in range(-1, 7):
        bx = i * 200 + pan_mid
        bh = 250 + ((i * 131) % 210)
        top = 1290 - bh
        draw.rectangle([bx, top, bx + 175, 1290], fill=mid_c)
        for wy in range(top + 28, 1240, 56):
            for wx in range(bx + 24, bx + 150, 46):
                if ((i * 7 + wy + wx) % 5) == 0:
                    draw.rectangle([wx, wy, wx + 22, wy + 28], fill=accent)

    # أرضية الشارع
    draw.rectangle([0, 1260, WIDTH, HEIGHT], fill=(12, 17, 29))
    draw.line([(0, 1260), (WIDTH, 1260)], fill=accent, width=5)
    return img


def draw_character_layer(canvas: Image.Image, ch: dict, emotion: str, shot: str, t: float, cx: int):
    role = ch.get("role", "protagonist")
    palette = PALETTES.get(ch.get("palette", "cobalt"), PALETTES["cobalt"])
    custom_sprite = find_asset([
        f"assets/characters/{role}/{emotion}.png",
        f"assets/characters/{role}/idle.png",
        f"assets/characters/{ch.get('id', '')}/{emotion}.png",
    ])

    bob = int(math.sin(t * 4.5) * 10)
    if custom_sprite:
        sprite = Image.open(custom_sprite).convert("RGBA")
        target_h = 980 if shot == "closeup" else 760
        ratio = target_h / max(1, sprite.height)
        sprite = sprite.resize((max(1, int(sprite.width * ratio)), target_h), Image.Resampling.LANCZOS)
        y_pos = (1320 if shot == "closeup" else 1275) - target_h + bob
        canvas.paste(sprite, (cx - sprite.width // 2, y_pos), sprite)
        return

    # بورتريه 2D منسّق كاحتياطي إذا لم تُرفع صور شخصيات بعد
    layer = Image.new("RGBA", (420, 620), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    primary, rim = palette

    d.ellipse([50, 290, 370, 610], fill=primary + (255,), outline=rim + (255,), width=6)
    d.rounded_rectangle([105, 70, 315, 310], radius=68, fill=(242, 206, 174, 255), outline=(15, 23, 42, 255), width=6)
    d.rounded_rectangle([98, 52, 322, 145], radius=45, fill=rim + (255,))

    # عيون حسب الانفعال
    eye_y = 185
    if emotion == "shock":
        d.ellipse([142, eye_y - 16, 184, eye_y + 24], fill=(15, 23, 42, 255))
        d.ellipse([236, eye_y - 16, 278, eye_y + 24], fill=(15, 23, 42, 255))
    else:
        d.rounded_rectangle([146, eye_y - 8, 184, eye_y + 14], radius=6, fill=(15, 23, 42, 255))
        d.rounded_rectangle([236, eye_y - 8, 274, eye_y + 14], radius=6, fill=(15, 23, 42, 255))

    if emotion == "triumph":
        d.arc([168, 222, 252, 268], start=10, end=170, fill=(15, 23, 42, 255), width=7)
    elif emotion == "tension":
        d.line([(172, 252), (248, 240)], fill=(15, 23, 42, 255), width=7)
    else:
        d.ellipse([190, 238, 230, 268], fill=(127, 29, 29, 255))

    scale = 1.25 if shot == "closeup" else 1.0
    layer = layer.resize((int(layer.width * scale), int(layer.height * scale)), Image.Resampling.LANCZOS)
    y_pos = (1320 if shot == "closeup" else 1280) - layer.height + bob
    canvas.paste(layer, (cx - layer.width // 2, y_pos), layer)


def main():
    os.makedirs("build/frames", exist_ok=True)
    with open("build/script.json", "r", encoding="utf-8") as f:
        script = json.load(f)
    with open("build/voice_meta.json", "r", encoding="utf-8") as f:
        voice_meta = json.load(f)

    scenes = script.get("scenes", [])
    chars = script.get("characters", [])
    durations = voice_meta["durations"]

    ass_path = "build/captions.ass"
    build_ass(scenes, durations, ass_path)

    frame_idx = 0
    for idx, (sc, dur) in enumerate(zip(scenes, durations)):
        n_frames = max(1, int(dur * SAMPLE_FPS))
        setting = sc.get("setting", "city")
        shot = sc.get("shot", "medium")
        emotion = sc.get("emotion", "calm")
        camera = sc.get("camera", "zoom_in")
        speaker = sc.get("speaker", "narrator")

        bg_asset = find_asset([
            f"assets/backgrounds/{setting}/scene.png",
            f"assets/backgrounds/{setting}/*.png",
        ])

        focus_idx = 0
        for i, c in enumerate(chars):
            if c.get("id") == speaker or c.get("role") == speaker:
                focus_idx = i
                break

        for k in range(n_frames):
            t = k / SAMPLE_FPS
            progress = k / max(1, n_frames - 1)

            if bg_asset:
                bg = Image.open(bg_asset).convert("RGB").resize((WIDTH + 160, HEIGHT + 160), Image.Resampling.LANCZOS)
                crop_x = int(80 + math.sin(t * 0.6 + idx) * 50)
                crop_y = int(80 + (progress - 0.5) * 40)
                frame = bg.crop((crop_x, crop_y, crop_x + WIDTH, crop_y + HEIGHT))
            else:
                frame = render_fallback_city(setting, t + idx * 2.1)

            # حركة كاميرا خفيفة (Zoom / Shake)
            if camera == "zoom_in":
                z = 1.0 + 0.08 * progress
                nw, nh = int(WIDTH * z), int(HEIGHT * z)
                zoomed = frame.resize((nw, nh), Image.Resampling.LANCZOS)
                frame = zoomed.crop(((nw - WIDTH) // 2, (nh - HEIGHT) // 2, (nw + WIDTH) // 2, (nh + HEIGHT) // 2))
            elif camera == "shake":
                dx = int(math.sin(t * 28.0) * 14)
                dy = int(math.cos(t * 24.0) * 10)
                frame = frame.transform(frame.size, Image.Transform.AFFINE, (1, 0, -dx, 0, 1, -dy))

            rgba = frame.convert("RGBA")
            if chars:
                if shot == "closeup":
                    draw_character_layer(rgba, chars[focus_idx % len(chars)], emotion, "closeup", t, WIDTH // 2)
                else:
                    shown = chars[:2]
                    positions = [320, 760] if len(shown) == 2 else [WIDTH // 2]
                    for c_i, ch in enumerate(shown):
                        em = emotion if c_i == (focus_idx % len(shown)) else "calm"
                        draw_character_layer(rgba, ch, em, "medium", t + c_i * 0.7, positions[c_i])

            # تظليل سفلي خفيف لقراءة الترجمة
            vignette = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
            vd = ImageDraw.Draw(vignette)
            vd.rectangle([0, 1450, WIDTH, HEIGHT], fill=(5, 8, 18, 150))
            rgba = Image.alpha_composite(rgba, vignette)

            final_frame = rgba.convert("RGB").filter(ImageFilter.SMOOTH)
            final_frame.save(f"build/frames/f_{frame_idx:05d}.png")
            frame_idx += 1

    voice_wav = "build/voice_final.wav"
    vf = (
        f"fps={FPS},scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
        f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2,"
        f"subtitles={ass_path}:fontsdir=/usr/share/fonts/truetype/noto"
    )
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-framerate", str(SAMPLE_FPS), "-i", "build/frames/f_%05d.png",
            "-i", voice_wav,
            "-vf", vf,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-shortest",
            "build/short.mp4",
        ],
        check=True,
    )

    ep_title = script.get("episode_title") or script.get("arc_title") or "حلقة قصصية"
    with open("build/meta.json", "w", encoding="utf-8") as f:
        json.dump({"title": ep_title[:95]}, f, ensure_ascii=False)

    print(f"Rendered build/short.mp4 ({frame_idx} frames)")


if __name__ == "__main__":
    main()
