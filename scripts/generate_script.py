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

endpoints = [
    os.environ.get("GROQ_API_URL", "").strip(),
    "https://api.groq.com/v1/chat/completions",
    "https://api.groq.com/openai/v1/chat/completions",
]
endpoints = [u for u in endpoints if u]

payload = {
    "model": "llama-3.3-70b-versatile",
    "messages": [{"role": "user", "content": prompt}],
    "temperature": 0.7,
}
headers = {
    "Authorization": f"Bearer {api_key}",
    "Content-Type": "application/json",
}

resp = None
last_err = None
for url in endpoints:
    r = requests.post(url, headers=headers, json=payload, timeout=60)
    if r.status_code == 404:
        last_err = f"404 from {url}: {r.text[:300]}"
        continue
    r.raise_for_status()
    resp = r
    break

if resp is None:
    raise RuntimeError(f"All Groq endpoints returned 404. Last error: {last_err}")

content = resp.json()["choices"][0]["message"]["content"].strip()
os.makedirs("build", exist_ok=True)
with open("build/script.json", "w", encoding="utf-8") as f:
    f.write(content)
print("Saved build/script.json")
