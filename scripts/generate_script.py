import json
import os
import requests

api_key = os.environ["GROQ_API_KEY"]

with open("state/checkpoint.json", "r", encoding="utf-8") as f:
    ckpt = json.load(f)

memory_path = "state/story_memory.json"
memory = {}
if os.path.exists(memory_path):
    with open(memory_path, "r", encoding="utf-8") as f:
        memory = json.load(f)

total_ep = ckpt.get("last_episode", 0) + 1
current_arc = memory.get("current_arc")

start_new_arc = (
    not current_arc
    or current_arc.get("episode_in_arc", 0) >= current_arc.get("planned_episodes", 4)
)

previous_arcs = [a.get("title", "") for a in memory.get("completed_arcs", [])[-5:]]

if start_new_arc:
    mode_instruction = (
        "ابدأ قصة جديدة بالكامل ومختلفة عن القصص السابقة، واخترع لها 2 إلى 3 شخصيات جديدة بأسلوب Roblox "
        "(لكل شخصية: name, role, hair_color, shirt_color, pants_color, skin_color, accent_color). "
        "حدد planned_episodes بين 3 و5 حلقات، واجعل هذه الحلقة هي الحلقة 1 من القصة الجديدة."
    )
else:
    ep_num = current_arc.get("episode_in_arc", 0) + 1
    mode_instruction = (
        f"أكمل القصة الحالية '{current_arc.get('title')}' في الحلقة {ep_num} من {current_arc.get('planned_episodes')}, "
        "وحافظ على نفس الشخصيات وألوانهم وأدوارهم مع تطور درامي واضح نحو الخاتمة."
    )

prompt = (
    "أنت مخرج ومؤلف فيديوهات YouTube Shorts عمودية (9:16) بالعربية.\n"
    f"{mode_instruction}\n"
    f"قصص سابقة لتجنب تكرارها: {json.dumps(previous_arcs, ensure_ascii=False)}\n"
    f"ذاكرة القصة الحالية: {json.dumps(current_arc, ensure_ascii=False)}\n"
    "المطلوب: سيناريو من 6 إلى 8 مشاهد يغطي قراءة صوتية بحوالي 45-60 ثانية (حوالي 120-150 كلمة).\n"
    "أعد JSON فقط بهذا الشكل:\n"
    "{"
    '  "arc_title": "اسم القصة",'
    '  "planned_episodes": 4,'
    '  "episode_title": "عنوان الحلقة",'
    '  "summary_update": "ملخص قصير لما حدث في هذه الحلقة",'
    '  "is_arc_ending": false,'
    '  "characters": ['
    '    {"name": "اسم", "role": "دور", "skin_color": "#F3C69F", "hair_color": "#1E293B", "shirt_color": "#2563EB", "pants_color": "#0F172A", "accent_color": "#F59E0B"}'
    "  ],"
    '  "scenes": ['
    '    {"narration": "جملة السرد", "caption": "نص قصير للشاشة", "setting": "city|forest|lab|night|arena", "action": "talk|walk|shock|celebrate", "focus_char": 0}'
    "  ]"
    "}"
)

url = os.environ.get("GROQ_API_URL", "https://api.groq.com/openai/v1/chat/completions").strip()
headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

models = [
    os.environ.get("GROQ_MODEL", "").strip(),
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
    "qwen/qwen3-32b",
]
models = [m for i, m in enumerate(models) if m and m not in models[:i]]

try:
    m_resp = requests.get(
        "https://api.groq.com/openai/v1/models",
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=20,
    )
    if m_resp.ok:
        avail = [x.get("id", "") for x in m_resp.json().get("data", [])]
        picked = [
            m for m in avail
            if any(k in m.lower() for k in ("llama", "qwen", "gemma", "gpt-oss", "kimi"))
            and not any(bad in m.lower() for bad in ("whisper", "guard", "tts", "embed"))
        ]
        models = [m for i, m in enumerate(picked + models) if m and m not in (picked + models)[:i]]
except Exception:
    pass

resp = None
used_model = None
for m in models:
    r = requests.post(
        url,
        headers=headers,
        json={"model": m, "messages": [{"role": "user", "content": prompt}], "temperature": 0.85},
        timeout=90,
    )
    if r.status_code in (400, 404):
        continue
    r.raise_for_status()
    resp = r
    used_model = m
    break

if resp is None:
    raise RuntimeError("No compatible Groq model responded.")

raw = resp.json()["choices"][0]["message"]["content"].strip()
start, end = raw.find("{"), raw.rfind("}") + 1
data = json.loads(raw[start:end]) if start != -1 and end > 0 else {}

if not data.get("scenes"):
    data = {
        "arc_title": f"مغامرة #{total_ep}",
        "planned_episodes": 3,
        "episode_title": f"الحلقة {total_ep}",
        "summary_update": "بداية مغامرة جديدة في سيرفر غامض.",
        "is_arc_ending": False,
        "characters": [
            {"name": "زيد", "role": "مستكشف", "skin_color": "#F3C69F", "hair_color": "#111827", "shirt_color": "#DC2626", "pants_color": "#1E293B", "accent_color": "#FACC15"},
            {"name": "ليان", "role": "مخططة", "skin_color": "#E6B89C", "hair_color": "#7C2D12", "shirt_color": "#0EA5E9", "pants_color": "#0F172A", "accent_color": "#38BDF8"},
        ],
        "scenes": [
            {"narration": "دخل اللاعبان عالماً جديداً في روبلوكس لا يشبه أي خريطة عرفاها من قبل.", "caption": "بوابة مجهولة", "setting": "night", "action": "walk", "focus_char": 0},
            {"narration": "كل خطوة كانت تغيّر القواعد، ومن ينجو يفتح المرحلة التالية.", "caption": "القواعد تتغير", "setting": "arena", "action": "shock", "focus_char": 1},
        ],
    }

# تحديث ذاكرة القصة الحالية وحفظ الشخصيات المولّدة
prev_ep_in_arc = 0 if start_new_arc else current_arc.get("episode_in_arc", 0)
new_ep_in_arc = prev_ep_in_arc + 1
planned = int(data.get("planned_episodes", 4) or 4)

chars = data.get("characters") or (current_arc.get("characters") if current_arc else [])
history = list(current_arc.get("history", [])) if (current_arc and not start_new_arc) else []
history.append(data.get("summary_update", ""))

updated_arc = {
    "arc_id": (total_ep if start_new_arc else current_arc.get("arc_id", total_ep)),
    "title": data.get("arc_title", f"قصة {total_ep}"),
    "planned_episodes": planned,
    "episode_in_arc": new_ep_in_arc,
    "characters": chars,
    "history": history[-6:],
}

completed = list(memory.get("completed_arcs", []))
if new_ep_in_arc >= planned or bool(data.get("is_arc_ending")):
    completed.append({"title": updated_arc["title"], "summary": " / ".join(history[-3:])})
    memory["current_arc"] = None
else:
    memory["current_arc"] = updated_arc

memory["completed_arcs"] = completed[-20:]

os.makedirs("state", exist_ok=True)
with open(memory_path, "w", encoding="utf-8") as f:
    json.dump(memory, f, ensure_ascii=False, indent=2)

os.makedirs("config", exist_ok=True)
with open("config/characters.json", "w", encoding="utf-8") as f:
    json.dump({"characters": chars}, f, ensure_ascii=False, indent=2)

os.makedirs("build", exist_ok=True)
with open("build/script.json", "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print(f"Saved story '{updated_arc['title']}' ep {new_ep_in_arc}/{planned} via {used_model}")
