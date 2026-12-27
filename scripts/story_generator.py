"""Generate or select unique Hindi AI stories for YouTube Shorts."""

from __future__ import annotations

import json
import os
import random
import re
from pathlib import Path
from typing import Any

import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
STORIES_PATH = ROOT_DIR / "data" / "stories.json"
HISTORY_PATH = ROOT_DIR / "data" / "history.json"

ALLOWED_MOODS = [
    "cyber_blue",
    "indigo_pulse",
    "crimson_alert",
    "violet_mystery",
    "amber_dawn",
    "emerald_hope",
]


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


def generate_story_with_gemini(past_titles: list[str]) -> dict[str, Any] | None:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None

    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    recent = "\n".join(f"- {t}" for t in past_titles[-20:]) or "(none)"

    prompt = f"""तुम एक वायरल हिंदी YouTube Shorts कहानी लेखक हो।
नीचे दिए गए फॉर्मेट में एक बिल्कुल नई, भावनात्मक या सस्पेंस भरी "AI की कहानी" (40-50 सेकंड बोलने लायक) लिखो।

नियम:
- पूरी कहानी सरल, बोलचाल की असरदार हिंदी (देवनागरी) में हो।
- कुल 6 छोटे सीन हों: (1) ज़बरदस्त हुक, (2) सेटअप, (3) रहस्य/चुनौती, (4) मोड़, (5) इमोशनल/शॉकिंग ट्विस्ट, (6) दिल छूने वाला समापन + हल्का CTA।
- हर सीन 12 से 24 शब्दों का हो ताकि YouTube Short तेज और रोचक रहे।
- हर सीन का `mood` इन विकल्पों में से एक हो: {", ".join(ALLOWED_MOODS)}.
- हाल ही की ये कहानियाँ दोबारा मत दोहराना:
{recent}

केवल यह शुद्ध JSON लौटाओ (कोई अतिरिक्त टेक्स्ट नहीं):
{{
  "title": "छोटा आकर्षक हिंदी टाइटल #AIकीकहानियां #Shorts",
  "hook": "पहले सीन की लाइन",
  "palette": "cyber_blue",
  "scenes": [
    {{"text": "सीन 1 का वाक्य", "mood": "cyber_blue", "badge": "2 शब्दों का टैग"}}
  ],
  "description": "YouTube Shorts के लिए 2 लाइन का हिंदी विवरण और हैशटैग्स",
  "tags": ["AI की कहानियां", "Hindi AI Story", "Shorts", "Sci-Fi Hindi"]
}}"""

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.95,
            "responseMimeType": "application/json",
        },
    }

    try:
        resp = requests.post(
            url,
            params={"key": api_key},
            json=payload,
            timeout=45,
        )
        resp.raise_for_status()
        data = resp.json()
        raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
        story = _extract_json_object(raw_text)

        scenes = story.get("scenes") or []
        if not story.get("title") or len(scenes) < 4:
            print("[story] Gemini response missing required fields, falling back to bank.")
            return None

        for i, sc in enumerate(scenes):
            if sc.get("mood") not in ALLOWED_MOODS:
                sc["mood"] = ALLOWED_MOODS[i % len(ALLOWED_MOODS)]
            sc["badge"] = str(sc.get("badge") or "AI कहानी").strip()[:24]
            sc["text"] = str(sc.get("text") or "").strip()

        story["scenes"] = [s for s in scenes if s["text"]]
        story["id"] = f"gem-{len(past_titles) + 1:04d}"
        if story.get("palette") not in ALLOWED_MOODS:
            story["palette"] = story["scenes"][0]["mood"]
        return story
    except Exception as exc:
        print(f"[story] Gemini generation failed ({exc}), falling back to curated bank.")
        return None


def get_next_story(story_id: str | None = None) -> tuple[dict[str, Any], int]:
    """Return (story_dict, episode_number)."""
    stories = load_json(STORIES_PATH, [])
    history = load_json(HISTORY_PATH, {"used_ids": [], "uploads": []})

    used_ids: list[str] = history.get("used_ids", [])
    past_titles = [u.get("title", "") for u in history.get("uploads", []) if u.get("title")]
    episode_num = len(used_ids) + 1

    if story_id:
        for st in stories:
            if st.get("id") == story_id:
                return st, episode_num
        raise ValueError(f"Story ID not found in {STORIES_PATH}: {story_id}")

    gemini_story = generate_story_with_gemini(past_titles)
    if gemini_story:
        return gemini_story, episode_num

    if not stories:
        raise RuntimeError(f"No stories available in {STORIES_PATH}")

    unused = [s for s in stories if s["id"] not in used_ids]
    if not unused:
        # Cycle cleanly after all curated stories have been published
        print("[story] All curated stories used once; starting next cycle.")
        unused = stories

    # Pick deterministically in order (or random if desired)
    chosen = unused[0] if os.getenv("STORY_ORDER", "sequential") == "sequential" else random.choice(unused)
    return chosen, episode_num


def record_story_history(
    story: dict[str, Any],
    upload_result: dict[str, Any],
    duration_sec: float,
    episode_num: int,
) -> None:
    history = load_json(HISTORY_PATH, {"used_ids": [], "uploads": []})
    used_ids = history.setdefault("used_ids", [])
    if story["id"] not in used_ids:
        used_ids.append(story["id"])

    history.setdefault("uploads", []).append(
        {
            "episode": episode_num,
            "id": story["id"],
            "title": story["title"],
            "duration_sec": round(duration_sec, 2),
            "upload": upload_result,
        }
    )
    save_json(HISTORY_PATH, history)
