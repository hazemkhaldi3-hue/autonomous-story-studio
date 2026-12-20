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

url = os.environ.get("GROQ_API_URL", "https://api.groq.com/openai/v1/chat/completions").strip()
headers = {
    "Authorization": f"Bearer {api_key}",
    "Content-Type": "application/json",
}

models = [
    os.environ.get("GROQ_MODEL", "").strip(),
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
    "gemma2-9b-it",
    "qwen/qwen3-32b",
    "deepseek-r1-distill-llama-70b",
]
models = [m for i, m in enumerate(models) if m and m not in models[:i]]

# محاولة جلب قائمة النماذج المتاحة للحساب ووضعها في المقدمة إذا أمكن
try:
    models_resp = requests.get(
        "https://api.groq.com/openai/v1/models",
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=20,
    )
    if models_resp.ok:
        available_ids = [item.get("id", "") for item in models_resp.json().get("data", [])]
        preferred = [
            m for m in available_ids
            if any(k in m.lower() for k in ("llama", "qwen", "gemma", "gpt-oss", "kimi"))
            and "whisper" not in m.lower()
            and "guard" not in m.lower()
        ]
        models = [m for i, m in enumerate(preferred + models) if m and m not in (preferred + models)[:i]]
except Exception:
    pass

resp = None
used_model = None
errors = []

for model_name in models:
    payload = {
        "model": model_name,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.7,
    }
    r = requests.post(url, headers=headers, json=payload, timeout=60)
    if r.status_code in (400, 404):
        errors.append(f"{model_name} -> {r.status_code}: {r.text[:200]}")
        continue
    r.raise_for_status()
    resp = r
    used_model = model_name
    break

if resp is None:
    raise RuntimeError("No working Groq model found. Details: " + " | ".join(errors))

content = resp.json()["choices"][0]["message"]["content"].strip()
os.makedirs("build", exist_ok=True)
with open("build/script.json", "w", encoding="utf-8") as f:
    f.write(content)
print(f"Saved build/script.json using model: {used_model}")
