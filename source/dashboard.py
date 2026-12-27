"""
Local Visual Dashboard for the Kindergarten Substitute Teacher Agent (Developer View).
Zero external dependencies (uses Python 3.8 standard library http.server)
and shares live state with the Coordinator App (source/app.py).
"""

import dataclasses
import html as _html
import inspect
import json
import os
import re
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Dict, List

from source.data_store import LiveDataStore, get_default_store, set_default_store
from source.dialogue_agent import DialogueAgent, generate_tool_aware_reply
from source.models import DialogueContext, ExtractedConstraints
from source.substitute_dialogue import (
    classify_substitute_reply,
    draft_shift_invitation,
    reply_to_substitute_question,
)
from source.tools import assign_substitute_to_shift, check_shift_eligibility

PROJECT_FILES_CATALOG: List[Dict[str, str]] = [
    {
        "path": "source/app.py",
        "title": "אפליקציית הרכזת (User App - שלב 2)",
        "layer": "ממשק משתמש",
        "desc": "אפליקציה נקייה לרכזת השיבוץ עם כפתור דיווח היעדרות, מעקב קריאות והתראות סגירה.",
    },
    {
        "path": "source/models.py",
        "title": "מודל הנתונים (Data Models)",
        "layer": "ליבת המערכת",
        "desc": "מגדיר את קריאת ההיעדרות (AbsenceRequest), פרטי המשמרת (DialogueContext) והפלט המובנה.",
    },
    {
        "path": "source/data_store.py",
        "title": "מאגר הנתונים החי (Live Data Store)",
        "layer": "נתונים ושמירה",
        "desc": "מנהל גנים, סייעות, קריאות היעדרות, משמרות והתראות סגירה לרכזת עם שמירה לקובץ.",
    },
    {
        "path": "source/tools.py",
        "title": "כלים דטרמיניסטיים (Tools & Policies)",
        "layer": "ליבת המערכת",
        "desc": "פתיחת קריאות היעדרות, בדיקת זכאות שיבוץ, מניעת כפל שיבוץ והסלמה לרכזת.",
    },
    {
        "path": "source/dialogue_agent.py",
        "title": "מנוע השיחה וה-LLM (שלב 4)",
        "layer": "בינה מלאכותית",
        "desc": "מנסח הודעות וואטסאפ, שומר היסטוריה מוגבלת, מחשב עלויות ורמת ביטחון ומונע הזיות.",
    },
    {
        "path": "source/substitute_dialogue.py",
        "title": "ממשק קופסה שחורה (Facade)",
        "layer": "ארכיטקטורה",
        "desc": "חושף לשאר האפליקציה 3 פונקציות פשוטות בשפת עולם הגנים.",
    },
    {
        "path": "evals/eval_dataset.json",
        "title": "סט הערכה בעברית (15 מקרים)",
        "layer": "איכות ובדיקות",
        "desc": "אוסף תגובות וואטסאפ אמיתיות, קשות ומטעות לבדיקת דיוק הסוכן.",
    },
    {
        "path": "source/evaluate_agent.py",
        "title": "מנוע הרצת הערכות",
        "layer": "איכות ובדיקות",
        "desc": "מריץ את הסוכן על סט ההערכה, מודד אחוזי הצלחה ומזהה רגרסיות.",
    },
]

MISSING_ROADMAP: List[Dict[str, str]] = [
    {
        "title": "שלב 1 ב-MVP: טופס רישום סייעות למאגר",
        "desc": "טופס קליטה לסייעות חדשות (פרטים, ניסיון, הכשרות וימי זמינות קבועים).",
    },
    {
        "title": "שלב 3 ב-MVP: סינון זמינות ודירוג יוריסטי אוטומטי",
        "desc": "חישוב ציון התאמה לכל סייעת פנויה לפי מרחק, ניסיון והכשרות לפני שליחת וואטסאפ.",
    },
    {
        "title": "שלב 5 ב-MVP: מיון יוריסטי מחדש וסגירה אוטומטית",
        "desc": "שקלול מחדש של הסייעות שאישרו הגעה (כולל קנס איחור) ובחירת המדורגת ראשונה.",
    },
]

ACTIVE_SESSION: Dict[str, Any] = {
    "context": None,
    "messages": [],
}


def _get_substitutes_list() -> List[Dict[str, Any]]:
    store = get_default_store()
    if hasattr(store, "list_substitutes"):
        return store.list_substitutes()
    return [
        {"full_name": "חן כהן", "experience_years": 5},
        {"full_name": "מיכל לוי", "experience_years": 4},
        {"full_name": "שרה לוי", "experience_years": 3},
        {"full_name": "רחל כהן", "experience_years": 6},
        {"full_name": "נועה ישראלי", "experience_years": 2},
    ]


def _render_substitute_options_html() -> str:
    options: List[str] = []
    for idx, sub in enumerate(_get_substitutes_list()):
        full_name = (
            sub.get("full_name")
            or f"{sub.get('first_name', '')} {sub.get('last_name', '')}".strip()
        )
        if not full_name:
            continue
        exp = sub.get("experience_years")
        label = f"{full_name} ({exp} שנות ניסיון)" if exp is not None else full_name
        selected = " selected" if idx == 0 else ""
        escaped_val = _html.escape(full_name, quote=True)
        escaped_lbl = _html.escape(label)
        options.append(f'<option value="{escaped_val}"{selected}>{escaped_lbl}</option>')
    return "\n                        ".join(options)


def _build_context(
    candidate_name: str,
    garden_name: str,
    shift_date: str,
    shift_hours: str,
) -> DialogueContext:
    store = get_default_store()
    sub_record = store.get_substitute(candidate_name) if hasattr(store, "get_substitute") else None
    phone = sub_record.get("phone_number", "") if sub_record else ""

    defaults = {
        "candidate_id": "ui_cand_01",
        "candidate_name": candidate_name,
        "garden_name": garden_name,
        "shift_date": shift_date,
        "shift_hours": shift_hours,
        "candidate_phone": phone,
    }
    if dataclasses.is_dataclass(DialogueContext):
        valid_fields = {f.name for f in dataclasses.fields(DialogueContext)}
    elif hasattr(DialogueContext, "model_fields"):
        valid_fields = set(DialogueContext.model_fields.keys())
    elif hasattr(DialogueContext, "__fields__"):
        valid_fields = set(DialogueContext.__fields__.keys())
    else:
        valid_fields = {"candidate_name", "garden_name", "shift_date", "shift_hours"}

    filtered = {k: v for k, v in defaults.items() if k in valid_fields}
    return DialogueContext(**filtered)


def _is_question_message(text: str) -> bool:
    question_markers = (
        "?",
        "חניה",
        "איפה",
        "כתובת",
        "תעריף",
        "שכר",
        "קוד",
        "כמה",
        "מיקום",
        "צוות",
        "גננת",
        "אלרגיה",
        "בוטנים",
        "הערות",
        "משמרת",
        "פנויה",
        "שעות",
        "פרטים",
        "האם",
    )
    return any(marker in text for marker in question_markers)


def _simulate_stub_classification(reply_text: str):
    """Deterministic stub classifier supporting short refusals ('לא') and Hebrew time phrases."""
    from source.special_classifier import is_unambiguous_confirmation

    clean = (reply_text or "").strip()
    norm = re.sub(r"[\.!,\?\s]+$", "", clean)

    exact_declines = {
        "לא",
        "ממש לא",
        "לא תודה",
        "לא, תודה",
        "שלילי",
        "אוותר",
        "מוותרת",
    }
    decline_markers = (
        "לא אוכל",
        "לא יכולה",
        "לא יכול",
        "לא מגיעה",
        "לא מגיע",
        "לא אגיע",
        "לא פנויה",
        "לא פנוי",
        "מסרבת",
        "מסרב",
        "לצערי לא",
        "אי אפשר",
        "לא מסתדר",
        "לא מתאים",
        "לא רלוונטי",
        "אוותר",
        "מוותרת",
    )
    if norm in exact_declines or any(m in clean for m in decline_markers):
        return ExtractedConstraints(
            willingness="DECLINED",
            arrival_time=None,
            notes="סירוב מפורש (סימולציה)",
            confidence=0.97,
        )

    hesitation_markers = ("?", "לא יודע", "לא בטוח", "אולי", "אבדוק")
    if not any(h in clean for h in hesitation_markers):
        m_time = re.search(r"(?:^|[^\d:])([01]?\d|2[0-3]):([0-5]\d)(?!\d)", clean)
        if m_time:
            hh = int(m_time.group(1))
            mm = m_time.group(2)
            arr_str = f"{hh:02d}:{mm}"
            return ExtractedConstraints(
                willingness="CONDITIONAL",
                arrival_time=arr_str,
                notes=f"התניית הגעה בשעה {arr_str} (סימולציה)",
                confidence=0.95,
            )

        spoken_times = [
            ("בשמונה וחצי", "08:30"),
            ("ברבע לתשע", "08:45"),
            ("בתשע וחצי", "09:30"),
            ("בשמונה", "08:00"),
            ("בתשע", "09:00"),
            ("בעשר", "10:00"),
            ("באחת עשרה", "11:00"),
            ("בשתיים עשרה", "12:00"),
            ("באחת", "13:00"),
            ("בשתיים", "14:00"),
            ("בשלוש", "15:00"),
            ("בארבע", "16:00"),
        ]
        for phrase, mapped_hhmm in spoken_times:
            if phrase in clean:
                return ExtractedConstraints(
                    willingness="CONDITIONAL",
                    arrival_time=mapped_hhmm,
                    notes=f"התניית הגעה בשעה {mapped_hhmm} (סימולציה)",
                    confidence=0.92,
                )

    if is_unambiguous_confirmation(clean):
        return ExtractedConstraints(
            willingness="CONFIRMED",
            arrival_time=None,
            notes="אישור הגעה חד-משמעי בזמן (סימולציה)",
            confidence=0.98,
        )

    return ExtractedConstraints(
        willingness="PENDING",
        arrival_time=None,
        notes="לא בטוחה / ממתין לאישור סופי (סימולציה)",
        confidence=0.92,
    )


def _ensure_dashboard_shift_open(garden_name: str, shift_date: str, shift_hours: str) -> None:
    """Ensure the shift configured in the dashboard exists as OPEN in data_store."""
    store = get_default_store()
    existing = store.get_shift(garden_name, shift_date)
    if existing is None:
        store.add_shift(
            garden_name=garden_name,
            shift_date=shift_date,
            shift_hours=shift_hours,
            status="OPEN",
        )


def _compose_bot_reply(ctx, user_text, extracted, stub_mode: bool = False) -> str:
    """Build context- and tool-aware Hebrew reply using Module 4 tools and business policies."""
    if hasattr(user_text, "willingness") and isinstance(extracted, str):
        user_text, extracted = extracted, user_text
    clean_r = (user_text if isinstance(user_text, str) else "").strip()
    is_stub = bool(stub_mode)
    from source.tools import (
        escalate_question_to_coordinator,
        get_garden_info,
    )

    if not is_stub and extracted.willingness == "PENDING":
        polite_only = ("תודה", "סבבה", "אוקיי", "בסדר", "מעולה", "אחלה")
        if any(p in clean_r for p in polite_only) and len(clean_r) <= 25:
            return "בשמחה! אין בעיה, יום טוב 😊"
        try:
            return generate_tool_aware_reply(ctx, clean_r, stub_mode=False)
        except Exception:
            pass

    if extracted.willingness == "CONFIRMED":
        elig = check_shift_eligibility(ctx.candidate_name, ctx.garden_name, ctx.shift_date, None)
        if not elig.get("eligible", False):
            return f"תודה {ctx.candidate_name}! {elig['reason']}."
        assign_substitute_to_shift(ctx.candidate_name, ctx.garden_name, ctx.shift_date, None)
        return (
            f"מעולה {ctx.candidate_name}, תודה רבה! שיבצתי אותך למשמרת ב{ctx.garden_name} "
            f"בתאריך {ctx.shift_date} ({ctx.shift_hours}). נתראה!"
        )

    if extracted.willingness == "CONDITIONAL":
        raw_arr = extracted.arrival_time
        arr = str(raw_arr).strip() if raw_arr not in (None, "", "None", "null") else None
        if not arr or not re.match(r"^\d{1,2}:\d{2}$", arr):
            extracted.willingness = "PENDING"
            extracted.arrival_time = None
        else:
            elig = check_shift_eligibility(ctx.candidate_name, ctx.garden_name, ctx.shift_date, arr)
            if elig.get("eligible", False):
                assign_substitute_to_shift(ctx.candidate_name, ctx.garden_name, ctx.shift_date, arr)
                return (
                    f"מעולה {ctx.candidate_name}, שיבצתי אותך ל{ctx.garden_name} "
                    f"בתאריך {ctx.shift_date} עם הגעה בשעה {arr}. תודה רבה!"
                )
            reason_txt = elig.get("reason", "האיחור מחייב אישור רכזת")
            if "חורגת" in reason_txt or "שעות המשמרת" in reason_txt:
                return f"תודה {ctx.candidate_name}! {reason_txt}. האם תוכלי להגיע מוקדם יותר?"
            return (
                f"תודה {ctx.candidate_name}! {reason_txt}. "
                f"אעביר לאישור הרכזת ואעדכן אותך בהקדם."
            )

    if extracted.willingness == "DECLINED":
        return (
            f"תודה רבה שעדכנת {ctx.candidate_name}! "
            f"שיהיה המשך יום נפלא, נדבר בפעם הבאה."
        )

    polite_only = ("תודה", "סבבה", "אוקיי", "בסדר", "מעולה", "אחלה")
    if any(p in clean_r for p in polite_only) and len(clean_r) <= 25:
        return "בשמחה! אין בעיה, יום טוב 😊"

    if "?" in clean_r or _is_question_message(clean_r):
        garden_info = get_garden_info(ctx.garden_name)
        info_lines = [
            ln.lstrip("- ").strip()
            for ln in (garden_info or "").splitlines()
            if ln.strip().startswith("-")
        ]

        topic_map = [
            (("איפה", "כתובת", "רחוב", "מיקום", "אזור", "שכונה"), "כתובת:"),
            (("חניה", "לחנות", "רכב", "אוטו", "חניון"), "חניה:"),
            (("הצוות", "צוות קבוע", "צוות הגן", "גננת", "סייעת", "מי עובד", "איתי"), "צוות קבוע:"),
            (("שכר", "תעריף", "משלמים", "לשעה", "כסף", "תשלום"), "תעריף שעתי:"),
            (("ילדים", "גיל", "אלרגי", "בוטנים", "הערות", "שילוב"), "הערות מיוחדות:"),
        ]

        matched_facts = []
        for keywords, prefix in topic_map:
            if any(kw in clean_r for kw in keywords):
                for ln in info_lines:
                    if ln.startswith(prefix) and ln not in matched_facts:
                        matched_facts.append(ln)

        if any(kw in clean_r for kw in ("שעות", "מתי", "מתחיל", "נגמר")):
            matched_facts.append(f"שעות המשמרת: {ctx.shift_hours}")

        if matched_facts:
            details_str = " | ".join(matched_facts)
            return f"הנה הפרטים לגבי {ctx.garden_name}: {details_str}. אשמח לדעת אם תוכלי לאשר הגעה!"

        raw_ticket = escalate_question_to_coordinator(
            ctx.candidate_name, ctx.garden_name, ctx.shift_date, clean_r
        )
        m_tid = re.search(r"ESC-\d+", str(raw_ticket))
        ticket_id = m_tid.group(0) if m_tid else "ESC"
        return (
            f"שאלה מצוינת {ctx.candidate_name}! הפרט הזה לא מופיע אצלי כרגע בנתוני {ctx.garden_name}, "
            f"העברתי לבדיקה מול הרכזת (פנייה {ticket_id}) ואחזור אלייך בהקדם."
        )

    return (
        "מובן לגמרי! קחי את הזמן לבדוק — כרגע המשמרת עדיין פתוחה, "
        "וברגע שתוכלי לאשר הגעה סופית פשוט כתבי לי כאן 😊"
    )


def get_project_overview() -> Dict[str, Any]:
    files_status = []
    present_count = 0
    for item in PROJECT_FILES_CATALOG:
        exists = os.path.exists(item["path"])
        line_count = 0
        if exists:
            present_count += 1
            try:
                with open(item["path"], "r", encoding="utf-8-sig") as f:
                    line_count = sum(1 for _ in f)
            except Exception:
                line_count = 0
        files_status.append(
            {
                "path": item["path"],
                "title": item["title"],
                "layer": item["layer"],
                "desc": item["desc"],
                "exists": exists,
                "lines": line_count,
            }
        )

    return {
        "present_count": present_count,
        "total_planned_core": len(PROJECT_FILES_CATALOG),
        "files": files_status,
        "missing_roadmap": MISSING_ROADMAP,
    }


def run_eval_lab(stub_mode: bool) -> Dict[str, Any]:
    from source.evaluate_agent import evaluate_classification, load_eval_dataset

    dataset = load_eval_dataset("evals/eval_dataset.json")
    cases = dataset.get("classification_cases", [])

    agent = DialogueAgent(stub_mode=stub_mode)
    report = evaluate_classification(agent, cases)
    failed_ids = {f["id"] for f in report.get("failures", [])}

    rows = []
    for c in cases:
        cid = c.get("id", "")
        rows.append(
            {
                "id": cid,
                "category": c.get("category", ""),
                "reply": c.get("candidate_reply", ""),
                "expected_status": c.get("expected_status", ""),
                "expected_arrival": c.get("expected_arrival_time"),
                "passed": cid not in failed_ids,
            }
        )

    return {
        "total_cases": report["total_cases"],
        "status_accuracy": round(report["status_accuracy"] * 100, 1),
        "exact_match_accuracy": round(report["exact_match_accuracy"] * 100, 1),
        "low_confidence_count": report["low_confidence_count"],
        "failures": report["failures"],
        "rows": rows,
    }


def _build_html_page() -> str:
    substitute_options = _render_substitute_options_html()
    return f"""<!DOCTYPE html>
<html lang="he" dir="rtl">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>לוח בקרה למפתחות - סוכן שיבוץ סייעות</title>
<style>
  :root {{
    --bg: #f4f6f9;
    --card: #ffffff;
    --primary: #0f766e;
    --primary-dark: #115e59;
    --wa-bg: #efeae2;
    --wa-out: #d9fdd3;
    --wa-in: #ffffff;
    --text: #1e293b;
    --muted: #64748b;
    --border: #e2e8f0;
    --ok: #15803d;
    --warn: #b45309;
    --bad: #b91c1c;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
    background: var(--bg);
    color: var(--text);
  }}
  header {{
    background: linear-gradient(135deg, #0f766e, #134e4a);
    color: white;
    padding: 18px 28px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 12px;
  }}
  header h1 {{ margin: 0; font-size: 21px; }}
  header p {{ margin: 4px 0 0; font-size: 13px; opacity: 0.9; }}
  .mode-box {{
    background: rgba(255,255,255,0.14);
    padding: 8px 14px;
    border-radius: 10px;
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 13px;
  }}
  .tabs {{
    display: flex;
    gap: 8px;
    padding: 14px 28px 0;
    background: #fff;
    border-bottom: 1px solid var(--border);
  }}
  .tab-btn {{
    padding: 10px 18px;
    border: none;
    background: transparent;
    cursor: pointer;
    font-size: 15px;
    font-weight: 600;
    color: var(--muted);
    border-bottom: 3px solid transparent;
  }}
  .tab-btn.active {{
    color: var(--primary);
    border-bottom-color: var(--primary);
  }}
  .container {{
    max-width: 1180px;
    margin: 22px auto;
    padding: 0 20px;
  }}
  .panel {{ display: none; }}
  .panel.active {{ display: block; }}
  .grid-2 {{
    display: grid;
    grid-template-columns: 1.15fr 0.85fr;
    gap: 20px;
  }}
  @media (max-width: 900px) {{ .grid-2 {{ grid-template-columns: 1fr; }} }}
  .card {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 18px;
    box-shadow: 0 1px 3px rgba(0,0,0,0.04);
    margin-bottom: 18px;
  }}
  .card h2 {{ margin: 0 0 12px; font-size: 17px; color: #0f172a; }}
  .form-row {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 10px;
    margin-bottom: 12px;
  }}
  @media (max-width: 750px) {{ .form-row {{ grid-template-columns: 1fr 1fr; }} }}
  label {{ display: block; font-size: 12px; color: var(--muted); margin-bottom: 4px; }}
  input, select {{
    width: 100%;
    padding: 8px 10px;
    border: 1px solid var(--border);
    border-radius: 8px;
    font-size: 14px;
    background: #fff;
  }}
  button.btn {{
    background: var(--primary);
    color: white;
    border: none;
    padding: 9px 16px;
    border-radius: 8px;
    font-size: 14px;
    font-weight: 600;
    cursor: pointer;
  }}
  button.btn:hover {{ background: var(--primary-dark); }}
  button.btn:disabled {{ opacity: 0.6; cursor: wait; }}
  .wa-window {{
    background: var(--wa-bg);
    border-radius: 12px;
    padding: 16px;
    min-height: 290px;
    max-height: 390px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 10px;
    border: 1px solid #d6d3cd;
  }}
  .bubble {{
    max-width: 80%;
    padding: 10px 14px;
    border-radius: 12px;
    font-size: 14px;
    line-height: 1.45;
    box-shadow: 0 1px 1px rgba(0,0,0,0.08);
  }}
  .bubble.agent {{
    background: var(--wa-out);
    align-self: flex-start;
    border-top-right-radius: 2px;
  }}
  .bubble.user {{
    background: var(--wa-in);
    align-self: flex-end;
    border-top-left-radius: 2px;
  }}
  .bubble .sender {{
    font-size: 11px;
    font-weight: 700;
    color: var(--primary-dark);
    margin-bottom: 3px;
  }}
  .reply-bar {{
    display: flex;
    gap: 8px;
    margin-top: 12px;
  }}
  .chips {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-top: 10px;
  }}
  .chip {{
    background: #f1f5f9;
    border: 1px solid #cbd5e1;
    border-radius: 20px;
    padding: 5px 11px;
    font-size: 12px;
    cursor: pointer;
  }}
  .chip:hover {{ background: #e2e8f0; }}
  .badge {{
    display: inline-block;
    padding: 4px 10px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 700;
  }}
  .badge.CONFIRMED, .badge.ok {{ background: #dcfce7; color: var(--ok); }}
  .badge.CONDITIONAL, .badge.warn {{ background: #fef3c7; color: var(--warn); }}
  .badge.DECLINED, .badge.bad {{ background: #fee2e2; color: var(--bad); }}
  .kv-table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
  .kv-table td, .kv-table th {{
    padding: 9px 10px;
    border-bottom: 1px solid var(--border);
    text-align: right;
  }}
  .kv-table th {{ background: #f8fafc; color: var(--muted); font-size: 12px; }}
  .stat-row {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 12px;
    margin-bottom: 16px;
  }}
  .stat-box {{
    background: #f8fafc;
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 12px;
    text-align: center;
  }}
  .stat-box .num {{ font-size: 22px; font-weight: 800; color: var(--primary); }}
  .stat-box .lbl {{ font-size: 12px; color: var(--muted); margin-top: 2px; }}
</style>
</head>
<body>

<header>
  <div>
    <h1>לוח בקרה לפיתוח — סוכן שיבוץ סייעות (שלב 4)</h1>
    <p>כלי פיתוח ובקרה לצוות: סימולציית שיחות וואטסאפ, צפייה בפענוח ה-AI ומעבדת Eval</p>
  </div>
  <div class="mode-box">
    <label for="modeSelect" style="color:white; margin:0;">מצב הפעלה:</label>
    <select id="modeSelect" style="width:auto; padding:5px 8px;">
      <option value="stub" selected>מצב הדמיה חכם (ללא LLM)</option>
      <option value="live">מודל אמיתי (Gemini / Ollama)</option>
    </select>
  </div>
</header>

<div class="tabs">
  <button class="tab-btn active" onclick="switchTab('chat', this)">1. סימולטור שיחת וואטסאפ</button>
  <button class="tab-btn" onclick="switchTab('map', this)">2. ארכיטקטורת הפרויקט ומפת MVP</button>
  <button class="tab-btn" onclick="switchTab('eval', this)">3. מעבדת איכות והערכה (Eval)</button>
</div>

<div class="container">

  <div id="panel-chat" class="panel active">
    <div class="card">
      <h2>הגדרת משמרת חדשה לפנייה לסייעת</h2>
      <div class="form-row">
        <div>
          <label>שם הסייעת</label>
          <select id="candName">
                        {substitute_options}
                    </select>
        </div>
        <div>
          <label>שם הגן</label>
          <select id="gardenName">
                        <option value="gan shaked">gan shaked</option>
                        <option value="גן שקד" selected>גן שקד</option>
                        <option value="gan rimon">gan rimon</option>
                        <option value="גן רימון">גן רימון</option>
                        <option value="gan alon">gan alon</option>
                        <option value="גן אלון">גן אלון</option>
                    </select>
        </div>
        <div>
          <label>תאריך המשמרת</label>
          <input id="shiftDate" value="2026-12-01" />
        </div>
        <div>
          <label>שעות המשמרת</label>
          <input id="shiftHours" value="08:00-14:00" />
        </div>
      </div>
      <button class="btn" id="startBtn" onclick="startConversation()">התחל שיחה ושלח הזמנה בוואטסאפ</button>
    </div>

    <div class="grid-2">
      <div class="card">
        <h2>חלון שיחת וואטסאפ</h2>
        <div id="waWindow" class="wa-window">
          <div style="text-align:center; color:#64748b; margin-top:90px;">
            לחצי על <b>"התחל שיחה ושלח הזמנה בוואטסאפ"</b> כדי לראות את הבוט בפעולה
          </div>
        </div>
        <div class="reply-bar">
          <input id="replyInput" placeholder="כתבי כאן תשובה כאילו את הסייעת..." onkeydown="if(event.key==='Enter') sendReply()" />
          <button class="btn" id="sendBtn" onclick="sendReply()">שלח תשובה</button>
        </div>
        <div class="chips">
          <span style="font-size:12px; color:#64748b; align-self:center;">דוגמאות מהירות:</span>
          <button class="chip" onclick="quickReply('היי, כן בוודאי! אגיע מחר בזמן')">אישור מלא</button>
          <button class="chip" onclick="quickReply('איזה כיף! רק שמה את הילד בגן ב-08:30 ומגיעה מיד')">איחור קל (08:30)</button>
          <button class="chip" onclick="quickReply('לצערי אני תפוסה מחר בגן אחר')">סירוב</button>
          <button class="chip" onclick="quickReply('יש חניה ליד הגן?')">שאלה מהמאגר</button>
        </div>
      </div>

      <div class="card">
        <h2>מאחורי הקלעים: מה הסוכן הבין?</h2>
        <p style="font-size:13px; color:#64748b; margin-top:0;">
          כאן רואים את הפלט המובנה (Pydantic) שהקוד מחזיר למערכת השיבוצים:
        </p>
        <table class="kv-table">
          <tr><td><b>סטטוס זמינות</b></td><td id="brainStatus">—</td></tr>
          <tr><td><b>שעת הגעה שחולצה</b></td><td id="brainTime">—</td></tr>
          <tr><td><b>רמת ביטחון המודל</b></td><td id="brainConf">—</td></tr>
          <tr><td><b>החלטת המערכת</b></td><td id="brainAction">—</td></tr>
          <tr><td><b>הערות מסוכמות</b></td><td id="brainNotes">—</td></tr>
        </table>
      </div>
    </div>
  </div>

  <div id="panel-map" class="panel">
    <div class="card">
      <h2>קבצים ומודולים שכבר נמצאים אצלך בתיקייה</h2>
      <p id="mapSummary" style="font-size:14px; color:#475569;">טוען נתונים מהתיקייה...</p>
      <table class="kv-table" id="filesTable">
        <thead>
          <tr>
            <th>סטטוס</th>
            <th>קובץ</th>
            <th>תפקיד במערכת</th>
            <th>הסבר פשוט</th>
          </tr>
        </thead>
        <tbody></tbody>
      </table>
    </div>

    <div class="card">
      <h2>השלבים הבאים ב-MVP</h2>
      <table class="kv-table" id="roadmapTable">
        <thead>
          <tr>
            <th>רכיב</th>
            <th>תפקיד במערכת</th>
          </tr>
        </thead>
        <tbody></tbody>
      </table>
    </div>
  </div>

  <div id="panel-eval" class="panel">
    <div class="card">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
        <div>
          <h2 style="margin:0;">מעבדת הערכה אוטומטית (15 תרחישים בעברית)</h2>
          <p style="margin:4px 0 0; font-size:13px; color:#64748b;">בודקת איך הסוכן מתמודד עם סלנג, איחורים מוסתרים וסירובים</p>
        </div>
        <button class="btn" id="evalBtn" onclick="runEval()">הרץ בדיקת איכות עכשיו</button>
      </div>
      <div class="stat-row" style="margin-top:16px;">
        <div class="stat-box"><div class="num" id="evalTotal">—</div><div class="lbl">סה"כ מקרי בדיקה</div></div>
        <div class="stat-box"><div class="num" id="evalStatusAcc">—</div><div class="lbl">דיוק זיהוי סטטוס</div></div>
        <div class="stat-box"><div class="num" id="evalExactAcc">—</div><div class="lbl">דיוק מלא (כולל שעה)</div></div>
      </div>
      <table class="kv-table" id="evalTable">
        <thead>
          <tr>
            <th>מזהה</th>
            <th>קטגוריה</th>
            <th>תגובת הסייעת</th>
            <th>מצופה</th>
            <th>תוצאה</th>
          </tr>
        </thead>
        <tbody></tbody>
      </table>
    </div>
  </div>

</div>

<script>
function switchTab(name, btn) {{
  document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  document.getElementById('panel-' + name).classList.add('active');
  btn.classList.add('active');
  if (name === 'map') loadProjectMap();
}}

function isStubMode() {{
  return document.getElementById('modeSelect').value === 'stub';
}}

function escapeHtml(value) {{
  return String(value == null ? '' : value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}}

function renderMessages(msgs) {{
  const win = document.getElementById('waWindow');
  win.innerHTML = '';
  msgs.forEach(m => {{
    const div = document.createElement('div');
    div.className = 'bubble ' + (m.role === 'agent' ? 'agent' : 'user');
    div.innerHTML = '<div class="sender">' + (m.role === 'agent' ? '🤖 עוזר שיבוץ (הבוט)' : '👩 הסייעת') + '</div>' + escapeHtml(m.text);
    win.appendChild(div);
  }});
  win.scrollTop = win.scrollHeight;
}}

async function startConversation() {{
  const btn = document.getElementById('startBtn');
  btn.disabled = true;
  try {{
    const res = await fetch('/api/invite', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{
        candidate_name: document.getElementById('candName').value,
        garden_name: document.getElementById('gardenName').value,
        shift_date: document.getElementById('shiftDate').value,
        shift_hours: document.getElementById('shiftHours').value,
        stub_mode: isStubMode()
      }})
    }});
    const data = await res.json();
    if (data.error) {{ alert(data.error); return; }}
    renderMessages(data.messages);
    document.getElementById('brainStatus').innerHTML = 'ממתין לתשובת הסייעת';
    document.getElementById('brainTime').textContent = '—';
    document.getElementById('brainConf').textContent = '—';
    document.getElementById('brainAction').textContent = 'נשלחה הודעת הזמנה';
    document.getElementById('brainNotes').textContent = '—';
  }} finally {{
    btn.disabled = false;
  }}
}}

function quickReply(text) {{
  document.getElementById('replyInput').value = text;
  sendReply();
}}

async function sendReply() {{
  const input = document.getElementById('replyInput');
  const text = input.value.trim();
  if (!text) return;
  input.value = '';
  const btn = document.getElementById('sendBtn');
  btn.disabled = true;
  try {{
    const res = await fetch('/api/reply', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{ text: text, stub_mode: isStubMode() }})
    }});
    const data = await res.json();
    if (data.error) {{ alert(data.error); return; }}
    renderMessages(data.messages);

    const statusMap = {{
      'PENDING': '<span class="badge CONDITIONAL">PENDING — לא בטוחה / ממתין לאישור סופי</span>',
      'CONFIRMED': '<span class="badge CONFIRMED">CONFIRMED — מאשרת הגעה</span>',
      'CONDITIONAL': '<span class="badge CONDITIONAL">CONDITIONAL — מותנה / איחור</span>',
      'DECLINED': '<span class="badge DECLINED">DECLINED — מסרבת</span>'
    }};
    document.getElementById('brainStatus').innerHTML = statusMap[data.willingness] || escapeHtml(data.willingness);
    document.getElementById('brainTime').textContent = data.arrival_time || 'ללא שינוי (בזמן)';
    const confPct = data.confidence != null ? Math.round(data.confidence * 100) + '%' : 'לא זמין';
    document.getElementById('brainConf').textContent = confPct;

    if (data.confidence != null && data.confidence < 0.85) {{
      document.getElementById('brainAction').innerHTML = '<span class="badge bad">⚠️ ביטחון נמוך — להעביר לרכזת אנושית</span>';
    }} else if (data.willingness === 'PENDING') {{
      document.getElementById('brainAction').innerHTML = '<span class="badge CONDITIONAL">⏳ להמתין להמשך שיחה / אישור הגעה</span>';
    }} else if (data.willingness === 'CONFIRMED') {{
      document.getElementById('brainAction').innerHTML = '<span class="badge ok">✅ לשבץ אוטומטית בגן</span>';
    }} else if (data.willingness === 'CONDITIONAL') {{
      document.getElementById('brainAction').innerHTML = '<span class="badge warn">🕒 לעדכן שעת הגעה חריגה לרכזת</span>';
    }} else {{
      document.getElementById('brainAction').innerHTML = '➡️ לעבור לסייעת הבאה ברשימה';
    }}
    document.getElementById('brainNotes').textContent = data.notes || '—';
  }} finally {{
    btn.disabled = false;
  }}
}}

async function loadProjectMap() {{
  const res = await fetch('/api/project-status');
  const data = await res.json();
  document.getElementById('mapSummary').innerHTML =
    'קיימים כרגע בתיקייה <b>' + escapeHtml(data.present_count) + ' מתוך ' + escapeHtml(data.total_planned_core) + '</b> רכיבי הליבה.';

  const tbody = document.querySelector('#filesTable tbody');
  tbody.innerHTML = '';
  data.files.forEach(f => {{
    const tr = document.createElement('tr');
    const badge = f.exists
      ? '<span class="badge ok">קיים (' + escapeHtml(f.lines) + ' שורות)</span>'
      : '<span class="badge warn">טרם נוצר</span>';
    tr.innerHTML = '<td>' + badge + '</td><td><code>' + escapeHtml(f.path) + '</code></td><td><b>' + escapeHtml(f.title) + '</b></td><td>' + escapeHtml(f.desc) + '</td>';
    tbody.appendChild(tr);
  }});

  const rbody = document.querySelector('#roadmapTable tbody');
  rbody.innerHTML = '';
  data.missing_roadmap.forEach(r => {{
    const tr = document.createElement('tr');
    tr.innerHTML = '<td><b>' + escapeHtml(r.title) + '</b></td><td>' + escapeHtml(r.desc) + '</td>';
    rbody.appendChild(tr);
  }});
}}

async function runEval() {{
  const btn = document.getElementById('evalBtn');
  btn.disabled = true;
  try {{
    const res = await fetch('/api/eval', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{ stub_mode: isStubMode() }})
    }});
    const data = await res.json();
    document.getElementById('evalTotal').textContent = data.total_cases;
    document.getElementById('evalStatusAcc').textContent = data.status_accuracy + '%';
    document.getElementById('evalExactAcc').textContent = data.exact_match_accuracy + '%';

    const tbody = document.querySelector('#evalTable tbody');
    tbody.innerHTML = '';
    data.rows.forEach(r => {{
      const tr = document.createElement('tr');
      const exp = r.expected_status + (r.expected_arrival ? ' (' + r.expected_arrival + ')' : '');
      const resBadge = r.passed ? '<span class="badge ok">עבר</span>' : '<span class="badge bad">נכשל</span>';
      tr.innerHTML = '<td>' + escapeHtml(r.id) + '</td><td>' + escapeHtml(r.category) + '</td><td>' + escapeHtml(r.reply) + '</td><td>' + escapeHtml(exp) + '</td><td>' + resBadge + '</td>';
      tbody.appendChild(tr);
    }});
  }} finally {{
    btn.disabled = false;
  }}
}}

loadProjectMap();
</script>
</body>
</html>
"""


class DashboardHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, payload: Dict[str, Any], status: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", 0))
        if length == 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw)

    def do_GET(self) -> None:
        if self.path == "/" or self.path.startswith("/index"):
            raw = _build_html_page().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        elif self.path == "/api/project-status":
            self._send_json(get_project_overview())
        elif self.path == "/api/substitutes":
            self._send_json({"substitutes": _get_substitutes_list()})
        else:
            self._send_json({"error": "Not found"}, status=404)

    def do_POST(self) -> None:
        try:
            body = self._read_json()
            stub_mode = bool(body.get("stub_mode", True))

            if self.path == "/api/invite":
                ctx = _build_context(
                    candidate_name=body.get("candidate_name", "חן כהן"),
                    garden_name=body.get("garden_name", "גן שקד"),
                    shift_date=body.get("shift_date", "2026-12-01"),
                    shift_hours=body.get("shift_hours", "08:00-14:00"),
                )
                _ensure_dashboard_shift_open(ctx.garden_name, ctx.shift_date, ctx.shift_hours)
                store = get_default_store()
                if hasattr(store, "update_absence_status"):
                    store.update_absence_status(
                        garden_name=ctx.garden_name,
                        shift_date=ctx.shift_date,
                        status="IN_PROGRESS",
                    )

                if stub_mode:
                    invite_text = (
                        f"היי {ctx.candidate_name}! נשמח לעזרתך ב{ctx.garden_name} "
                        f"בתאריך {ctx.shift_date} בשעות {ctx.shift_hours}. תוכלי להגיע?"
                    )
                else:
                    invite_text = draft_shift_invitation(ctx, stub_mode=False)

                ACTIVE_SESSION["context"] = ctx
                ACTIVE_SESSION["messages"] = [{"role": "agent", "text": invite_text}]
                ctx.chat_history = [{"role": "assistant", "content": invite_text}]
                self._send_json({"messages": ACTIVE_SESSION["messages"]})

            elif self.path == "/api/reply":
                text = (body.get("text") or "").strip()
                if ACTIVE_SESSION["context"] is None:
                    ACTIVE_SESSION["context"] = _build_context("חן כהן", "גן שקד", "2026-12-01", "08:00-14:00")
                    _ensure_dashboard_shift_open("גן שקד", "2026-12-01", "08:00-14:00")
                ctx = ACTIVE_SESSION["context"]
                ACTIVE_SESSION["messages"].append({"role": "user", "text": text})

                if stub_mode:
                    extracted = _simulate_stub_classification(text)
                else:
                    sig = inspect.signature(classify_substitute_reply)
                    if "use_special_classifier" in sig.parameters:
                        extracted = classify_substitute_reply(
                            ctx, text, stub_mode=False, use_special_classifier=True
                        )
                    else:
                        extracted = classify_substitute_reply(ctx, text, stub_mode=False)

                bot_reply = _compose_bot_reply(ctx, text, extracted, stub_mode=stub_mode)
                ACTIVE_SESSION["messages"].append({"role": "agent", "text": bot_reply})
                ctx.chat_history.append({"role": "user", "content": text})
                ctx.chat_history.append({"role": "assistant", "content": bot_reply})

                self._send_json(
                    {
                        "messages": ACTIVE_SESSION["messages"],
                        "willingness": getattr(extracted, "willingness", None),
                        "arrival_time": getattr(extracted, "arrival_time", None),
                        "confidence": getattr(extracted, "confidence", None),
                        "notes": getattr(extracted, "notes", ""),
                    }
                )

            elif self.path == "/api/eval":
                self._send_json(run_eval_lab(stub_mode=stub_mode))

            else:
                self._send_json({"error": "Unknown endpoint"}, status=404)
        except Exception as exc:
            self._send_json({"error": str(exc)}, status=500)


def main() -> None:
    set_default_store(LiveDataStore(json_path="data/app_state.json", auto_load=True))
    port = 8000
    server = HTTPServer(("127.0.0.1", port), DashboardHandler)
    url = f"http://127.0.0.1:{port}"
    print(f"Developer Dashboard is running at: {url}")
    print("Press Ctrl+C in the terminal to stop the server.")
    threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDashboard stopped.")
        server.server_close()


if __name__ == "__main__":
    main()