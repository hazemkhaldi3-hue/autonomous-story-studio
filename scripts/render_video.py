import json
import os
import subprocess
from PIL import Image, ImageDraw, ImageFont

# الإعدادات الأساسية لـ YouTube Shorts (9:16)
WIDTH = 1080
HEIGHT = 1920
FPS = 30
DURATION_SEC = 6

# مناطق أمان (Safe Zones) لتجنب أزرار Shorts وتسهيل التجميع لاحقاً
SAFE_LEFT = 80
SAFE_RIGHT = WIDTH - 80
SAFE_TOP = 160
SAFE_BOTTOM = HEIGHT - 280


def load_font(size: int):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                pass
    return ImageFont.load_default()


def main():
    os.makedirs("build/frames", exist_ok=True)

    with open("config/characters.json", "r", encoding="utf-8") as f:
        config_data = json.load(f)
    chars = config_data.get("characters", [])

    raw = ""
    if os.path.exists("build/script.json"):
        with open("build/script.json", "r", encoding="utf-8") as f:
            raw = f.read()

    start, end = raw.find("{"), raw.rfind("}") + 1
    if start != -1 and end > 0:
        try:
            script = json.loads(raw[start:end])
        except json.JSONDecodeError:
            script = {}
    else:
        script = {}

    title = str(script.get("title", "Episode Short")).strip() or "Episode Short"
    hook = str(script.get("hook", "")).strip()

    # إنشاء إطار 1080x1920 مع هامش أمان للشخصيات والعنوان
    img = Image.new("RGB", (WIDTH, HEIGHT), "#0F172A")
    draw = ImageDraw.Draw(img)

    title_font = load_font(54)
    hook_font = load_font(36)

    # شريط علوي للعنوان ضمن منطقة الأمان
    draw.text((SAFE_LEFT, SAFE_TOP), title[:45], fill="#F8FAFC", font=title_font)

    # رسم كتل الشخصيات في المنتصف مع تباعد ثابت
    char_count = max(1, min(len(chars), 3))
    usable_w = SAFE_RIGHT - SAFE_LEFT
    box_w = 220
    box_h = 300
    gap = max(40, (usable_w - char_count * box_w) // (char_count + 1))
    box_y = (HEIGHT // 2) - (box_h // 2)

    for i in range(char_count):
        c = chars[i] if i < len(chars) else {}
        color = c.get("color", "#3B82F6")
        x0 = SAFE_LEFT + gap + i * (box_w + gap)
        y0 = box_y
        x1 = x0 + box_w
        y1 = y0 + box_h
        draw.rounded_rectangle([x0, y0, x1, y1], radius=24, fill=color, outline="#E2E8F0", width=4)

    # نص تمهيدي أعلى منطقة الأزرار السفلية
    if hook:
        draw.text((SAFE_LEFT, SAFE_BOTTOM - 120), hook[:70], fill="#E2E8F0", font=hook_font)

    frame_path = "build/frames/frame.png"
    img.save(frame_path)

    # رندرة فيديو 1080x1920 @ 30fps مع صوت متوافق لدمج المقاطع لاحقاً
    vf_chain = (
        f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
        f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2:color=#0F172A,"
        f"fade=t=in:st=0:d=0.25,fade=t=out:st={max(0.5, DURATION_SEC - 0.25)}:d=0.25"
    )

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loop",
            "1",
            "-framerate",
            str(FPS),
            "-i",
            frame_path,
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=44100:cl=mono",
            "-t",
            str(DURATION_SEC),
            "-vf",
            vf_chain,
            "-c:v",
            "libx264",
            "-profile:v",
            "high",
            "-level",
            "4.1",
            "-r",
            str(FPS),
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-ar",
            "44100",
            "-shortest",
            "build/short.mp4",
        ],
        check=True,
    )

    with open("build/meta.json", "w", encoding="utf-8") as f:
        json.dump({"title": title[:95]}, f, ensure_ascii=False)

    print("Rendered build/short.mp4 (1080x1920 @ 30fps)")


if __name__ == "__main__":
    main()
