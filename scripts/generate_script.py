import json
import os
import re
import requests

API_KEY = os.environ["GROQ_API_KEY"]
CKPT_PATH = "state/checkpoint.json"
MEMORY_PATH = "state/story_memory.json"
PREMISE_PATH = "config/story_premise.json"
CHARS_PATH = "config/characters.json"
OUT_PATH = "build/script.json"


def load_json(path: str, default):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return default


def extract_json_object(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.MULTILINE).strip()
    start, end = text.find("{"), text.rfind("}") + 1
    if start != -1 and end > start:
        return json.loads(text[start:end])
    return {}


def pick_groq_models() -> list[str]:
    candidates = [
        os.environ.get("GROQ_MODEL", "").strip(),
        "llama-3.3-70b-versatile",
        "qwen/qwen3-32b",
        "llama-3.1-8b-instant",
    ]
    ordered = []
    try:
        r = requests.get(
            "https://api.groq.com/openai/v1/models",
            headers={"Authorization": f"Bearer {API_KEY}"},
            timeout=20,
        )
        if r.ok:
            ids = [x.get("id", "") for x in r.json().get("data", [])]
            preferred = [
                m for m in ids
                if any(k in m.lower() for k in ("llama", "qwen", "gpt-oss", "kimi", "gemma"))
                and not any(b in m.lower() for b in ("whisper", "guard", "tts", "embed", "safeguard"))
            ]
            ordered.extend(preferred)
    except Exception:
        pass

    for m in candidates:
        if m and m not in ordered:
            ordered.append(m)
    return ordered


def main():
    ckpt = load_json(CKPT_PATH, {"last_episode": 0})
    memory = load_json(MEMORY_PATH, {"current_arc": None, "completed_arcs": []})
    premise = load_json(PREMISE_PATH, {})

    total_ep = int(ckpt.get("last_episode", 0)) + 1
    current_arc = memory.get("current_arc")
    completed_arcs = list(memory.get("completed_arcs", []))

    start_new_arc = (
        not current_arc
        or int(current_arc.get("episode_in_arc", 0)) >= int(current_arc.get("planned_episodes", 4))
    )

    past_titles = [a.get("title", "") for a in completed_arcs[-8:]]

    if start_new_arc:
        arc_directive = (
            "ابتكر قصة 2D جديدة كلياً ومختلفة عن السابق (مثلاً: مدينة تقيس الصدق، سوق يقايض الذكريات، "
            "أو برج يوزع الأقدار مقابل ثمن). اختر 2 إلى 3 شخصيات بأسماء وأدوار واضحة، وحدد planned_episodes بين 3 و5."
        )
    else:
        ep_in_arc = int(current_arc.get("episode_in_arc", 0)) + 1
        arc_directive = (
            f"أكمل القصة الحالية '{current_arc.get('title')}' في الحلقة {ep_in_arc} من "
            f"{current_arc.get('planned_episodes')} مع الحفاظ على نفس الشخصيات وتصعيد درامي حقيقي."
        )

    prompt = (
        "أنت كاتب ومخرج قصص قصيرة عمودية (9:16) للعربية.\n"
        f"{arc_directive}\n"
        f"قواعد القصة: {json.dumps(premise.get('story_rules', []), ensure_ascii=False)}\n"
        f"قصص سابقة لتجنب تكرارها: {json.dumps(past_titles, ensure_ascii=False)}\n"
        f"ذاكرة القصة الحالية: {json.dumps(current_arc, ensure_ascii=False)}\n"
        "اكتب سيناريو من 7 إلى 9 مشاهد، مجموع السرد حوالي 135 إلى 175 كلمة عربية (نحو 50-65 ثانية).\n"
        "اجعل الجمل قصيرة ومؤثرة ومناسبة للإلقاء القصصي لا للتقارير.\n"
        "أعد JSON فقط بهذا الشكل:\n"
        "{\n"
        '  "arc_title": "عنوان القصة",\n'
        '  "planned_episodes": 4,\n'
        '  "episode_title": "عنوان الحلقة",\n'
        '  "summary_update": "ملخص قصير للحدث",\n'
        '  "is_arc_ending": false,\n'
        '  "characters": [\n'
        '    {"id": "lead", "name": "الاسم", "role": "protagonist|rival|mentor", "palette": "cobalt|crimson|emerald|amber"}\n'
        "  ],\n"
        '  "scenes": [\n'
        '    {\n'
        '      "speaker": "narrator|lead|rival|mentor",\n'
        '      "narration": "جملة السرد أو الحوار",\n'
        '      "caption": "سطر ترجمة قصير جداً (حتى 6 كلمات)",\n'
        '      "setting": "city|night|market|ruins|lab",\n'
        '      "shot": "wide|medium|closeup",\n'
        '      "emotion": "calm|tension|shock|determined|triumph",\n'
        '      "camera": "zoom_in|zoom_out|pan_right|pan_left|shake",\n'
        '      "rate": "+0%",\n'
        '      "pitch": "+0Hz"\n'
        "    }\n"
        "  ]\n"
        "}"
    )

    url = os.environ.get("GROQ_API_URL", "https://api.groq.com/openai/v1/chat/completions").strip()
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}

    data = {}
    used_model = None
    for model_name in pick_groq_models():
        r = requests.post(
            url,
            headers=headers,
            json={
                "model": model_name,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.85,
            },
            timeout=90,
        )
        if r.status_code in (400, 404, 429):
            continue
        r.raise_for_status()
        raw = r.json()["choices"][0]["message"]["content"]
        parsed = extract_json_object(raw)
        if parsed.get("scenes"):
            data = parsed
            used_model = model_name
            break

    if not data.get("scenes"):
        raise RuntimeError("Groq did not return a valid scenes JSON payload.")

    planned = max(2, min(6, int(data.get("planned_episodes", 4) or 4)))
    prev_ep = 0 if start_new_arc else int(current_arc.get("episode_in_arc", 0))
    new_ep_in_arc = prev_ep + 1

    chars = data.get("characters") or (current_arc.get("characters") if current_arc else [])
    history = list(current_arc.get("history", [])) if (current_arc and not start_new_arc) else []
    history.append(data.get("summary_update", ""))

    updated_arc = {
        "arc_id": total_ep if start_new_arc else current_arc.get("arc_id", total_ep),
        "title": data.get("arc_title", f"قصة {total_ep}"),
        "planned_episodes": planned,
        "episode_in_arc": new_ep_in_arc,
        "characters": chars,
        "history": history[-8:],
    }

    if new_ep_in_arc >= planned or bool(data.get("is_arc_ending")):
        completed_arcs.append({
            "title": updated_arc["title"],
            "summary": " | ".join(history[-3:]),
        })
        memory["current_arc"] = None
    else:
        memory["current_arc"] = updated_arc

    memory["completed_arcs"] = completed_arcs[-30:]

    os.makedirs("state", exist_ok=True)
    os.makedirs("config", exist_ok=True)
    os.makedirs("build", exist_ok=True)

    with open(MEMORY_PATH, "w", encoding="utf-8") as f:
        json.dump(memory, f, ensure_ascii=False, indent=2)
    with open(CHARS_PATH, "w", encoding="utf-8") as f:
        json.dump({"characters": chars}, f, ensure_ascii=False, indent=2)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print(f"Generated {len(data['scenes'])} scenes for '{updated_arc['title']}' ({new_ep_in_arc}/{planned}) using {used_model}")


if __name__ == "__main__":
    main()
