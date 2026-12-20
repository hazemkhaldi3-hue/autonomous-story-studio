import json
import os
import requests

api_key = os.environ["GROQ_API_KEY"]
with open("config/characters.json", "r", encoding="utf-8") as f:
    chars = json.load(f)
with open("state/checkpoint.json", "r", encoding="utf-8") as f:
    ckpt = json.load(f)

next_ep = ckpt.get("last_episode", 0) + 1
prompt = (
    f"اكتب سيناريو قصير جداً لـ YouTube Shorts (حوالي 60-90 كلمة بالعربية) للحلقة رقم {next_ep} "
    f"باستخدام الشخصيات التالية: {json.dumps(chars, ensure_ascii=False)}. "
    "أعد النتيجة كـ JSON فقط بالمفاتيح: title, hook, narration, outro."
)

resp = requests.post(
    "https://api.groq.com/openai/v1/chat/completions",
    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    json={
        "model": "llama-3.3-70b-versatile",
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.7,
    },
    timeout=60,
)
resp.raise_for_status()
content = resp.json()["choices"][0]["message"]["content"].strip()
os.makedirs("build", exist_ok=True)
with open("build/script.json", "w", encoding="utf-8") as f:
    f.write(content)
print("Saved build/script.json")
