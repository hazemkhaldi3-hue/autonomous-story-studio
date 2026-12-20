import hashlib
import json
import os
import random
import re
import requests

API_KEY = os.environ["GROQ_API_KEY"]
PREMISE_PATH = "config/story_premise.json"
CHARS_PATH = "config/characters.json"
CKPT_PATH = "state/checkpoint.json"
REG_PATH = "state/published_registry.json"
MEM_PATH = "state/story_memory.json"
OUT_PATH = "build/script.json"

VALID_LOCATIONS = [
    "school_exterior",
    "classroom",
    "court",
    "city_street",
    "graveyard",
    "secret_lab",
    "office",
]
VALID_CHARS = [
    "main hero",
    "best friend",
    "bully",
    "teacher",
    "principal/villain",
    "side character",
]
VALID_EXPRESSIONS = [
    "normal",
    "worried_sweat",
    "shocked_stars",
    "angry",
    "laugh",
    "smug",
    "crying",
]
VALID_BADGE_STYLES = ["default", "danger", "gold_glow"]
VALID_CAMERAS = ["zoom_in", "zoom_out", "pan_left", "pan_right", "shake", "close_up"]
VALID_EFFECTS = ["none", "speed_lines", "flash_white", "red_alert"]
VALID_SFX = ["none", "whoosh", "pop", "ding", "level_up", "shock", "alarm", "boing"]


def load_json(path: str, default):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return default


def parse_json(raw: str) -> dict:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.MULTILINE).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}") + 1
    if start != -1 and end > start:
        return json.loads(cleaned[start:end])
    return {}


def collect_used_keys(registry, memory) -> set[str]:
    used = set()
    if isinstance(registry, list):
        for item in registry:
            if isinstance(item, dict):
                for k in ("topic_key", "title"):
                    if item.get(k):
                        used.add(str(item[k]).strip().lower())
    elif isinstance(registry, dict):
        for item in registry.get("items", []) or registry.get("episodes", []):
            if isinstance(item, dict) and item.get("topic_key"):
                used.add(str(item["topic_key"]).strip().lower())

    if isinstance(memory, dict):
        for arc in memory.get("completed_arcs", []):
            if isinstance(arc, dict) and arc.get("title"):
                used.add(str(arc["title"]).strip().lower())
        for key in memory.get("used_topic_keys", []):
            used.add(str(key).strip().lower())
    return used


def pick_models() -> list[str]:
    env_model = os.environ.get("GROQ_MODEL", "").strip()
    fallback = [env_model, "llama-3.3-70b-versatile", "qwen/qwen3-32b", "llama-3.1-8b-instant"]
    ordered = []
    try:
        r = requests.get(
            "https://api.groq.com/openai/v1/models",
            headers={"Authorization": f"Bearer {API_KEY}"},
            timeout=20,
        )
        if r.ok:
            ids = [m.get("id", "") for m in r.json().get("data", [])]
            for m in ids:
                low = m.lower()
                if any(k in low for k in ("llama", "qwen", "gpt-oss", "kimi", "gemma")) and not any(
                    b in low for b in ("whisper", "guard", "tts", "embed", "safeguard")
                ):
                    ordered.append(m)
    except Exception:
        pass
    for m in fallback:
        if m and m not in ordered:
            ordered.append(m)
    return ordered


def normalize_scene(sc: dict, idx: int) -> dict:
    loc = sc.get("location", "classroom")
    ch = sc.get("character", "main hero")
    expr = sc.get("expression", "normal")
    bstyle = sc.get("badge_style", "default")
    cam = sc.get("camera", "zoom_in")
    eff = sc.get("effect", "none")
    sfx = sc.get("sfx", "none")
    return {
        "text": str(sc.get("text", "")).strip(),
        "location": loc if loc in VALID_LOCATIONS else "classroom",
        "character": ch if ch in VALID_CHARS else "main hero",
        "expression": expr if expr in VALID_EXPRESSIONS else "normal",
        "badge_text": str(sc.get("badge_text", "IQ 0")).strip()[:18],
        "badge_style": bstyle if bstyle in VALID_BADGE_STYLES else "default",
        "sign_or_board_text": str(sc.get("sign_or_board_text", "")).strip()[:45],
        "camera": cam if cam in VALID_CAMERAS else "zoom_in",
        "effect": eff if eff in VALID_EFFECTS else "none",
        "sfx": sfx if sfx in VALID_SFX else "none",
        "beat_index": idx,
    }


def main():
    premise = load_json(PREMISE_PATH, {})
    chars = load_json(CHARS_PATH, {})
    ckpt = load_json(CKPT_PATH, {"last_episode": 0})
    registry = load_json(REG_PATH, [])
    memory = load_json(MEM_PATH, {"completed_arcs": [], "used_topic_keys": []})

    used_keys = collect_used_keys(registry, memory)
    ep_num = int(ckpt.get("last_episode", 0)) + 1
    seed_salt = random.randint(100000, 999999)
    archetypes = premise.get("world_rule_archetypes", [])
    chosen_archetype = random.choice(archetypes) if archetypes else "unique_world_rule"

    prompt = (
        f"اكتب حلقة YouTube Shorts رقم {ep_num} (بذرة عشوائية: {seed_salt}) بأسلوب قصص روبلوكس الفيروسية "
        "(مثل 'في هذا العالم...' أو 'من IQ 0 إلى ∞').\n"
        f"النمط الملهم (لا تنسخه حرفياً، اخترع قاعدة عالم جديدة ومختلفة): {chosen_archetype}\n"
        "اللغة: لهجة خليجية/بيضاء خفيفة وطبيعية جداً وسريعة ومضحكة، جمل قصيرة وحادة، تصعيد، قلبة، وقفلة كوميدية.\n"
        "المدة المستهدفة: 45 إلى 60 ثانية (حوالي 125 إلى 155 كلمة منطوقة).\n"
        "ممنوع استخدام أي من هذه المفاتيح/العناوين السابقة: "
        f"{json.dumps(sorted(used_keys)[-40:], ensure_ascii=False)}\n"
        f"الشخصيات المتاحة: {json.dumps(list((chars.get('characters') or {}).keys()), ensure_ascii=False)}\n"
        "أعد JSON صارماً فقط بدون أي شرح إضافي:\n"
        "{\n"
        '  "topic_key": "unique_snake_case_rule_key",\n'
        '  "title": "عنوان جذاب للـ Shorts",\n'
        '  "description": "وصف قصير",\n'
        '  "tags": ["روبلوكس", "قصص", "Shorts"],\n'
        '  "narration_full": "النص الكامل مع تشكيل خفيف واضح للنطق الصحيح بدون رموز غريبة",\n'
        '  "scenes": [\n'
        "    {\n"
        '      "text": "جملة سريعة",\n'
        '      "location": "school_exterior|classroom|court|city_street|graveyard|secret_lab|office",\n'
        '      "character": "main hero|best friend|bully|teacher|principal/villain|side character",\n'
        '      "expression": "normal|worried_sweat|shocked_stars|angry|laugh|smug|crying",\n'
        '      "badge_text": "IQ 0",\n'
        '      "badge_style": "default|danger|gold_glow",\n'
        '      "sign_or_board_text": "نص قصير على السبورة أو اللافتة",\n'
        '      "camera": "zoom_in|zoom_out|pan_left|pan_right|shake|close_up",\n'
        '      "effect": "none|speed_lines|flash_white|red_alert",\n'
        '      "sfx": "none|whoosh|pop|ding|level_up|shock|alarm|boing"\n'
        "    }\n"
        "  ]\n"
        "}"
    )

    url = os.environ.get("GROQ_API_URL", "https://api.groq.com/openai/v1/chat/completions").strip()
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}

    data = {}
    for model_name in pick_models():
        r = requests.post(
            url,
            headers=headers,
            json={
                "model": model_name,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.95,
                "response_format": {"type": "json_object"},
            },
            timeout=90,
        )
        if r.status_code in (400, 404, 429):
            continue
        r.raise_for_status()
        parsed = parse_json(r.json()["choices"][0]["message"]["content"])
        if parsed.get("scenes"):
            data = parsed
            break

    if not data.get("scenes"):
        raise RuntimeError("Groq did not return a valid scenes JSON.")

    scenes = [normalize_scene(s, i) for i, s in enumerate(data["scenes"]) if str(s.get("text", "")).strip()]
    if not scenes:
        raise RuntimeError("No non-empty scene texts produced.")

    raw_key = str(data.get("topic_key") or data.get("title") or f"ep_{ep_num}_{seed_salt}").strip().lower()
    digest = hashlib.sha1(f"{raw_key}:{seed_salt}".encode("utf-8")).hexdigest()[:8]
    topic_key = raw_key if raw_key not in used_keys else f"{raw_key}_{digest}"

    narration_full = str(data.get("narration_full") or " ".join(s["text"] for s in scenes)).strip()
    narration_full = re.sub(r"[^\u0600-\u06FF0-9\s،.!?؟…\-]", " ", narration_full)
    narration_full = re.sub(r"\s+", " ", narration_full).strip()

    payload = {
        "topic_key": topic_key,
        "title": str(data.get("title") or f"قصة روبلوكس #{ep_num}")[:95],
        "description": str(data.get("description") or "قصة روبلوكس قصيرة."),
        "tags": [str(t) for t in (data.get("tags") or ["روبلوكس", "قصص", "Shorts"])[:12]],
        "narration_full": narration_full,
        "scenes": scenes,
    }

    os.makedirs("build", exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    used_list = list(memory.get("used_topic_keys", []))
    if topic_key not in used_list:
        used_list.append(topic_key)
    memory["used_topic_keys"] = used_list[-100:]
    memory["last_premise"] = {"topic_key": topic_key, "title": payload["title"]}

    os.makedirs("state", exist_ok=True)
    with open(MEM_PATH, "w", encoding="utf-8") as f:
        json.dump(memory, f, ensure_ascii=False, indent=2)

    print(f"Generated topic_key={topic_key} with {len(scenes)} scenes.")


if __name__ == "__main__":
    main()
