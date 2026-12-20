import json
import os
import subprocess
from PIL import Image, ImageDraw

os.makedirs("build/frames", exist_ok=True)
with open("config/characters.json", "r", encoding="utf-8") as f:
    chars = json.load(f).get("characters", [])

raw = open("build/script.json", encoding="utf-8").read()
start, end = raw.find("{"), raw.rfind("}") + 1
script = json.loads(raw[start:end]) if start != -1 and end > 0 else {"title": "Episode 1"}

# إنشاء 6 ثوانٍ كإطار اختبار 1080x1920 (9:16)
img = Image.new("RGB", (1080, 1920), "#111827")
draw = ImageDraw.Draw(img)
x = 220
for c in chars[:2]:
    draw.rectangle([x, 820, x + 220, 1120], fill=c.get("color", "#3B82F6"))
    x += 340
img.save("build/frames/frame.png")

subprocess.run([
    "ffmpeg", "-y",
    "-loop", "1", "-i", "build/frames/frame.png",
    "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
    "-t", "6", "-c:v", "libx264", "-pix_fmt", "yuv420p",
    "-c:a", "aac", "-shortest", "build/short.mp4"
], check=True)

with open("build/meta.json", "w", encoding="utf-8") as f:
    json.dump({"title": script.get("title", "Pilot Short")[:95]}, f, ensure_ascii=False)
print("Rendered build/short.mp4")
