"""
User-Facing Coordinator Application (End-to-End Connected Pipeline).

Features:
1. Coordinator reports a sudden absence via '+ דיווח היעדרות'.
2. Immediately and automatically:
   - Runs Stage 3 SQL availability filtering & heuristic ranking (no manual click needed).
   - Sends WhatsApp confirmation requests to the Top 3 ranked substitutes.
3. Displays live WhatsApp outreach threads for the Top 3 candidates and allows
   simulating/receiving candidate replies right inside each absence card.
4. Automatically assigns the FIRST candidate who confirms positively, closes the
   other 2 outreach threads, and displays a prominent closure alert banner to the coordinator.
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
from source.outreach_manager import (
    dispatch_absence_pipeline,
    process_candidate_whatsapp_reply,
)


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


APP_HTML_TEMPLATE = r"""<!DOCTYPE html>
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
    max-width: 1060px;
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
  .topbar-actions {
    display: flex;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
  }
  .mode-picker {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    background: rgba(255, 255, 255, 0.14);
    border: 1px solid rgba(255, 255, 255, 0.28);
    padding: 7px 12px;
    border-radius: 999px;
    font-size: 12.5px;
    font-weight: 700;
    color: #fff;
  }
  .mode-picker select {
    background: #ffffff;
    color: #0f172a;
    border: none;
    border-radius: 999px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 700;
    cursor: pointer;
    font-family: inherit;
  }
  .nav-tabs {
    background: #fff;
    border-bottom: 1px solid var(--border);
    padding: 0 24px;
  }
  .nav-tabs-inner {
    max-width: 1060px;
    margin: 0 auto;
    display: flex;
    gap: 8px;
  }
  .tab-btn {
    background: transparent;
    border: none;
    border-bottom: 3px solid transparent;
    padding: 13px 16px;
    font-size: 14px;
    font-weight: 700;
    color: var(--muted);
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 7px;
  }
  .tab-btn.active {
    color: var(--primary-hover);
    border-bottom-color: var(--primary);
  }
  .tab-pill {
    background: #f1f5f9;
    color: #334155;
    font-size: 11.5px;
    padding: 2px 8px;
    border-radius: 999px;
  }
  .tab-btn.active .tab-pill {
    background: #ccfbf1;
    color: #0f766e;
  }
  .main {
    max-width: 1060px;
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
    box-shadow: 0 4px 14px rgba(5, 150, 105, 0.12);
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
    flex-wrap: wrap;
    gap: 10px;
  }
  .section-head h2 {
    margin: 0;
    font-size: 18px;
  }

  .calls-list {
    display: flex;
    flex-direction: column;
    gap: 18px;
  }
  .call-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 18px 20px;
    box-shadow: 0 2px 6px rgba(0,0,0,0.04);
  }
  .call-top {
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
    font-size: 18px;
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
    font-size: 13.5px;
    color: #334155;
    line-height: 1.65;
  }
  .status-pill {
    padding: 6px 13px;
    border-radius: 999px;
    font-size: 12.5px;
    font-weight: 700;
    display: inline-block;
  }
  .status-OPEN { background: var(--open-bg); color: var(--open-text); }
  .status-IN_PROGRESS { background: var(--prog-bg); color: var(--prog-text); }
  .status-FILLED { background: var(--fill-bg); color: var(--fill-text); }

  .pipeline-section {
    margin-top: 16px;
    padding-top: 14px;
    border-top: 1px solid var(--border);
  }
  .sub-header {
    font-size: 13.5px;
    font-weight: 800;
    color: #0f766e;
    margin-bottom: 8px;
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .rank-table, .roster-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
    background: #fff;
  }
  .rank-table th, .rank-table td,
  .roster-table th, .roster-table td {
    padding: 8px 10px;
    border-bottom: 1px solid var(--border);
    text-align: right;
  }
  .rank-table th, .roster-table th {
    background: #f8fafc;
    color: var(--muted);
    font-size: 12px;
  }
  .rank-badge {
    background: #0d9488;
    color: #fff;
    font-weight: 800;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 12px;
  }
  .sent-tag {
    display: inline-block;
    background: #dbeafe;
    color: #1e40af;
    font-size: 11px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 6px;
    margin-right: 4px;
  }
  .score-pill {
    background: #ecfdf5;
    color: #065f46;
    border: 1px solid #a7f3d0;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 6px;
  }
  .excluded-note {
    margin-top: 8px;
    font-size: 12px;
    color: var(--muted);
    background: #f8fafc;
    padding: 8px 10px;
    border-radius: 8px;
  }

  /* WhatsApp Top-3 Cards */
  .wa-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 12px;
    margin-top: 10px;
  }
  @media (max-width: 860px) { .wa-grid { grid-template-columns: 1fr; } }
  .wa-card {
    border: 1px solid #cbd5e1;
    border-radius: 12px;
    background: #f8fafc;
    padding: 12px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }
  .wa-card.winner {
    border: 2px solid #16a34a;
    background: #f0fdf4;
  }
  .wa-card.closed {
    opacity: 0.72;
    background: #f1f5f9;
  }
  .wa-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 8px;
  }
  .wa-status {
    font-size: 11px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 999px;
  }
  .wa-SENT, .wa-PENDING, .wa-QUESTION_ANSWERED { background: #fef3c7; color: #92400e; }
  .wa-CONFIRMED_ASSIGNED { background: #dcfce7; color: #15803d; }
  .wa-DECLINED { background: #fee2e2; color: #b91c1c; }
  .wa-CLOSED_FILLED { background: #e2e8f0; color: #475569; }
  .wa-ESCALATED { background: #ffedd5; color: #c2410c; }
  .ai-extract-badge {
    display: inline-block;
    margin-bottom: 7px;
    padding: 2px 8px;
    border-radius: 6px;
    background: #f1f5f9;
    border: 1px solid #e2e8f0;
    color: #475569;
    font-size: 10.5px;
    font-weight: 600;
  }

  .wa-messages {
    background: #efeae2;
    border-radius: 10px;
    padding: 8px;
    max-height: 185px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 6px;
    margin-bottom: 8px;
  }
  .msg-bubble {
    font-size: 12px;
    line-height: 1.45;
    padding: 6px 9px;
    border-radius: 9px;
    white-space: pre-line;
    max-width: 94%;
  }
  .msg-bot {
    background: #ffffff;
    color: #0f172a;
    align-self: flex-start;
    border: 1px solid #e2e8f0;
  }
  .msg-candidate {
    background: #d9fdd3;
    color: #0f172a;
    align-self: flex-end;
    border: 1px solid #bbf7d0;
  }
  .wa-actions {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }
  .quick-btns {
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
  }
  .btn-wa-yes {
    background: #16a34a;
    color: #fff;
    border: none;
    padding: 5px 9px;
    border-radius: 7px;
    font-size: 11.5px;
    font-weight: 700;
    cursor: pointer;
  }
  .btn-wa-yes:hover { background: #15803d; }
  .btn-wa-late {
    background: #0284c7;
    color: #fff;
    border: none;
    padding: 5px 9px;
    border-radius: 7px;
    font-size: 11.5px;
    font-weight: 700;
    cursor: pointer;
  }
  .btn-wa-no {
    background: #fff;
    color: #b91c1c;
    border: 1px solid #fecaca;
    padding: 5px 9px;
    border-radius: 7px;
    font-size: 11.5px;
    font-weight: 700;
    cursor: pointer;
  }
  .wa-input-row {
    display: flex;
    gap: 5px;
  }
  .wa-input-row input {
    flex: 1;
    padding: 5px 8px;
    border: 1px solid #cbd5e1;
    border-radius: 7px;
    font-size: 12px;
  }
  .wa-input-row button {
    background: #0f766e;
    color: #fff;
    border: none;
    padding: 5px 10px;
    border-radius: 7px;
    font-size: 11.5px;
    font-weight: 700;
    cursor: pointer;
  }

  .roster-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 16px 18px;
    overflow-x: auto;
  }
  .day-cell {
    text-align: center !important;
  }
  .day-cell input[type="checkbox"] {
    width: 17px;
    height: 17px;
    accent-color: var(--primary);
    cursor: pointer;
  }
  .btn-save-row {
    background: var(--primary);
    color: #fff;
    border: none;
    padding: 5px 11px;
    border-radius: 7px;
    font-size: 12px;
    font-weight: 700;
    cursor: pointer;
  }
  .btn-save-row:hover { background: var(--primary-hover); }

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
  .day-avail-preview {
    background: #eff6ff;
    border: 1px solid #bfdbfe;
    border-radius: 10px;
    padding: 9px 12px;
    font-size: 12.5px;
    color: #1e3a8a;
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
      <p>דיווח היעדרות $\leftarrow$ דירוג אוטומטי $\leftarrow$ פנייה ל-3 סייעות מובילות $\leftarrow$ שיבוץ מיידי</p>
    </div>
    <div class="topbar-actions">
      <label class="mode-picker">
        <span>מצב הפעלה:</span>
        <select id="llmModeSelect">
          <option value="false" selected>הדמיה חכמה</option>
          <option value="true">מודל AI אמיתי</option>
        </select>
      </label>
      <button type="button" class="btn-report" onclick="openReportModal()">
        <span>+</span>
        <span>דיווח היעדרות</span>
      </button>
    </div>
  </div>
</header>

<nav class="nav-tabs">
  <div class="nav-tabs-inner">
    <button type="button" id="tabCallsBtn" class="tab-btn active" onclick="switchTab('calls')">
      <span>קריאות היעדרות ושיבוץ חי</span>
      <span class="tab-pill" id="tabCallsCount">0</span>
    </button>
    <button type="button" id="tabRosterBtn" class="tab-btn" onclick="switchTab('roster')">
      <span>מאגר סייעות וזמינות שבועית</span>
      <span class="tab-pill" id="tabRosterCount">0</span>
    </button>
  </div>
</nav>

<main class="main">

  <!-- VIEW 1: קריאות היעדרות ושיבוץ חי -->
  <div id="viewCalls">
    <div id="alertsBanner" class="alert-banner">
      <div class="alert-header">
        <b style="color:#065f46; font-size:15.5px;">🔔 התראת שיבוץ סופית לרכזת</b>
        <button type="button" class="btn-ghost" onclick="markAlertsRead()">סמן כנקרא</button>
      </div>
      <div id="alertsList" style="font-size:14px; color:#064e3b; line-height:1.6;"></div>
    </div>

    <div class="kpi-grid">
      <div class="kpi-card">
        <div>
          <div class="lbl">ממתינות לדירוג</div>
          <div style="font-size:11px; color:#94a3b8;">קריאות פתוחות</div>
        </div>
        <div class="val" id="kpiOpen">0</div>
      </div>
      <div class="kpi-card">
        <div>
          <div class="lbl">נשלחו הודעות וואטסאפ</div>
          <div style="font-size:11px; color:#94a3b8;">ממתין לאישור מ-3 המדורגות</div>
        </div>
        <div class="val" id="kpiInProgress" style="color:#d97706;">0</div>
      </div>
      <div class="kpi-card">
        <div>
          <div class="lbl">שובצו בהצלחה</div>
          <div style="font-size:11px; color:#94a3b8;">הראשונה שאישרה שובצה</div>
        </div>
        <div class="val" id="kpiFilled" style="color:#16a34a;">0</div>
      </div>
    </div>

    <div class="section-head">
      <h2>קריאות היעדרות</h2>
      <button type="button" class="btn-ghost" onclick="refreshApp()">רענן נתונים</button>
    </div>

    <div id="callsContainer" class="calls-list"></div>
  </div>

  <!-- VIEW 2: מאגר סייעות וזמינות שבועית -->
  <div id="viewRoster" style="display:none;">
    <div class="section-head">
      <div>
        <h2>מאגר סייעות ולוח זמינות שבועי</h2>
        <div style="font-size:13px; color:#64748b; margin-top:3px;">
          כאן ניתן לראות אילו סייעות זמינות בכל יום בשבוע, וכן לעדכן ימי עבודה לכל סייעת.
        </div>
      </div>
    </div>

    <div class="roster-card">
      <table class="roster-table">
        <thead>
          <tr>
            <th>שם הסייעת</th>
            <th>שכונה</th>
            <th>ניסיון</th>
            <th>הכשרות</th>
            <th>שעות זמינות</th>
            <th class="day-cell">א'</th>
            <th class="day-cell">ב'</th>
            <th class="day-cell">ג'</th>
            <th class="day-cell">ד'</th>
            <th class="day-cell">ה'</th>
            <th class="day-cell">ו'</th>
            <th>פעולה</th>
          </tr>
        </thead>
        <tbody id="rosterBody"></tbody>
      </table>
    </div>
  </div>

</main>

<!-- Modal: דיווח היעדרות -->
<div id="reportModal" class="modal-backdrop" onclick="if(event.target===this) closeReportModal()">
  <div class="modal-card">
    <div class="modal-top">
      <h2>דיווח על היעדרות סייעת</h2>
      <button type="button" class="close-x" onclick="closeReportModal()">&times;</button>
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
        <input type="date" id="mDate" value="2026-12-02" onchange="updateDateAvailabilityPreview()" />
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

    <div id="mDayAvailPreview" class="day-avail-preview"></div>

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
      <button type="button" class="btn-ghost" onclick="closeReportModal()">ביטול</button>
      <button type="button" class="btn-submit" id="submitReportBtn" onclick="submitReport()">פתח קריאה ושלח אוטומטית ל-3 מובילות</button>
    </div>
  </div>
</div>

<div id="toast" class="toast"></div>

<script>
let GARDENS = __INITIAL_GARDENS_JSON__;
let SUBSTITUTES = __INITIAL_SUBSTITUTES_JSON__;

const DAYS_ORDER = ['ראשון', 'שני', 'שלישי', 'רביעי', 'חמישי', 'שישי'];
const JS_DAY_TO_HEBREW = ['ראשון', 'שני', 'שלישי', 'רביעי', 'חמישי', 'שישי', 'שבת'];

function escapeHtml(str) {
  return String(str || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function showToast(msg) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.style.display = 'block';
  setTimeout(() => { t.style.display = 'none'; }, 4200);
}

function switchTab(tabName) {
  const isCalls = tabName === 'calls';
  document.getElementById('viewCalls').style.display = isCalls ? 'block' : 'none';
  document.getElementById('viewRoster').style.display = isCalls ? 'none' : 'block';
  document.getElementById('tabCallsBtn').classList.toggle('active', isCalls);
  document.getElementById('tabRosterBtn').classList.toggle('active', !isCalls);
}

function getHebrewDayFromInput(dateStr) {
  if (!dateStr) return '';
  const parts = dateStr.split('-').map(Number);
  if (parts.length !== 3) return '';
  const dt = new Date(parts[0], parts[1] - 1, parts[2]);
  return JS_DAY_TO_HEBREW[dt.getDay()] || '';
}

function updateDateAvailabilityPreview() {
  const dateStr = document.getElementById('mDate').value;
  const box = document.getElementById('mDayAvailPreview');
  const dayHeb = getHebrewDayFromInput(dateStr);
  if (!dayHeb) {
    box.style.display = 'none';
    return;
  }
  box.style.display = 'block';
  const availSubs = SUBSTITUTES.filter(s => (s.available_days || []).includes(dayHeb));
  if (availSubs.length === 0) {
    box.innerHTML = '<b>יום ' + dayHeb + ':</b> אין סייעות שמוגדרות כזמינות ביום זה.';
  } else {
    const names = availSubs.map(s => escapeHtml(s.full_name) + ' (' + escapeHtml(s.neighborhood) + ')').join(', ');
    box.innerHTML = '<b>יום ' + dayHeb + ' — ' + availSubs.length + ' סייעות זמינות:</b> ' + names +
      '<br/><small>מיד לאחר פתיחת הקריאה יבוצע דירוג אוטומטי והודעת אישור תישלח ל-3 המדורגות הגבוהות ביותר.</small>';
  }
}

function openReportModal() {
  onGardenSelect();
  updateDateAvailabilityPreview();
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
    '<b>כתובת:</b> ' + escapeHtml(g.address) + '<br/>' +
    '<b>דגשים קבועים בגן:</b> ' + escapeHtml(g.special_notes || 'אין דגשים מיוחדים');
}

function isUseLlm() {
  const el = document.getElementById('llmModeSelect');
  return el ? el.value === 'true' : false;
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
        notes: document.getElementById('mNotes').value,
        use_llm: isUseLlm()
      })
    });
    const data = await res.json();
    if (data.error) {
      alert(data.error);
      return;
    }
    document.getElementById('mNotes').value = '';
    closeReportModal();
    const sentCount = (data.outreach_threads || []).length;
    showToast('קריאה ' + data.absence.ticket_code + ' נפתחה! בוצע דירוג אוטומטי ונשלחו הודעות ל-' + sentCount + ' סייעות מובילות');
    await refreshApp();
  } catch (err) {
    alert('שגיאה בפתיחת הקריאה: ' + err);
  } finally {
    btn.disabled = false;
  }
}

async function sendCandidateReply(threadId, customText) {
  const textToSend = customText !== undefined
    ? customText
    : (document.getElementById('waInput-' + threadId).value || '').trim();
  if (!textToSend) return;

  const res = await fetch('/api/whatsapp/reply', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      thread_id: threadId,
      reply_text: textToSend,
      use_llm: isUseLlm()
    })
  });
  const data = await res.json();
  if (data.error) {
    alert(data.error);
    return;
  }
  if (data.action === 'ASSIGNED') {
    showToast('🎉 ' + data.thread.candidate_name + ' אישרה ראשונה ושובצה למשמרת! התראה נשלחה לרכזת');
  } else if (data.action === 'DECLINED') {
    showToast(data.thread.candidate_name + ' עדכנה שאינה יכולה להגיע');
  }
  await refreshApp();
}

function sendQuickReplyFromBtn(btnEl) {
  const threadId = btnEl.dataset.thread;
  const msg = btnEl.dataset.msg;
  sendCandidateReply(threadId, msg);
}

function renderRosterTable() {
  const tbody = document.getElementById('rosterBody');
  document.getElementById('tabRosterCount').textContent = SUBSTITUTES.length;
  tbody.innerHTML = SUBSTITUTES.map(s => {
    const certs = (s.certifications || []).join(', ') || 'ללא';
    const days = s.available_days || [];
    const dayChecks = DAYS_ORDER.map(dayName => {
      const checked = days.includes(dayName) ? ' checked' : '';
      return '<td class="day-cell"><input type="checkbox" name="subDay-' + s.substitute_id +
        '" value="' + dayName + '"' + checked + ' /></td>';
    }).join('');
    return (
      '<tr>' +
        '<td><b>' + escapeHtml(s.full_name) + '</b><br/><small style="color:#64748b;">' + escapeHtml(s.phone_number) + '</small></td>' +
        '<td>' + escapeHtml(s.neighborhood) + '</td>' +
        '<td>' + s.experience_years + ' שנים</td>' +
        '<td>' + escapeHtml(certs) + '</td>' +
        '<td>' + escapeHtml(s.available_start || '07:30') + ' - ' + escapeHtml(s.available_end || '15:00') + '</td>' +
        dayChecks +
        '<td><button type="button" class="btn-save-row" onclick="saveSubDays(' + s.substitute_id + ')">שמור</button></td>' +
      '</tr>'
    );
  }).join('');
}

async function saveSubDays(subId) {
  const checkedDays = Array.from(
    document.querySelectorAll('input[name="subDay-' + subId + '"]:checked')
  ).map(el => el.value);

  const res = await fetch('/api/substitutes/availability', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      substitute_id: subId,
      available_days: checkedDays
    })
  });
  const data = await res.json();
  if (data.error) {
    alert(data.error);
    return;
  }
  showToast('ימי הזמינות של ' + data.substitute.full_name + ' עודכנו');
  await refreshApp();
}

async function markAlertsRead() {
  await fetch('/api/notifications/read', { method: 'POST' });
  await refreshApp();
}

function renderRankingSection(absence) {
  const candidates = absence.ranked_candidates || [];
  const excluded = absence.excluded_candidates || [];
  const contactedSet = new Set(absence.contacted_candidates || []);

  if (candidates.length === 0 && excluded.length === 0) {
    return '';
  }

  let html = '<div class="pipeline-section">' +
    '<div class="sub-header">📊 שלב 1 (אוטומטי): תוצאות סינון SQL ודירוג יוריסטי — יום ' +
    escapeHtml(absence.day_of_week || '') + ' (' + escapeHtml(absence.shift_hours) + ')</div>';

  if (candidates.length === 0) {
    html += '<div style="color:#b45309; font-size:13px;">לא נמצאו סייעות פנויות התואמות ליום ולשעות המשמרת.</div>';
  } else {
    html += '<table class="rank-table"><thead><tr>' +
      '<th>דירוג</th><th>שם הסייעת</th><th>שכונה ומרחק</th><th>ניסיון</th><th>הכשרות</th><th>ציון התאמה</th>' +
      '</tr></thead><tbody>';
    candidates.forEach(c => {
      const certs = (c.certifications || []).join(', ') || 'ללא';
      const bd = c.breakdown || {};
      const detail = 'ניסיון: +' + (bd.experience_score || 0) +
        ' | מרחק: ' + (bd.distance_penalty || 0) +
        ' | הכשרות: +' + (bd.certification_bonus || 0);
      const sentBadge = contactedSet.has(c.full_name)
        ? '<span class="sent-tag">נשלחה הודעה</span>'
        : '';
      html += '<tr>' +
        '<td><span class="rank-badge">#' + c.rank + '</span></td>' +
        '<td><b>' + escapeHtml(c.full_name) + '</b> ' + sentBadge + '<br/><small style="color:#64748b;">' + escapeHtml(c.phone_number) + '</small></td>' +
        '<td>' + escapeHtml(c.neighborhood) + ' (' + c.distance_km + ' ק"מ)</td>' +
        '<td>' + c.experience_years + ' שנים</td>' +
        '<td>' + escapeHtml(certs) + '</td>' +
        '<td><span class="score-pill">' + c.score + '</span><br/><small style="color:#64748b; font-size:11px;">' + escapeHtml(detail) + '</small></td>' +
        '</tr>';
    });
    html += '</tbody></table>';
  }

  if (excluded.length > 0) {
    const excItems = excluded.map(e => '<b>' + escapeHtml(e.candidate_name) + '</b> (' + escapeHtml(e.reason) + ')').join(' &bull; ');
    html += '<div class="excluded-note"><b>סוננו אוטומטית:</b> ' + excItems + '</div>';
  }

  html += '</div>';
  return html;
}

function renderOutreachThreadsSection(absence, allThreads) {
  const threads = allThreads.filter(t => t.absence_code === absence.ticket_code);
  if (threads.length === 0) return '';

  const waStatusLabels = {
    'SENT': 'נשלחה הודעה — ממתין לתשובה',
    'PENDING': 'ממתין לאישור סופי',
    'QUESTION_ANSWERED': 'נענתה שאלה — ממתין לאישור',
    'CONFIRMED_ASSIGNED': 'אישרה ראשונה ושובצה ✅',
    'DECLINED': 'סירבה / לא פנויה',
    'CLOSED_FILLED': 'נסגר (סייעת אחרת אישרה קודם)',
    'ESCALATED': 'הועבר לבדיקת רכזת'
  };

  const cardsHtml = threads.map(t => {
    const isWinner = t.status === 'CONFIRMED_ASSIGNED';
    const isClosed = t.status === 'CLOSED_FILLED' || t.status === 'DECLINED' || absence.status === 'FILLED';
    const cardCls = 'wa-card' + (isWinner ? ' winner' : (isClosed ? ' closed' : ''));

    const msgsHtml = (t.messages || []).map(m => {
      const cls = m.sender === 'candidate' ? 'msg-bubble msg-candidate' : 'msg-bubble msg-bot';
      return '<div class="' + cls + '">' + escapeHtml(m.text) + '</div>';
    }).join('');

    let controlsHtml = '';
    if (!isClosed && absence.status !== 'FILLED') {
      controlsHtml =
        '<div class="wa-actions">' +
          '<div class="quick-btns">' +
            '<button type="button" class="btn-wa-yes" data-thread="' + escapeHtml(t.thread_id) +
              '" data-msg="כן, אני מאשרת הגעה בזמן!" onclick="sendQuickReplyFromBtn(this)">✓ אשרי שיבוץ</button>' +
            '<button type="button" class="btn-wa-late" data-thread="' + escapeHtml(t.thread_id) +
              '" data-msg="כן, אוכל להגיע ב-08:15" onclick="sendQuickReplyFromBtn(this)">אגיע ב-08:15</button>' +
            '<button type="button" class="btn-wa-no" data-thread="' + escapeHtml(t.thread_id) +
              '" data-msg="לצערי לא פנויה היום" onclick="sendQuickReplyFromBtn(this)">✗ סרבי</button>' +
          '</div>' +
          '<div class="wa-input-row">' +
            '<input type="text" id="waInput-' + escapeHtml(t.thread_id) + '" placeholder="הקלידי תגובת סייעת (למשל: יש חניה? / כן מאשרת)..." ' +
              'onkeydown="if(event.key===\'Enter\') sendCandidateReply(\'' + escapeHtml(t.thread_id) + '\')" />' +
            '<button type="button" onclick="sendCandidateReply(\'' + escapeHtml(t.thread_id) + '\')">שלח</button>' +
          '</div>' +
        '</div>';
    }

    let aiBadgeHtml = '';
    const hasExtracted = t.extracted_status && t.extracted_status !== 'SENT';
    if (hasExtracted || t.arrival_time || (t.confidence !== null && t.confidence !== undefined)) {
      const badgeParts = ['AI: ' + escapeHtml(t.extracted_status || t.status)];
      if (t.arrival_time) {
        badgeParts.push('הגעה: ' + escapeHtml(t.arrival_time));
      }
      if (t.confidence !== null && t.confidence !== undefined) {
        badgeParts.push('ביטחון: ' + Math.round(Number(t.confidence) * 100) + '%');
      }
      aiBadgeHtml = '<div class="ai-extract-badge">' + badgeParts.join(' | ') + '</div>';
    }

    return (
      '<div class="' + cardCls + '">' +
        '<div>' +
          '<div class="wa-top">' +
            '<div><b>#' + t.rank + ' ' + escapeHtml(t.candidate_name) + '</b><br/><small style="color:#64748b;">' + escapeHtml(t.candidate_phone) + '</small></div>' +
            '<span class="wa-status wa-' + escapeHtml(t.status) + '">' + escapeHtml(waStatusLabels[t.status] || t.status) + '</span>' +
          '</div>' +
          aiBadgeHtml +
          '<div class="wa-messages">' + msgsHtml + '</div>' +
        '</div>' +
        controlsHtml +
      '</div>'
    );
  }).join('');

  return (
    '<div class="pipeline-section">' +
      '<div class="sub-header">💬 שלב 2 (אוטומטי): פניית וואטסאפ ל-3 המדורגות הראשונות (הראשונה שמאשרת משובצת)</div>' +
      '<div class="wa-grid">' + cardsHtml + '</div>' +
    '</div>'
  );
}

async function refreshApp() {
  const res = await fetch('/api/state');
  const data = await res.json();
  if (data.gardens && data.gardens.length > 0) {
    GARDENS = data.gardens;
  }
  if (data.substitutes && data.substitutes.length > 0) {
    SUBSTITUTES = data.substitutes;
  }

  renderRosterTable();

  const absences = data.absences || [];
  const allThreads = data.outreach_threads || [];
  document.getElementById('tabCallsCount').textContent = absences.length;

  const openCount = absences.filter(a => a.status === 'OPEN').length;
  const progCount = absences.filter(a => a.status === 'IN_PROGRESS').length;
  const fillCount = absences.filter(a => a.status === 'FILLED').length;

  document.getElementById('kpiOpen').textContent = openCount;
  document.getElementById('kpiInProgress').textContent = progCount;
  document.getElementById('kpiFilled').textContent = fillCount;

  const notifs = data.notifications || [];
  const banner = document.getElementById('alertsBanner');
  const listEl = document.getElementById('alertsList');
  if (notifs.length > 0) {
    banner.style.display = 'block';
    listEl.innerHTML = notifs.slice(0, 5).map(n =>
      '<div>' + (n.is_read ? '' : '<b>[התראה חדשה]</b> ') + '<b>' + escapeHtml(n.title) + '</b> — ' + escapeHtml(n.message) + '</div>'
    ).join('');
  } else {
    banner.style.display = 'none';
  }

  const container = document.getElementById('callsContainer');
  if (absences.length === 0) {
    container.innerHTML =
      '<div class="empty-state">' +
      '<div style="font-size:34px; margin-bottom:8px;">📋</div>' +
      '<div style="font-size:16px; font-weight:700; color:#334155;">אין קריאות היעדרות פתוחות כרגע</div>' +
      '<div style="font-size:13.5px; margin-top:4px;">לחצי על כפתור <b>"+ דיווח היעדרות"</b> למעלה — המערכת תדרג אוטומטית ותשלח הודעה ל-3 המובילות</div>' +
      '</div>';
    return;
  }

  const statusText = {
    'OPEN': 'פתוחה',
    'IN_PROGRESS': 'נשלחו הודעות ל-3 מובילות — ממתין לאישור',
    'FILLED': 'שובצה מחליפה בהצלחה ✅'
  };

  container.innerHTML = absences.map(a => {
    const reqs = (a.requirements || []).join(', ') || 'ללא דרישות מיוחדות';
    const noteLine = a.notes ? '<br/><b>דגש ליום זה:</b> ' + escapeHtml(a.notes) : '';
    const assignedLine = a.assigned_candidate_name
      ? '<div style="margin-top:8px; padding:8px 12px; background:#dcfce7; border-radius:8px; color:#15803d; font-weight:800;">' +
        '✅ שובצה אוטומטית להחלפה: ' + escapeHtml(a.assigned_candidate_name) +
        (a.arrival_time ? ' (שעת הגעה: ' + escapeHtml(a.arrival_time) + ')' : ' (הגעה בזמן)') +
        '</div>'
      : '';

    return (
      '<div class="call-card">' +
        '<div class="call-top">' +
          '<div>' +
            '<div class="call-title">' +
              '<h3>' + escapeHtml(a.garden_name) + '</h3>' +
              '<span class="ticket-pill">' + escapeHtml(a.ticket_code) + '</span>' +
            '</div>' +
            '<div class="call-meta">' +
              '<b>נעדרת:</b> ' + escapeHtml(a.absent_staff_member || 'סייעת קבועה') + ' &bull; ' +
              '<b>תאריך:</b> ' + escapeHtml(a.date) + ' (' + escapeHtml(a.shift_hours) + ')<br/>' +
              '<b>הכשרות נדרשות:</b> ' + escapeHtml(reqs) +
              noteLine +
            '</div>' +
            assignedLine +
          '</div>' +
          '<div>' +
            '<span class="status-pill status-' + escapeHtml(a.status) + '">' + escapeHtml(statusText[a.status] || a.status) + '</span>' +
          '</div>' +
        '</div>' +
        renderRankingSection(a) +
        renderOutreachThreadsSection(a, allThreads) +
      '</div>'
    );
  }).join('');
}

refreshApp();
</script>
</body>
<style>
  .wa-portal-link {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: #008069;
    color: #ffffff !important;
    text-decoration: none;
    padding: 7px 14px;
    border-radius: 10px;
    font-size: 13px;
    font-weight: 700;
    box-shadow: 0 2px 6px rgba(0, 128, 105, 0.25);
  }
  .wa-portal-link:hover { background: #016b58; }
  .coord-card-wa-btn {
    display: inline-block;
    margin-top: 8px;
    padding: 6px 11px;
    border-radius: 8px;
    background: #e7fce3;
    border: 1px solid #25d366;
    color: #075e54 !important;
    font-size: 12px;
    font-weight: 700;
    text-decoration: none;
  }
  .coord-card-wa-btn:hover { background: #d1f7c8; }
</style>
<script>
  (function() {
    function enhanceCoordinatorView() {
      const topbar = document.querySelector(".topbar, header");
      if (topbar && !document.getElementById("openWaPortalBtn")) {
        const link = document.createElement("a");
        link.id = "openWaPortalBtn";
        link.href = "/whatsapp";
        link.target = "_blank";
        link.className = "wa-portal-link";
        link.textContent = "📱 פתח מסך וואטסאפ סייעות ↗";
        topbar.appendChild(link);
      }

      document.querySelectorAll("[data-thread-id], .thread-card, .outreach-card").forEach(card => {
        card.querySelectorAll("form, input, textarea").forEach(el => {
          if (!el.closest(".absence-form")) el.style.display = "none";
        });
        if (!card.querySelector(".coord-card-wa-btn")) {
          const text = card.textContent || "";
          const nameMatch = text.match(/#\d+\s+([^\n\r0-9]+)/);
          const candName = nameMatch ? nameMatch[1].trim() : "";
          const a = document.createElement("a");
          a.href = candName ? `/whatsapp?candidate=${encodeURIComponent(candName)}` : "/whatsapp";
          a.target = "_blank";
          a.className = "coord-card-wa-btn";
          a.textContent = "פתח שיחה בוואטסאפ סייעת ↗";
          card.appendChild(a);
        }
      });
    }

    enhanceCoordinatorView();
    const observer = new MutationObserver(() => enhanceCoordinatorView());
    observer.observe(document.body, { childList: true, subtree: true });

    let prevSyncSignature = "";
    setInterval(async () => {
      const active = document.activeElement;
      if (active && ["INPUT", "TEXTAREA", "SELECT"].includes(active.tagName)) return;
      try {
        const res = await fetch("/api/state");
        if (!res.ok) return;
        const data = await res.json();
        const sig = JSON.stringify({
          a: (data.absences || []).map(x => [x.absence_code, x.status, x.assigned_substitute_name]),
          t: (data.outreach_threads || []).map(x => [x.thread_id, x.status, (x.messages || []).length])
        });
        if (prevSyncSignature && sig !== prevSyncSignature) {
          if (typeof loadState === "function") {
            await loadState();
          } else if (typeof fetchState === "function") {
            await fetchState();
          } else {
            window.location.reload();
          }
        }
        prevSyncSignature = sig;
      } catch (_) {}
    }, 2000);
  })();
</script>
</html>
"""


def _build_app_html() -> str:
    store = get_default_store()
    gardens_json = json.dumps(_get_gardens_catalog(), ensure_ascii=False)
    subs_json = json.dumps(store.list_substitutes(), ensure_ascii=False)
    return (
        APP_HTML_TEMPLATE
        .replace("__GARDEN_OPTIONS__", _render_garden_options_html())
        .replace("__INITIAL_GARDENS_JSON__", gardens_json)
        .replace("__INITIAL_SUBSTITUTES_JSON__", subs_json)
    )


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
        elif self.path.split("?", 1)[0] == "/whatsapp":
            from source.whatsapp_portal import build_whatsapp_html
            wa_bytes = build_whatsapp_html().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(wa_bytes)))
            self.end_headers()
            self.wfile.write(wa_bytes)
            return
        elif self.path == "/api/state":
            store = get_default_store()
            self._send_json(
                {
                    "gardens": _get_gardens_catalog(),
                    "substitutes": store.list_substitutes(),
                    "absences": store.list_absence_requests(),
                    "outreach_threads": store.list_outreach_threads(),
                    "notifications": store.list_notifications(),
                }
            )
        else:
            self._send_json({"error": "Not found"}, status=404)

    def do_POST(self) -> None:
        try:
            body = self._read_json()
            if self.path == "/api/absences":
                result = dispatch_absence_pipeline(
                    garden_name=body.get("garden_name", ""),
                    shift_date=body.get("shift_date", ""),
                    start_time=body.get("start_time", ""),
                    end_time=body.get("end_time", ""),
                    absent_staff_member=body.get("absent_staff_member", ""),
                    notes=body.get("notes", ""),
                    requirements=body.get("requirements", []),
                    use_llm=body.get("use_llm"),
                )
                self._send_json(result)
            elif self.path == "/api/whatsapp/reply":
                result = process_candidate_whatsapp_reply(
                    thread_id=body.get("thread_id", ""),
                    reply_text=body.get("reply_text", ""),
                    use_llm=body.get("use_llm"),
                )
                self._send_json(result)
            elif self.path == "/api/substitutes/availability":
                updated = get_default_store().update_substitute_availability(
                    substitute_id=int(body["substitute_id"]),
                    available_days=body.get("available_days", []),
                )
                self._send_json({"substitute": updated})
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