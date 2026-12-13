"""
User-Facing Coordinator Application (MVP Stage 2).

Clean, non-technical web/mobile-style interface for the kindergarten
coordinator to report sudden staff absences via a dedicated modal button,
view live status of absence calls, and receive closure notifications once
a ranked substitute confirms assignment.
"""

import html as _html
import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Dict, List

from source.data_store import (
    DEFAULT_GARDEN_HOURS,
    LiveDataStore,
    get_default_store,
    set_default_store,
)
from source.tools import report_staff_absence


def _get_gardens_catalog() -> List[Dict[str, Any]]:
    store = get_default_store()
    result: List[Dict[str, Any]] = []
    for g_name in store.list_gardens():
        g_data = store.get_garden(g_name) or {}
        start_h, end_h = DEFAULT_GARDEN_HOURS.get(g_name, ("08:00", "14:00"))
        g_data["default_start"] = start_h
        g_data["default_end"] = end_h
        result.append(g_data)
    return result


def _render_garden_options_html() -> str:
    options: List[str] = []
    for idx, g_name in enumerate(get_default_store().list_gardens()):
        selected = " selected" if idx == 0 else ""
        escaped = _html.escape(g_name, quote=True)
        options.append(f'<option value="{escaped}"{selected}>{escaped}</option>')
    return "\n            ".join(options)


APP_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="he" dir="rtl">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>שיבוצית — מערכת רכזת שיבוץ סייעות</title>
<style>
  :root {
    --bg: #f1f5f9;
    --surface: #ffffff;
    --primary: #0d9488;
    --primary-hover: #0f766e;
    --accent: #f97316;
    --accent-hover: #ea580c;
    --text: #0f172a;
    --muted: #64748b;
    --border: #e2e8f0;
    --open-bg: #eff6ff;
    --open-text: #1d4ed8;
    --prog-bg: #fef3c7;
    --prog-text: #b45309;
    --fill-bg: #dcfce7;
    --fill-text: #15803d;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
    background: var(--bg);
    color: var(--text);
  }
  .topbar {
    background: linear-gradient(135deg, #0f766e, #115e59);
    color: #fff;
    padding: 18px 24px;
    box-shadow: 0 2px 10px rgba(15, 118, 110, 0.2);
  }
  .topbar-inner {
    max-width: 960px;
    margin: 0 auto;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 14px;
    flex-wrap: wrap;
  }
  .brand h1 {
    margin: 0;
    font-size: 22px;
    letter-spacing: -0.3px;
  }
  .brand p {
    margin: 4px 0 0;
    font-size: 13px;
    opacity: 0.9;
  }
  .btn-report {
    background: var(--accent);
    color: #fff;
    border: none;
    padding: 12px 22px;
    border-radius: 999px;
    font-size: 15px;
    font-weight: 700;
    cursor: pointer;
    box-shadow: 0 4px 12px rgba(249, 115, 22, 0.35);
    display: inline-flex;
    align-items: center;
    gap: 8px;
    transition: transform 0.12s ease, background 0.15s ease;
  }
  .btn-report:hover {
    background: var(--accent-hover);
    transform: translateY(-1px);
  }
  .main {
    max-width: 960px;
    margin: 22px auto;
    padding: 0 18px 40px;
  }
  .kpi-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 14px;
    margin-bottom: 20px;
  }
  @media (max-width: 640px) { .kpi-grid { grid-template-columns: 1fr; } }
  .kpi-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 16px 18px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    box-shadow: 0 1px 3px rgba(0,0,0,0.03);
  }
  .kpi-card .val { font-size: 26px; font-weight: 800; color: var(--primary); }
  .kpi-card .lbl { font-size: 13px; color: var(--muted); font-weight: 600; }

  .alert-banner {
    background: #ecfdf5;
    border: 1px solid #6ee7b7;
    border-right: 5px solid #059669;
    border-radius: 12px;
    padding: 14px 18px;
    margin-bottom: 20px;
    display: none;
  }
  .alert-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 8px;
  }
  .btn-ghost {
    background: #fff;
    border: 1px solid var(--border);
    color: var(--text);
    padding: 6px 12px;
    border-radius: 8px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
  }
  .btn-ghost:hover { background: #f8fafc; }

  .section-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 12px;
  }
  .section-head h2 {
    margin: 0;
    font-size: 18px;
  }

  .calls-list {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  .call-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 16px 18px;
    box-shadow: 0 1px 3px rgba(0,0,0,0.04);
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 16px;
    flex-wrap: wrap;
  }
  .call-title {
    display: flex;
    align-items: center;
    gap: 10px;
    margin-bottom: 6px;
  }
  .call-title h3 {
    margin: 0;
    font-size: 17px;
  }
  .ticket-pill {
    font-size: 12px;
    font-weight: 700;
    color: var(--muted);
    background: #f1f5f9;
    padding: 2px 8px;
    border-radius: 6px;
  }
  .call-meta {
    font-size: 13px;
    color: #334155;
    line-height: 1.6;
  }
  .status-pill {
    padding: 6px 12px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 700;
    display: inline-block;
  }
  .status-OPEN { background: var(--open-bg); color: var(--open-text); }
  .status-IN_PROGRESS { background: var(--prog-bg); color: var(--prog-text); }
  .status-FILLED { background: var(--fill-bg); color: var(--fill-text); }

  .empty-state {
    background: var(--surface);
    border: 2px dashed #cbd5e1;
    border-radius: 16px;
    padding: 42px 20px;
    text-align: center;
    color: var(--muted);
  }

  /* Modal */
  .modal-backdrop {
    position: fixed;
    inset: 0;
    background: rgba(15, 23, 42, 0.55);
    display: none;
    align-items: center;
    justify-content: center;
    padding: 16px;
    z-index: 1000;
  }
  .modal-backdrop.open { display: flex; }
  .modal-card {
    background: #fff;
    width: 100%;
    max-width: 560px;
    border-radius: 18px;
    padding: 22px 24px;
    box-shadow: 0 20px 40px rgba(0,0,0,0.2);
    max-height: 92vh;
    overflow-y: auto;
  }
  .modal-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 14px;
    border-bottom: 1px solid var(--border);
    padding-bottom: 10px;
  }
  .modal-top h2 { margin: 0; font-size: 19px; }
  .close-x {
    background: transparent;
    border: none;
    font-size: 22px;
    cursor: pointer;
    color: var(--muted);
  }
  .field { margin-bottom: 13px; }
  .field label {
    display: block;
    font-size: 13px;
    font-weight: 700;
    color: #334155;
    margin-bottom: 5px;
  }
  .field input, .field select, .field textarea {
    width: 100%;
    padding: 10px 12px;
    border: 1px solid #cbd5e1;
    border-radius: 10px;
    font-size: 14px;
    font-family: inherit;
    background: #fff;
  }
  .row-2 {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
  }
  .garden-card-preview {
    background: #f0fdfa;
    border: 1px solid #99f6e4;
    border-radius: 10px;
    padding: 10px 12px;
    font-size: 12.5px;
    color: #115e59;
    margin-bottom: 13px;
    line-height: 1.5;
  }
  .checks {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    background: #f8fafc;
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 9px 12px;
  }
  .checks label {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    margin: 0;
    font-weight: 500;
    cursor: pointer;
  }
  .checks input { width: auto; }
  .modal-actions {
    display: flex;
    justify-content: flex-end;
    gap: 10px;
    margin-top: 18px;
  }
  .btn-submit {
    background: var(--primary);
    color: #fff;
    border: none;
    padding: 11px 20px;
    border-radius: 10px;
    font-size: 15px;
    font-weight: 700;
    cursor: pointer;
  }
  .btn-submit:hover { background: var(--primary-hover); }
  .btn-submit:disabled { opacity: 0.6; cursor: wait; }
  .toast {
    position: fixed;
    bottom: 22px;
    left: 22px;
    background: #0f172a;
    color: #fff;
    padding: 12px 18px;
    border-radius: 10px;
    font-size: 14px;
    box-shadow: 0 8px 20px rgba(0,0,0,0.2);
    display: none;
    z-index: 1100;
  }
</style>
</head>
<body>

<header class="topbar">
  <div class="topbar-inner">
    <div class="brand">
      <h1>שיבוצית — מוקד רכזת סייעות</h1>
      <p>ניהול היעדרויות ושיבוץ מחליפות בגני הילדים</p>
    </div>
    <button class="btn-report" onclick="openReportModal()">
      <span>+</span>
      <span>דיווח היעדרות</span>
    </button>
  </div>
</header>

<main class="main">

  <div id="alertsBanner" class="alert-banner">
    <div class="alert-header">
      <b style="color:#065f46; font-size:15px;">🔔 עדכוני שיבוץ סופיים</b>
      <button class="btn-ghost" onclick="markAlertsRead()">סמן כנקרא</button>
    </div>
    <div id="alertsList" style="font-size:13.5px; color:#064e3b; line-height:1.6;"></div>
  </div>

  <div class="kpi-grid">
    <div class="kpi-card">
      <div>
        <div class="lbl">ממתינות לדירוג סייעות</div>
        <div style="font-size:11px; color:#94a3b8;">מוכן להרצת שלב 3</div>
      </div>
      <div class="val" id="kpiOpen">0</div>
    </div>
    <div class="kpi-card">
      <div>
        <div class="lbl">בטיפול / שיחה פעילה</div>
        <div style="font-size:11px; color:#94a3b8;">ממתין לאישור סייעת</div>
      </div>
      <div class="val" id="kpiInProgress" style="color:#d97706;">0</div>
    </div>
    <div class="kpi-card">
      <div>
        <div class="lbl">שובצו בהצלחה</div>
        <div style="font-size:11px; color:#94a3b8;">משמרת מאוישת</div>
      </div>
      <div class="val" id="kpiFilled" style="color:#16a34a;">0</div>
    </div>
  </div>

  <div class="section-head">
    <h2>קריאות היעדרות</h2>
    <button class="btn-ghost" onclick="refreshApp()">רענן נתונים</button>
  </div>

  <div id="callsContainer" class="calls-list"></div>
</main>

<!-- Modal: דיווח היעדרות -->
<div id="reportModal" class="modal-backdrop" onclick="if(event.target===this) closeReportModal()">
  <div class="modal-card">
    <div class="modal-top">
      <h2>דיווח על היעדרות סייעת</h2>
      <button class="close-x" onclick="closeReportModal()">&times;</button>
    </div>

    <div class="field">
      <label>גן ילדים</label>
      <select id="mGarden" onchange="onGardenSelect()">
        __GARDEN_OPTIONS__
      </select>
    </div>

    <div id="mGardenInfo" class="garden-card-preview">טוען פרטי גן...</div>

    <div class="field">
      <label>אשת צוות שנעדרת</label>
      <select id="mStaff"></select>
    </div>

    <div class="row-2">
      <div class="field">
        <label>תאריך ההיעדרות</label>
        <input type="date" id="mDate" value="2026-12-02" />
      </div>
      <div class="row-2">
        <div class="field">
          <label>משעה</label>
          <input type="time" id="mStart" value="08:00" />
        </div>
        <div class="field">
          <label>עד שעה</label>
          <input type="time" id="mEnd" value="14:00" />
        </div>
      </div>
    </div>

    <div class="field">
      <label>הכשרות נדרשות למחליפה</label>
      <div class="checks">
        <label><input type="checkbox" name="mReq" value="עזרה ראשונה" checked /> עזרה ראשונה</label>
        <label><input type="checkbox" name="mReq" value="חינוך מיוחד" /> חינוך מיוחד</label>
        <label><input type="checkbox" name="mReq" value="גיל הרך" /> גיל הרך</label>
      </div>
    </div>

    <div class="field">
      <label>דגשים נוספים למשמרת (אופציונלי)</label>
      <textarea id="mNotes" rows="2" placeholder="לדוגמה: יום טיול, יש לפתוח את השער האחורי..."></textarea>
    </div>

    <div class="modal-actions">
      <button class="btn-ghost" onclick="closeReportModal()">ביטול</button>
      <button class="btn-submit" id="submitReportBtn" onclick="submitReport()">פתח קריאת היעדרות</button>
    </div>
  </div>
</div>

<div id="toast" class="toast"></div>

<script>
let GARDENS = [];

function showToast(msg) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.style.display = 'block';
  setTimeout(() => { t.style.display = 'none'; }, 3600);
}

function openReportModal() {
  onGardenSelect();
  document.getElementById('reportModal').classList.add('open');
}

function closeReportModal() {
  document.getElementById('reportModal').classList.remove('open');
}

function onGardenSelect() {
  const name = document.getElementById('mGarden').value;
  const g = GARDENS.find(item => item.garden_name === name);
  const staffEl = document.getElementById('mStaff');
  const previewEl = document.getElementById('mGardenInfo');

  staffEl.innerHTML = '';
  if (!g) return;

  (g.staff_members || []).forEach(member => {
    const opt = document.createElement('option');
    opt.value = member;
    opt.textContent = member;
    if (member.includes('סייעת')) opt.selected = true;
    staffEl.appendChild(opt);
  });

  if (g.default_start) document.getElementById('mStart').value = g.default_start;
  if (g.default_end) document.getElementById('mEnd').value = g.default_end;

  previewEl.innerHTML =
    '<b>כתובת:</b> ' + g.address + '<br/>' +
    '<b>דגשים קבועים בגן:</b> ' + (g.special_notes || 'אין דגשים מיוחדים');
}

async function submitReport() {
  const btn = document.getElementById('submitReportBtn');
  btn.disabled = true;
  try {
    const reqs = Array.from(document.querySelectorAll('input[name="mReq"]:checked')).map(el => el.value);
    const res = await fetch('/api/absences', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        garden_name: document.getElementById('mGarden').value,
        absent_staff_member: document.getElementById('mStaff').value,
        shift_date: document.getElementById('mDate').value,
        start_time: document.getElementById('mStart').value,
        end_time: document.getElementById('mEnd').value,
        requirements: reqs,
        notes: document.getElementById('mNotes').value
      })
    });
    const data = await res.json();
    if (data.error) {
      alert(data.error);
      return;
    }
    document.getElementById('mNotes').value = '';
    closeReportModal();
    showToast('קריאה ' + data.absence.ticket_code + ' נפתחה וממתינה לדירוג סייעות');
    await refreshApp();
  } finally {
    btn.disabled = false;
  }
}

async function markAlertsRead() {
  await fetch('/api/notifications/read', { method: 'POST' });
  await refreshApp();
}

async function refreshApp() {
  const res = await fetch('/api/state');
  const data = await res.json();
  GARDENS = data.gardens || [];

  const absences = data.absences || [];
  const openCount = absences.filter(a => a.status === 'OPEN').length;
  const progCount = absences.filter(a => a.status === 'IN_PROGRESS').length;
  const fillCount = absences.filter(a => a.status === 'FILLED').length;

  document.getElementById('kpiOpen').textContent = openCount;
  document.getElementById('kpiInProgress').textContent = progCount;
  document.getElementById('kpiFilled').textContent = fillCount;

  // Closure Notifications
  const notifs = data.notifications || [];
  const banner = document.getElementById('alertsBanner');
  const listEl = document.getElementById('alertsList');
  if (notifs.length > 0) {
    banner.style.display = 'block';
    listEl.innerHTML = notifs.slice(0, 5).map(n =>
      '<div>' + (n.is_read ? '' : '<b>[חדש]</b> ') + '<b>' + n.title + '</b> — ' + n.message + '</div>'
    ).join('');
  } else {
    banner.style.display = 'none';
  }

  // Calls List
  const container = document.getElementById('callsContainer');
  if (absences.length === 0) {
    container.innerHTML =
      '<div class="empty-state">' +
      '<div style="font-size:34px; margin-bottom:8px;">📋</div>' +
      '<div style="font-size:16px; font-weight:700; color:#334155;">אין קריאות היעדרות פתוחות כרגע</div>' +
      '<div style="font-size:13.5px; margin-top:4px;">לחצי על כפתור <b>"+ דיווח היעדרות"</b> למעלה כדי לפתוח קריאה חדשה</div>' +
      '</div>';
    return;
  }

  const statusText = {
    'OPEN': 'ממתין לדירוג סייעות (שלב 3)',
    'IN_PROGRESS': 'בשיחה מול מועמדת',
    'FILLED': 'שובצה מחליפה בהצלחה'
  };

  container.innerHTML = absences.map(a => {
    const reqs = (a.requirements || []).join(', ') || 'ללא דרישות מיוחדות';
    const noteLine = a.notes ? '<br/><b>דגש ליום זה:</b> ' + a.notes : '';
    const assignedLine = a.assigned_candidate_name
      ? '<div style="margin-top:6px; color:#15803d; font-weight:700;">✅ מחליפה משובצת: ' +
        a.assigned_candidate_name + (a.arrival_time ? ' (הגעה ב-' + a.arrival_time + ')' : ' (הגעה בזמן)') + '</div>'
      : '';

    return (
      '<div class="call-card">' +
        '<div>' +
          '<div class="call-title">' +
            '<h3>' + a.garden_name + '</h3>' +
            '<span class="ticket-pill">' + a.ticket_code + '</span>' +
          '</div>' +
          '<div class="call-meta">' +
            '<b>נעדרת:</b> ' + (a.absent_staff_member || 'סייעת קבועה') + ' &bull; ' +
            '<b>תאריך:</b> ' + a.date + ' (' + a.shift_hours + ')<br/>' +
            '<b>הכשרות נדרשות:</b> ' + reqs +
            noteLine +
          '</div>' +
          assignedLine +
        '</div>' +
        '<div>' +
          '<span class="status-pill status-' + a.status + '">' + (statusText[a.status] || a.status) + '</span>' +
        '</div>' +
      '</div>'
    );
  }).join('');
}

refreshApp();
</script>
</body>
</html>
"""


def _build_app_html() -> str:
    return APP_HTML_TEMPLATE.replace("__GARDEN_OPTIONS__", _render_garden_options_html())


class CoordinatorAppHandler(BaseHTTPRequestHandler):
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
            raw = _build_app_html().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        elif self.path == "/api/state":
            store = get_default_store()
            self._send_json(
                {
                    "gardens": _get_gardens_catalog(),
                    "absences": store.list_absence_requests(),
                    "notifications": store.list_notifications(),
                }
            )
        else:
            self._send_json({"error": "Not found"}, status=404)

    def do_POST(self) -> None:
        try:
            body = self._read_json()
            if self.path == "/api/absences":
                res = report_staff_absence(
                    garden_name=body.get("garden_name", ""),
                    shift_date=body.get("shift_date", ""),
                    start_time=body.get("start_time", ""),
                    end_time=body.get("end_time", ""),
                    absent_staff_member=body.get("absent_staff_member", ""),
                    notes=body.get("notes", ""),
                    requirements=body.get("requirements", []),
                )
                self._send_json({"absence": res["absence"]})
            elif self.path == "/api/notifications/read":
                get_default_store().mark_notifications_read()
                self._send_json({"ok": True})
            else:
                self._send_json({"error": "Unknown endpoint"}, status=404)
        except Exception as exc:
            self._send_json({"error": str(exc)}, status=400)


def main() -> None:
    set_default_store(LiveDataStore(json_path="data/app_state.json", auto_load=True))
    port = 8501
    server = HTTPServer(("127.0.0.1", port), CoordinatorAppHandler)
    url = f"http://127.0.0.1:{port}"
    print(f"Coordinator App is running at: {url}")
    print("Press Ctrl+C in the terminal to stop the app.")
    threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nCoordinator App stopped.")
        server.server_close()


if __name__ == "__main__":
    main()