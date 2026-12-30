"""
User-Facing Coordinator Application (Decoupled Architecture).

Features:
1. Coordinator reports a sudden absence via '+ דיווח היעדרות'.
2. Immediately and automatically:
   - Runs Stage 3 SQL availability filtering & heuristic ranking.
   - Sends WhatsApp confirmation requests to the Top 3 ranked substitutes.
3. Coordinator dashboard opens the standalone substitute portal at ``/whatsapp``
   from each ranked candidate (phone-sized window). The portal is not launched
   from the coordinator header.
4. Surfaces coordinator decision cards (Approve / Reject) whenever a substitute
   submits a partial-availability offer (late arrival / early leave).
"""

import datetime
import html as _html
import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Dict, List, Optional

from source.data_store import (
    DEFAULT_GARDEN_HOURS,
    LiveDataStore,
    get_default_store,
    set_default_store,
)
from source.models import ScoringWeights
from source.outreach_manager import (
    approve_partial_offer_by_coordinator,
    dispatch_absence_pipeline,
    process_candidate_whatsapp_reply,
    reject_partial_offer_by_coordinator,
)

SUBSTITUTE_PORTAL_PATH = "/whatsapp"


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
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=Assistant:wght@400;600;700&family=Gveret+Levin&display=swap" rel="stylesheet" />
<style>
  :root {
    --primary: #149A83;
    --primary-dark: #0F7F6C;
    --primary-soft: #E6F7F4;
    --cta: #F47852;
    --cta-hover: #E5643D;
    --cta-soft: #FFF1EC;
    --sky: #2FAEE5;
    --sky-soft: #EAF6FD;
    --violet: #9A7BE8;
    --violet-soft: #F3EEFC;
    --amber: #F6B74C;
    --amber-soft: #FEF7E8;
    --text: #1B2733;
    --text-soft: #4A5B6C;
    --muted: #7B8A99;
    --surface: #FFFFFF;
    --surface-glass: rgba(255, 255, 255, 0.86);
    --hairline: rgba(27, 39, 51, 0.07);
    --shadow-sm: 0 4px 18px rgba(27, 39, 51, 0.045);
    --shadow-md: 0 10px 30px rgba(27, 39, 51, 0.07);
    --shadow-lg: 0 22px 54px rgba(27, 39, 51, 0.14);
    --radius-card: 18px;
    --radius-pill: 999px;
    --sidebar-w: 232px;
  }

  * { box-sizing: border-box; }
  html, body {
    margin: 0;
    padding: 0;
    min-height: 100vh;
    font-family: 'Assistant', system-ui, -apple-system, sans-serif;
    color: var(--text);
    background:
      radial-gradient(circle at 88% 8%, rgba(20, 154, 131, 0.10), transparent 34%),
      radial-gradient(circle at 12% 14%, rgba(47, 174, 229, 0.11), transparent 36%),
      radial-gradient(circle at 82% 88%, rgba(244, 120, 82, 0.09), transparent 38%),
      radial-gradient(circle at 18% 82%, rgba(154, 123, 232, 0.10), transparent 38%),
      linear-gradient(135deg, #F6FCFA 0%, #F4F9FE 36%, #FFF8F4 72%, #F8F5FE 100%);
    background-attachment: fixed;
  }

  button, input, select, textarea {
    font-family: 'Assistant', system-ui, -apple-system, sans-serif;
  }

  .app-shell {
    display: flex;
    min-height: 100vh;
    width: 100%;
  }

  /* ================= Sidebar (Right, RTL) ================= */
  .sidebar {
    width: var(--sidebar-w);
    flex-shrink: 0;
    position: sticky;
    top: 0;
    height: 100vh;
    display: flex;
    flex-direction: column;
    padding: 22px 16px 18px;
    background: rgba(255, 255, 255, 0.78);
    backdrop-filter: blur(14px);
    -webkit-backdrop-filter: blur(14px);
    border-left: 1px solid var(--hairline);
    z-index: 30;
  }

  .brand-lockup {
    display: flex;
    align-items: center;
    gap: 11px;
    padding: 4px 8px 20px;
    margin-bottom: 10px;
    border-bottom: 1px solid var(--hairline);
  }
  .brand-icon {
    width: 38px;
    height: 38px;
    flex-shrink: 0;
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .brand-wordmark {
    font-family: 'Gveret Levin', cursive;
    font-size: 27px;
    font-weight: 400;
    line-height: 1;
    color: var(--primary);
    letter-spacing: 0.2px;
  }
  .brand-sub {
    font-size: 11.5px;
    color: var(--muted);
    margin-top: 3px;
    font-weight: 600;
  }

  .sidebar-nav {
    display: flex;
    flex-direction: column;
    gap: 6px;
    flex: 1;
  }
  .nav-item {
    width: 100%;
    border: none;
    background: transparent;
    color: var(--text-soft);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 11px 14px;
    border-radius: 14px;
    font-size: 14.5px;
    font-weight: 600;
    cursor: pointer;
    transition: background 0.16s ease, color 0.16s ease, transform 0.12s ease, box-shadow 0.16s ease;
    text-align: right;
  }
  .nav-item:hover {
    background: rgba(20, 154, 131, 0.08);
    color: var(--primary-dark);
  }
  .nav-item.active {
    background: linear-gradient(135deg, #149A83 0%, #1CB39A 100%);
    color: #FFFFFF;
    box-shadow: 0 8px 20px rgba(20, 154, 131, 0.24);
  }
  .nav-item-main {
    display: inline-flex;
    align-items: center;
    gap: 10px;
  }
  .nav-item svg {
    width: 18px;
    height: 18px;
    flex-shrink: 0;
  }
  .nav-count {
    font-size: 11.5px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: var(--radius-pill);
    background: rgba(27, 39, 51, 0.06);
    color: var(--text-soft);
    min-width: 24px;
    text-align: center;
  }
  .nav-item.active .nav-count {
    background: rgba(255, 255, 255, 0.24);
    color: #FFFFFF;
  }

  .ai-status-pill {
    margin-top: auto;
    display: flex;
    align-items: center;
    gap: 9px;
    padding: 10px 13px;
    border-radius: var(--radius-pill);
    background: linear-gradient(135deg, rgba(20, 154, 131, 0.10), rgba(47, 174, 229, 0.09));
    border: 1px solid rgba(20, 154, 131, 0.18);
    font-size: 12.5px;
    font-weight: 700;
    color: var(--primary-dark);
  }
  .glow-dot {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    background: #14B899;
    box-shadow: 0 0 0 4px rgba(20, 184, 153, 0.22), 0 0 12px rgba(20, 184, 153, 0.55);
    flex-shrink: 0;
    animation: pulseGlow 2.4s ease-in-out infinite;
  }
  .glow-dot.offline {
    background: var(--cta);
    box-shadow: 0 0 0 4px rgba(244, 120, 82, 0.22);
    animation: none;
  }
  @keyframes pulseGlow {
    0%, 100% { box-shadow: 0 0 0 3px rgba(20, 184, 153, 0.20), 0 0 8px rgba(20, 184, 153, 0.45); }
    50% { box-shadow: 0 0 0 6px rgba(20, 184, 153, 0.12), 0 0 14px rgba(20, 184, 153, 0.65); }
  }

  /* ================= Main Workspace ================= */
  .workspace {
    flex: 1;
    min-width: 0;
    display: flex;
    flex-direction: column;
    padding: 18px 26px 38px;
    max-width: 1280px;
    margin: 0 auto;
    width: 100%;
  }

  /* ================= Top Header Bar ================= */
  .topbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    padding: 11px 16px;
    margin-bottom: 22px;
    background: var(--surface-glass);
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
    border: 1px solid var(--hairline);
    border-radius: 20px;
    box-shadow: var(--shadow-sm);
    position: sticky;
    top: 12px;
    z-index: 25;
  }

  .search-wrap {
    flex: 1;
    max-width: 400px;
    position: relative;
    display: flex;
    align-items: center;
  }
  .search-wrap svg {
    position: absolute;
    right: 14px;
    width: 17px;
    height: 17px;
    color: var(--muted);
    pointer-events: none;
  }
  .search-input {
    width: 100%;
    padding: 10px 42px 10px 36px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--hairline);
    background: #F6F9FB;
    color: var(--text);
    font-size: 14px;
    transition: border-color 0.15s ease, background 0.15s ease, box-shadow 0.15s ease;
    outline: none;
  }
  .search-input:focus {
    background: #FFFFFF;
    border-color: rgba(20, 154, 131, 0.45);
    box-shadow: 0 0 0 4px rgba(20, 154, 131, 0.10);
  }
  .search-clear {
    position: absolute;
    left: 10px;
    border: none;
    background: transparent;
    color: var(--muted);
    cursor: pointer;
    font-size: 16px;
    line-height: 1;
    padding: 4px;
    display: none;
  }
  .search-clear.visible { display: inline-flex; }

  .topbar-right {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-shrink: 0;
  }

  .sync-badge {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    padding: 7px 12px;
    border-radius: var(--radius-pill);
    background: var(--primary-soft);
    border: 1px solid rgba(20, 154, 131, 0.16);
    color: var(--primary-dark);
    font-size: 12.5px;
    font-weight: 700;
    white-space: nowrap;
  }
  .sync-badge.offline {
    background: var(--cta-soft);
    border-color: rgba(244, 120, 82, 0.25);
    color: #C24124;
  }
  .sync-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--primary);
  }
  .sync-badge.offline .sync-dot { background: var(--cta); }

  /* Bell & Popover */
  .notif-wrap {
    position: relative;
  }
  .icon-btn {
    width: 40px;
    height: 40px;
    border-radius: 50%;
    border: 1px solid var(--hairline);
    background: #FFFFFF;
    color: var(--text-soft);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    position: relative;
    transition: background 0.15s ease, color 0.15s ease, transform 0.12s ease;
  }
  .icon-btn:hover {
    background: #F4F8FA;
    color: var(--primary);
    transform: translateY(-1px);
  }
  .icon-btn svg { width: 19px; height: 19px; }
  .notif-badge {
    position: absolute;
    top: -3px;
    left: -3px;
    min-width: 19px;
    height: 19px;
    padding: 0 5px;
    border-radius: var(--radius-pill);
    background: var(--cta);
    color: #FFFFFF;
    font-size: 11px;
    font-weight: 700;
    display: none;
    align-items: center;
    justify-content: center;
    border: 2px solid #FFFFFF;
  }
  .notif-badge.visible { display: inline-flex; }

  .notif-popover {
    position: absolute;
    top: 48px;
    left: 0;
    width: 340px;
    max-width: calc(100vw - 32px);
    background: #FFFFFF;
    border: 1px solid var(--hairline);
    border-radius: 18px;
    box-shadow: var(--shadow-lg);
    padding: 14px;
    display: none;
    z-index: 60;
  }
  .notif-popover.open { display: block; }
  .notif-pop-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding-bottom: 10px;
    margin-bottom: 8px;
    border-bottom: 1px solid var(--hairline);
  }
  .notif-pop-head h3 {
    margin: 0;
    font-size: 14.5px;
    font-weight: 700;
    color: var(--text);
  }
  .notif-pop-list {
    max-height: 290px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .notif-item {
    padding: 10px 12px;
    border-radius: 12px;
    background: #F8FAFC;
    border: 1px solid var(--hairline);
    font-size: 13px;
    line-height: 1.45;
  }
  .notif-item.unread {
    background: var(--primary-soft);
    border-color: rgba(20, 154, 131, 0.22);
  }
  .notif-item-title {
    font-weight: 700;
    color: var(--text);
    display: flex;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 3px;
  }
  .notif-item-time {
    font-size: 11px;
    color: var(--muted);
    font-weight: 600;
    white-space: nowrap;
  }
  .notif-empty {
    text-align: center;
    color: var(--muted);
    font-size: 13px;
    padding: 20px 10px;
  }

  .coord-avatar {
    width: 38px;
    height: 38px;
    border-radius: 50%;
    background: linear-gradient(135deg, #9A7BE8 0%, #2FAEE5 100%);
    color: #FFFFFF;
    font-size: 13px;
    font-weight: 700;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    box-shadow: 0 4px 12px rgba(154, 123, 232, 0.25);
  }

  .btn-report {
    background: linear-gradient(135deg, #F47852 0%, #F78D68 100%);
    color: #FFFFFF;
    border: none;
    padding: 10px 18px;
    border-radius: var(--radius-pill);
    font-size: 14px;
    font-weight: 700;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 7px;
    box-shadow: 0 8px 20px rgba(244, 120, 82, 0.30);
    transition: transform 0.12s ease, box-shadow 0.15s ease, filter 0.15s ease;
    white-space: nowrap;
  }
  .btn-report:hover {
    transform: translateY(-1px);
    box-shadow: 0 11px 24px rgba(244, 120, 82, 0.36);
    filter: brightness(1.02);
  }

  /* ================= Page Title Row ================= */
  .page-intro {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: 12px;
    margin-bottom: 18px;
    flex-wrap: wrap;
  }
  .page-intro h1 {
    margin: 0;
    font-size: 23px;
    font-weight: 700;
    letter-spacing: -0.2px;
    color: var(--text);
  }
  .page-intro p {
    margin: 3px 0 0;
    font-size: 13.5px;
    color: var(--muted);
  }

  /* ================= 4-Card KPI Bento Row ================= */
  .kpi-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 16px;
    margin-bottom: 22px;
  }
  .kpi-card {
    position: relative;
    overflow: hidden;
    border-radius: var(--radius-card);
    padding: 18px 18px 16px;
    border: 1px solid var(--hairline);
    box-shadow: var(--shadow-sm);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    transition: transform 0.15s ease, box-shadow 0.15s ease;
  }
  .kpi-card:hover {
    transform: translateY(-2px);
    box-shadow: var(--shadow-md);
  }
  .kpi-card::before {
    content: '';
    position: absolute;
    top: 0;
    right: 0;
    left: 0;
    height: 4px;
    border-radius: var(--radius-card) var(--radius-card) 0 0;
  }
  .kpi-coral {
    background: linear-gradient(155deg, #FFFFFF 45%, #FFF3EE 100%);
  }
  .kpi-coral::before { background: var(--cta); }
  .kpi-sky {
    background: linear-gradient(155deg, #FFFFFF 45%, #EEF8FE 100%);
  }
  .kpi-sky::before { background: var(--sky); }
  .kpi-teal {
    background: linear-gradient(155deg, #FFFFFF 45%, #ECFAF7 100%);
  }
  .kpi-teal::before { background: var(--primary); }
  .kpi-violet {
    background: linear-gradient(155deg, #FFFFFF 45%, #F5F1FE 100%);
  }
  .kpi-violet::before { background: var(--violet); }

  .kpi-meta { min-width: 0; }
  .kpi-label {
    font-size: 13.5px;
    font-weight: 700;
    color: var(--text-soft);
    margin-bottom: 5px;
  }
  .kpi-value {
    font-size: 31px;
    font-weight: 700;
    line-height: 1.05;
    color: var(--text);
    font-variant-numeric: tabular-nums;
  }
  .kpi-sub {
    font-size: 11.5px;
    color: var(--muted);
    margin-top: 5px;
    font-weight: 600;
  }
  .kpi-icon {
    width: 46px;
    height: 46px;
    border-radius: 50%;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }
  .kpi-icon svg { width: 22px; height: 22px; }
  .kpi-coral .kpi-icon { background: var(--cta-soft); color: var(--cta); }
  .kpi-sky .kpi-icon { background: var(--sky-soft); color: var(--sky); }
  .kpi-teal .kpi-icon { background: var(--primary-soft); color: var(--primary); }
  .kpi-violet .kpi-icon { background: var(--violet-soft); color: var(--violet); }

  /* ================= Asymmetric Two-Column Bento Grid ================= */
  .bento-main {
    display: grid;
    grid-template-columns: minmax(0, 1.85fr) minmax(290px, 1fr);
    gap: 20px;
    align-items: start;
  }
  .bento-side {
    display: flex;
    flex-direction: column;
    gap: 18px;
  }

  .panel-card {
    background: var(--surface);
    border: 1px solid var(--hairline);
    border-radius: var(--radius-card);
    padding: 18px 20px;
    box-shadow: var(--shadow-sm);
  }
  .panel-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 14px;
  }
  .panel-head h2 {
    margin: 0;
    font-size: 16.5px;
    font-weight: 700;
    color: var(--text);
  }
  .panel-head .panel-sub {
    font-size: 12px;
    color: var(--muted);
    font-weight: 600;
  }

  /* ================= Absence Request Cards ================= */
  .calls-list {
    display: flex;
    flex-direction: column;
    gap: 18px;
  }
  .call-card {
    background: var(--surface);
    border: 1px solid var(--hairline);
    border-radius: 20px;
    padding: 20px 22px;
    box-shadow: var(--shadow-sm);
    transition: box-shadow 0.16s ease;
  }
  .call-card:hover {
    box-shadow: var(--shadow-md);
  }
  .call-top {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 14px;
    flex-wrap: wrap;
    margin-bottom: 12px;
  }
  .call-title-row {
    display: flex;
    align-items: center;
    gap: 9px;
    flex-wrap: wrap;
    margin-bottom: 8px;
  }
  .call-title-row h3 {
    margin: 0;
    font-size: 19px;
    font-weight: 700;
    color: var(--text);
  }
  .ticket-pill {
    font-size: 11.5px;
    font-weight: 700;
    color: var(--text-soft);
    background: #F1F5F8;
    border: 1px solid var(--hairline);
    padding: 3px 10px;
    border-radius: var(--radius-pill);
  }
  .call-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 7px;
    align-items: center;
  }
  .meta-pill {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 12.5px;
    font-weight: 600;
    color: var(--text-soft);
    background: #F7F9FB;
    border: 1px solid var(--hairline);
    padding: 4px 10px;
    border-radius: var(--radius-pill);
  }
  .req-pill {
    font-size: 12px;
    font-weight: 600;
    padding: 4px 10px;
    border-radius: var(--radius-pill);
    background: var(--violet-soft);
    color: #5D3FD3;
  }
  .call-note {
    margin-top: 9px;
    font-size: 12.5px;
    color: var(--text-soft);
    background: #FAFBFD;
    border-radius: 10px;
    padding: 7px 11px;
    border: 1px solid var(--hairline);
  }

  .status-pill {
    padding: 6px 13px;
    border-radius: var(--radius-pill);
    font-size: 12.5px;
    font-weight: 700;
    display: inline-flex;
    align-items: center;
    gap: 6px;
    white-space: nowrap;
  }
  .status-OPEN { background: var(--sky-soft); color: #1678A8; }
  .status-IN_PROGRESS { background: var(--amber-soft); color: #9C6509; }
  .status-FILLED { background: var(--primary-soft); color: var(--primary-dark); }

  .assigned-banner {
    margin: 10px 0 12px;
    padding: 10px 14px;
    background: linear-gradient(90deg, #E8F8F4 0%, #F2FCF9 100%);
    border: 1px solid rgba(20, 154, 131, 0.22);
    border-radius: 13px;
    color: var(--primary-dark);
    font-size: 13.5px;
    font-weight: 700;
    display: flex;
    align-items: center;
    gap: 8px;
  }

  .ai-hint-banner {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 10px 14px;
    margin: 10px 0 14px;
    border-radius: 14px;
    background: linear-gradient(135deg, #EEFBF7 0%, #F4F0FD 100%);
    border: 1px solid rgba(154, 123, 232, 0.16);
    font-size: 13px;
    color: var(--text-soft);
    line-height: 1.45;
  }
  .ai-hint-icon {
    width: 28px;
    height: 28px;
    border-radius: 50%;
    background: #FFFFFF;
    color: var(--violet);
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    box-shadow: 0 2px 8px rgba(154, 123, 232, 0.18);
  }
  .ai-hint-icon svg { width: 15px; height: 15px; }

  /* Ranked Substitute Rows (no dense gridlines) */
  .rank-list {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .rank-row {
    display: grid;
    grid-template-columns: minmax(0, 1.35fr) minmax(150px, 1.1fr) auto auto;
    align-items: center;
    gap: 14px;
    padding: 12px 14px;
    border-radius: 15px;
    background: #FAFBFD;
    border: 1px solid var(--hairline);
    transition: background 0.14s ease, border-color 0.14s ease;
  }
  .rank-row:hover {
    background: #F4FAF9;
    border-color: rgba(20, 154, 131, 0.18);
  }
  .cand-identity {
    display: flex;
    align-items: center;
    gap: 11px;
    min-width: 0;
  }
  .cand-avatar {
    width: 40px;
    height: 40px;
    border-radius: 50%;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-size: 13.5px;
    font-weight: 700;
    flex-shrink: 0;
    position: relative;
  }
  .cand-rank-dot {
    position: absolute;
    bottom: -2px;
    right: -2px;
    width: 17px;
    height: 17px;
    border-radius: 50%;
    background: #FFFFFF;
    color: var(--text);
    font-size: 10px;
    font-weight: 700;
    display: flex;
    align-items: center;
    justify-content: center;
    border: 1px solid var(--hairline);
  }
  .cand-info { min-width: 0; }
  .cand-name {
    font-size: 14.5px;
    font-weight: 700;
    color: var(--text);
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .cand-phone {
    font-size: 12px;
    color: var(--muted);
    margin-top: 1px;
  }
  .cand-tags {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
    margin-top: 5px;
  }
  .mini-pill {
    font-size: 11px;
    font-weight: 600;
    padding: 2px 7px;
    border-radius: var(--radius-pill);
    background: #FFFFFF;
    border: 1px solid var(--hairline);
    color: var(--text-soft);
  }
  .mini-pill.cert {
    background: #E9F7F4;
    border-color: transparent;
    color: var(--primary-dark);
  }
  .mini-pill.exp {
    background: var(--sky-soft);
    border-color: transparent;
    color: #1678A8;
  }

  .score-box {
    min-width: 0;
  }
  .score-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 12.5px;
    font-weight: 700;
    margin-bottom: 5px;
    color: var(--text);
    gap: 6px;
  }
  .score-top-label {
    display: inline-flex;
    align-items: center;
    gap: 5px;
  }
  .score-info-btn {
    width: 18px;
    height: 18px;
    border-radius: 50%;
    border: 1px solid rgba(27, 39, 51, 0.16);
    background: #FFFFFF;
    color: var(--text-soft);
    font-size: 11px;
    font-weight: 700;
    line-height: 1;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    padding: 0;
    transition: background 0.14s ease, color 0.14s ease, border-color 0.14s ease;
  }
  .score-info-btn:hover, .score-info-btn[aria-expanded="true"] {
    background: var(--sky-soft);
    color: #1678A8;
    border-color: rgba(47, 174, 229, 0.45);
  }
  .score-value.tier-high { color: #0F7F6C; }
  .score-value.tier-mid { color: #1678A8; }
  .score-value.tier-low { color: #9C6509; }
  .score-bar-track {
    width: 100%;
    height: 8px;
    border-radius: var(--radius-pill);
    background: #E8EEF3;
    overflow: hidden;
  }
  .score-bar-fill {
    height: 100%;
    border-radius: var(--radius-pill);
    background: linear-gradient(90deg, #2FAEE5 0%, #149A83 100%);
    transition: width 0.3s ease;
  }
  .score-bar-fill.score-high {
    background: linear-gradient(90deg, #2FAEE5 0%, #149A83 100%);
  }
  .score-bar-fill.score-mid {
    background: linear-gradient(90deg, #74CCF2 0%, #2FAEE5 100%);
  }
  .score-bar-fill.score-low {
    background: linear-gradient(90deg, #F8D186 0%, #F6B74C 100%);
  }
  .score-info-popover {
    position: fixed;
    z-index: 150;
    width: 295px;
    max-width: calc(100vw - 24px);
    background: #FFFFFF;
    border: 1px solid var(--hairline);
    border-radius: 16px;
    box-shadow: var(--shadow-lg);
    padding: 13px 15px;
    font-size: 12.5px;
    color: var(--text-soft);
    display: none;
  }
  .score-info-popover.open { display: block; }
  .score-pop-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 8px;
    padding-bottom: 6px;
    border-bottom: 1px solid var(--hairline);
  }
  .score-pop-head strong {
    font-size: 13.5px;
    color: var(--text);
  }
  .score-pop-list {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 5px;
  }
  .score-pop-list li {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }
  .score-pop-note {
    margin-top: 8px;
    padding-top: 7px;
    border-top: 1px solid var(--hairline);
    font-size: 11.5px;
    color: var(--muted);
    line-height: 1.4;
  }
  .score-breakdown {
    font-size: 11px;
    color: var(--muted);
    margin-top: 5px;
    white-space: nowrap;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 5px;
  }
  .bd-num {
    direction: ltr;
    unicode-bidi: isolate;
    display: inline-block;
    font-weight: 700;
    padding: 0 5px;
    border-radius: 6px;
    font-variant-numeric: tabular-nums;
  }
  .bd-bonus {
    color: #0F7F6C;
    background: #E6F7F4;
  }
  .bd-penalty {
    color: #C24124;
    background: #FFF1EC;
  }
  .ltr-hours {
    direction: ltr;
    unicode-bidi: isolate;
    display: inline-block;
    font-variant-numeric: tabular-nums;
  }

  .row-status-pill {
    font-size: 11.5px;
    font-weight: 700;
    padding: 4px 10px;
    border-radius: var(--radius-pill);
    white-space: nowrap;
  }
  .rs-SENT, .rs-PENDING, .rs-QUESTION_ANSWERED { background: var(--amber-soft); color: #9C6509; }
  .rs-CONFIRMED_ASSIGNED { background: var(--primary-soft); color: var(--primary-dark); }
  .rs-DECLINED { background: #FEECEB; color: #B43B32; }
  .rs-CLOSED_FILLED { background: #EEF2F6; color: #64748B; }
  .rs-PARTIAL_OFFER, .rs-ESCALATED { background: var(--cta-soft); color: #C24124; }
  .rs-NONE { background: #F1F5F8; color: var(--muted); }

  .chat-launch-btn {
    width: 36px;
    height: 36px;
    border-radius: 50%;
    border: none;
    background: var(--primary);
    color: #FFFFFF;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    flex-shrink: 0;
    box-shadow: 0 5px 14px rgba(20, 154, 131, 0.28);
    transition: transform 0.12s ease, background 0.15s ease, border-color 0.15s ease, color 0.15s ease;
  }
  .chat-launch-btn:hover {
    background: var(--primary-dark);
    transform: translateY(-1px) scale(1.04);
  }
  .chat-launch-btn.ranked-only {
    background: #FFFFFF;
    color: #5E7081;
    border: 1.5px solid rgba(27, 39, 51, 0.16);
    box-shadow: none;
  }
  .chat-launch-btn.ranked-only:hover {
    background: var(--primary-soft);
    color: var(--primary-dark);
    border-color: rgba(20, 154, 131, 0.45);
  }
  .chat-launch-btn svg { width: 17px; height: 17px; }

  .rank-expand-btn {
    margin-top: 9px;
    width: 100%;
    border: 1px dashed rgba(20, 154, 131, 0.32);
    background: #F6FBF9;
    color: var(--primary-dark);
    border-radius: 12px;
    padding: 7px 12px;
    font-size: 12.5px;
    font-weight: 700;
    cursor: pointer;
    transition: background 0.14s ease, border-color 0.14s ease;
  }
  .rank-expand-btn:hover {
    background: var(--primary-soft);
    border-color: var(--primary);
  }

  .filter-bar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    margin-bottom: 16px;
  }
  .filter-chip {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    padding: 7px 13px;
    border-radius: var(--radius-pill);
    border: 1px solid var(--hairline);
    background: #FFFFFF;
    color: var(--text-soft);
    font-size: 13px;
    font-weight: 600;
    cursor: pointer;
    box-shadow: 0 2px 8px rgba(27, 39, 51, 0.03);
    transition: background 0.14s ease, color 0.14s ease, border-color 0.14s ease;
  }
  .filter-chip:hover {
    background: var(--primary-soft);
    color: var(--primary-dark);
  }
  .filter-chip.active {
    background: var(--primary);
    color: #FFFFFF;
    border-color: var(--primary);
    font-weight: 700;
    box-shadow: 0 5px 14px rgba(20, 154, 131, 0.22);
  }
  .filter-chip.compact {
    padding: 5px 11px;
    font-size: 12px;
  }
  .filter-count {
    font-size: 11px;
    font-weight: 700;
    padding: 1px 7px;
    border-radius: var(--radius-pill);
    background: rgba(27, 39, 51, 0.07);
    color: var(--text-soft);
    min-width: 20px;
    text-align: center;
  }
  .filter-chip.active .filter-count {
    background: rgba(255, 255, 255, 0.24);
    color: #FFFFFF;
  }
  .roster-filter-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
    margin-bottom: 14px;
    padding: 12px 14px;
    background: rgba(255, 255, 255, 0.85);
    border: 1px solid var(--hairline);
    border-radius: 16px;
  }
  .roster-filter-group {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
  }
  .roster-filter-label {
    font-size: 12px;
    font-weight: 700;
    color: var(--muted);
    margin-left: 3px;
  }

  .cert-pill {
    display: inline-block;
    font-size: 11.5px;
    font-weight: 700;
    padding: 3px 9px;
    border-radius: var(--radius-pill);
    margin: 2px 0 2px 4px;
    white-space: nowrap;
  }
  .cert-fa { background: #E6F7F4; color: #0F7F6C; }
  .cert-spec { background: #F3EEFC; color: #5D3FD3; }
  .cert-early { background: #EAF6FD; color: #1678A8; }
  .cert-other { background: #FEF7E8; color: #9C6509; }

  @keyframes cardFocusPulse {
    0% { box-shadow: 0 0 0 0 rgba(20, 154, 131, 0.42), var(--shadow-md); }
    45% { box-shadow: 0 0 0 6px rgba(20, 154, 131, 0.20), var(--shadow-md); }
    100% { box-shadow: 0 0 0 0 rgba(20, 154, 131, 0), var(--shadow-sm); }
  }
  .call-card.card-pulse {
    animation: cardFocusPulse 1.8s ease-out;
    border-color: rgba(20, 154, 131, 0.55);
  }

  .excluded-note {
    margin-top: 11px;
    font-size: 12px;
    color: var(--muted);
    background: #F8FAFC;
    padding: 8px 12px;
    border-radius: 11px;
    border: 1px solid var(--hairline);
  }

  /* Coordinator Decision Card */
  .decision-card {
    margin-top: 12px;
    padding: 13px 15px;
    background: linear-gradient(135deg, #FFF5F0 0%, #FFF9F2 100%);
    border: 1px solid rgba(244, 120, 82, 0.28);
    border-right: 4px solid var(--cta);
    border-radius: 14px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
  }
  .decision-info {
    font-size: 13px;
    color: #7D331B;
    line-height: 1.5;
  }
  .decision-actions {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
  }
  .btn-approve-partial {
    background: var(--primary);
    color: #FFFFFF;
    border: none;
    padding: 8px 13px;
    border-radius: var(--radius-pill);
    font-size: 12.5px;
    font-weight: 700;
    cursor: pointer;
  }
  .btn-approve-partial:hover { background: var(--primary-dark); }
  .btn-reject-partial {
    background: #FFFFFF;
    color: #B43B32;
    border: 1px solid rgba(180, 59, 50, 0.25);
    padding: 8px 13px;
    border-radius: var(--radius-pill);
    font-size: 12.5px;
    font-weight: 700;
    cursor: pointer;
  }
  .btn-reject-partial:hover { background: #FFF5F5; }

  /* Open Coordinator Escalation Inbox Card */
  .escalation-card {
    margin-top: 12px;
    padding: 14px 16px;
    background: linear-gradient(135deg, #F6FBFA 0%, #FFFFFF 100%);
    border: 1px solid rgba(20, 154, 131, 0.24);
    border-right: 4px solid var(--primary);
    border-radius: 14px;
    display: flex;
    flex-direction: column;
    gap: 9px;
  }
  .escalation-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    flex-wrap: wrap;
  }
  .escalation-head-main {
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }
  .escalation-title {
    font-size: 13.5px;
    font-weight: 700;
    color: var(--primary-dark);
  }
  .escalation-ticket-pill {
    font-size: 11px;
    font-weight: 700;
    direction: ltr;
    unicode-bidi: isolate;
    color: #9C6509;
    background: var(--amber-soft);
    border: 1px solid rgba(246, 183, 76, 0.38);
    padding: 2px 9px;
    border-radius: var(--radius-pill);
  }
  .escalation-question {
    font-size: 13px;
    color: var(--text);
    background: #FFFFFF;
    border: 1px solid var(--hairline);
    border-radius: 10px;
    padding: 8px 11px;
    line-height: 1.45;
  }
  .escalation-question-label {
    font-weight: 700;
    color: var(--text-soft);
    margin-left: 4px;
  }
  .escalation-reply-area {
    width: 100%;
    min-height: 62px;
    resize: vertical;
    direction: rtl;
    padding: 9px 12px;
    border-radius: 11px;
    border: 1px solid rgba(27, 39, 51, 0.14);
    background: #FFFFFF;
    color: var(--text);
    font-size: 13.5px;
    line-height: 1.45;
    outline: none;
    transition: border-color 0.15s ease, box-shadow 0.15s ease;
  }
  .escalation-reply-area:focus {
    border-color: var(--primary);
    box-shadow: 0 0 0 3px rgba(20, 154, 131, 0.12);
  }
  .escalation-preview {
    font-size: 12px;
    color: var(--text-soft);
    background: #F4F9F8;
    border: 1px dashed rgba(20, 154, 131, 0.28);
    border-radius: 9px;
    padding: 7px 10px;
    line-height: 1.42;
    white-space: pre-wrap;
    word-break: break-word;
  }
  .escalation-preview-label {
    font-weight: 700;
    color: var(--primary-dark);
    margin-left: 4px;
  }
  .escalation-actions {
    display: flex;
    align-items: center;
    justify-content: flex-end;
    gap: 8px;
  }
  .btn-send-escalation {
    background: linear-gradient(135deg, #149A83 0%, #17AC93 100%);
    color: #FFFFFF;
    border: none;
    padding: 8px 16px;
    border-radius: var(--radius-pill);
    font-size: 13px;
    font-weight: 700;
    cursor: pointer;
    box-shadow: 0 5px 14px rgba(20, 154, 131, 0.24);
    transition: background 0.15s ease, opacity 0.15s ease, transform 0.12s ease;
  }
  .btn-send-escalation:hover:not(:disabled) {
    background: var(--primary-dark);
    transform: translateY(-1px);
  }
  .btn-send-escalation:disabled {
    opacity: 0.6;
    cursor: not-allowed;
    box-shadow: none;
  }

  /* ================= Live Updates Timeline ================= */
  .timeline {
    display: flex;
    flex-direction: column;
    gap: 0;
    position: relative;
  }
  .timeline-item {
    display: flex;
    gap: 10px;
    padding-bottom: 10px;
    position: relative;
  }
  .timeline-item:last-child { padding-bottom: 0; }
  .timeline-rail {
    display: flex;
    flex-direction: column;
    align-items: center;
    flex-shrink: 0;
    width: 14px;
  }
  .timeline-dot {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    margin-top: 5px;
    flex-shrink: 0;
    box-shadow: 0 0 0 3px rgba(20, 154, 131, 0.12);
  }
  .timeline-dot.teal { background: var(--primary); box-shadow: 0 0 0 4px rgba(20, 154, 131, 0.14); }
  .timeline-dot.sky { background: var(--sky); box-shadow: 0 0 0 4px rgba(47, 174, 229, 0.14); }
  .timeline-dot.coral { background: var(--cta); box-shadow: 0 0 0 4px rgba(244, 120, 82, 0.14); }
  .timeline-dot.violet { background: var(--violet); box-shadow: 0 0 0 4px rgba(154, 123, 232, 0.14); }
  .timeline-dot.amber { background: var(--amber); box-shadow: 0 0 0 4px rgba(246, 183, 76, 0.18); }
  .timeline-line {
    width: 2px;
    flex: 1;
    background: #E9EEF3;
    margin-top: 5px;
  }
  .timeline-item:last-child .timeline-line { display: none; }
  .timeline-body {
    min-width: 0;
    flex: 1;
  }
  .timeline-title {
    font-size: 12.5px;
    font-weight: 600;
    color: var(--text);
    line-height: 1.35;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .timeline-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    min-width: 0;
  }
  .timeline-time {
    font-size: 11px;
    color: var(--muted);
    font-weight: 600;
    white-space: nowrap;
    flex-shrink: 0;
    direction: ltr;
    unicode-bidi: isolate;
  }
  .timeline-toggle-btn {
    margin-top: 10px;
    width: 100%;
    border: 1px solid var(--hairline);
    background: #F7F9FB;
    color: var(--text-soft);
    border-radius: var(--radius-pill);
    padding: 5px 10px;
    font-size: 12px;
    font-weight: 700;
    cursor: pointer;
    transition: background 0.14s ease, color 0.14s ease;
  }
  .timeline-toggle-btn:hover {
    background: var(--primary-soft);
    color: var(--primary-dark);
  }
  .setting-actions {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
    margin-top: 12px;
    padding-top: 12px;
    border-top: 1px solid var(--hairline);
  }
  .popup-test-status {
    font-size: 12.5px;
    font-weight: 600;
    color: var(--muted);
  }
  .popup-test-status.ok { color: var(--primary-dark); }
  .popup-test-status.blocked { color: #C24124; }
  .popup-fallback-banner {
    display: none;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 10px;
    padding: 12px 16px;
    margin-bottom: 18px;
    border-radius: 16px;
    background: linear-gradient(135deg, #FFF5F0 0%, #FEF7E8 100%);
    border: 1px solid rgba(244, 120, 82, 0.30);
    border-right: 4px solid var(--cta);
    box-shadow: var(--shadow-sm);
    font-size: 13px;
    color: #7D331B;
  }
  .popup-fallback-banner.visible { display: flex; }
  .popup-fallback-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 7px;
  }
  .btn-open-chat-fallback {
    background: var(--primary);
    color: #FFFFFF;
    border: none;
    padding: 6px 12px;
    border-radius: var(--radius-pill);
    font-size: 12px;
    font-weight: 700;
    cursor: pointer;
    white-space: nowrap;
  }
  .btn-open-chat-fallback:hover { background: var(--primary-dark); }

  /* ================= Weekly Coverage Bar Chart ================= */
  .coverage-chart {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: 12px;
    height: 170px;
    padding: 18px 8px 4px;
    direction: rtl;
  }
  .cov-col {
    flex: 1;
    display: flex;
    flex-direction: column;
    align-items: center;
    height: 100%;
    justify-content: flex-end;
    gap: 7px;
    cursor: pointer;
    padding: 4px 2px;
    border-radius: 12px;
    transition: background 0.15s ease, transform 0.12s ease;
  }
  .cov-col:hover, .cov-col:focus-visible {
    background: rgba(20, 154, 131, 0.08);
    transform: translateY(-2px);
    outline: none;
  }
  .cov-val {
    font-size: 12.5px;
    font-weight: 700;
    color: var(--text);
  }
  .cov-track {
    width: 100%;
    max-width: 38px;
    flex: 1;
    background: #F0F4F8;
    border-radius: 12px;
    display: flex;
    align-items: flex-end;
    overflow: hidden;
  }
  .cov-bar {
    width: 100%;
    border-radius: 12px;
    background: linear-gradient(180deg, #149A83 0%, #3FC1AB 100%);
    transition: height 0.35s ease;
    min-height: 4px;
  }
  .cov-bar.low {
    background: linear-gradient(180deg, #F47852 0%, #F9A287 100%);
  }
  .cov-bar.mid {
    background: linear-gradient(180deg, #2FAEE5 0%, #73CCF1 100%);
  }
  .cov-day {
    font-size: 13px;
    font-weight: 700;
    color: var(--text-soft);
  }
  .cov-pct {
    font-size: 11px;
    color: var(--muted);
    margin-top: -5px;
  }
  .cov-caption {
    margin-top: 12px;
    padding-top: 10px;
    border-top: 1px solid var(--hairline);
    font-size: 12px;
    color: var(--muted);
    text-align: center;
  }

  /* ================= Roster Table (Substitutes View) ================= */
  .roster-card {
    background: var(--surface);
    border: 1px solid var(--hairline);
    border-radius: var(--radius-card);
    padding: 16px 18px;
    box-shadow: var(--shadow-sm);
    overflow-x: auto;
  }
  .roster-table {
    width: 100%;
    border-collapse: separate;
    border-spacing: 0 8px;
    font-size: 13.5px;
  }
  .roster-table th {
    padding: 6px 10px;
    text-align: right;
    color: var(--muted);
    font-size: 12px;
    font-weight: 700;
  }
  .roster-table tbody tr {
    background: #FAFBFD;
  }
  .roster-table tbody td {
    padding: 11px 10px;
    border-top: 1px solid var(--hairline);
    border-bottom: 1px solid var(--hairline);
  }
  .roster-table tbody td:first-child {
    border-right: 1px solid var(--hairline);
    border-radius: 0 13px 13px 0;
  }
  .roster-table tbody td:last-child {
    border-left: 1px solid var(--hairline);
    border-radius: 13px 0 0 13px;
  }
  .day-cell { text-align: center !important; }
  .day-cell input[type="checkbox"] {
    width: 17px;
    height: 17px;
    accent-color: var(--primary);
    cursor: pointer;
  }
  .btn-save-row {
    background: #EEF2F6;
    color: #8492A0;
    border: 1px solid var(--hairline);
    padding: 6px 13px;
    border-radius: var(--radius-pill);
    font-size: 12.5px;
    font-weight: 700;
    cursor: not-allowed;
    transition: background 0.15s ease, color 0.15s ease, box-shadow 0.15s ease;
  }
  .btn-save-row.is-dirty {
    background: var(--primary);
    color: #FFFFFF;
    border-color: var(--primary);
    cursor: pointer;
    box-shadow: 0 4px 12px rgba(20, 154, 131, 0.25);
  }
  .btn-save-row.is-dirty:hover { background: var(--primary-dark); }

  /* ================= Weekly Calendar View ================= */
  .cal-legend {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 14px;
    margin-bottom: 14px;
    padding: 9px 14px;
    background: rgba(255, 255, 255, 0.85);
    border: 1px solid var(--hairline);
    border-radius: var(--radius-pill);
    font-size: 12.5px;
    font-weight: 600;
    color: var(--text-soft);
    width: fit-content;
  }
  .cal-legend-item {
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }
  .legend-dot {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    display: inline-block;
  }
  .legend-dot.prog { background: var(--amber); }
  .legend-dot.decision { background: var(--cta); }
  .legend-dot.filled { background: var(--primary); }
  .legend-dot.today { background: var(--sky); }

  .calendar-grid {
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 14px;
    direction: rtl;
  }
  .cal-col {
    background: var(--surface);
    border: 1px solid var(--hairline);
    border-radius: var(--radius-card);
    padding: 14px;
    box-shadow: var(--shadow-sm);
    min-height: 290px;
    display: flex;
    flex-direction: column;
    gap: 10px;
    transition: border-color 0.16s ease, box-shadow 0.16s ease, opacity 0.16s ease, background 0.16s ease;
  }
  .cal-col.is-today {
    border-color: rgba(47, 174, 229, 0.50);
    box-shadow: 0 8px 24px rgba(47, 174, 229, 0.12);
    background: linear-gradient(180deg, #F5FBFF 0%, #FFFFFF 36%);
  }
  .cal-col.is-sub-match {
    border-color: rgba(20, 154, 131, 0.55);
    box-shadow: 0 0 0 3px rgba(20, 154, 131, 0.14), var(--shadow-sm);
    background: linear-gradient(180deg, #F0FAF7 0%, #FFFFFF 42%);
  }
  .cal-col.is-sub-dim {
    opacity: 0.48;
  }
  .cal-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
    padding-bottom: 10px;
    border-bottom: 1px solid var(--hairline);
  }
  .cal-head-title {
    display: flex;
    align-items: center;
    gap: 6px;
    min-width: 0;
  }
  .cal-head h3 {
    margin: 0;
    font-size: 14.5px;
    font-weight: 700;
    color: var(--text);
  }
  .cal-head-actions {
    display: flex;
    align-items: center;
    gap: 5px;
    flex-shrink: 0;
  }
  .today-pill {
    font-size: 10.5px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: var(--radius-pill);
    background: var(--sky-soft);
    color: #1678A8;
  }
  .cal-add-btn {
    width: 24px;
    height: 24px;
    border-radius: 50%;
    border: 1px solid var(--hairline);
    background: #FFFFFF;
    color: var(--cta);
    font-size: 16px;
    font-weight: 700;
    line-height: 1;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    padding: 0;
    transition: background 0.14s ease, color 0.14s ease;
  }
  .cal-add-btn:hover {
    background: var(--cta);
    color: #FFFFFF;
    border-color: var(--cta);
  }
  .cal-avail-pill {
    font-size: 11px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: var(--radius-pill);
    background: var(--primary-soft);
    color: var(--primary-dark);
  }
  .cal-section-lbl {
    font-size: 11px;
    font-weight: 700;
    color: var(--muted);
    margin-bottom: 4px;
  }
  .cal-shift-card {
    width: 100%;
    text-align: right;
    padding: 9px 10px;
    border-radius: 12px;
    background: #F7F9FB;
    border: 1px solid var(--hairline);
    font-size: 12px;
    line-height: 1.45;
    cursor: pointer;
    color: var(--text);
    transition: transform 0.12s ease, box-shadow 0.14s ease, border-color 0.14s ease;
  }
  .cal-shift-card:hover {
    transform: translateY(-1px);
    box-shadow: 0 5px 14px rgba(27, 39, 51, 0.08);
    border-color: rgba(20, 154, 131, 0.35);
  }
  .cal-shift-card.filled { background: var(--primary-soft); border-color: rgba(20, 154, 131, 0.22); }
  .cal-shift-card.prog { background: var(--amber-soft); border-color: rgba(246, 183, 76, 0.30); }
  .cal-shift-card.decision { background: var(--cta-soft); border-color: rgba(244, 120, 82, 0.34); }
  .cal-shift-card.is-today-shift {
    box-shadow: inset -3px 0 0 var(--sky);
  }
  .cal-sub-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
  }
  .cal-sub-chip {
    border: 1px solid transparent;
    font-size: 11.5px;
    font-weight: 600;
    padding: 3px 8px;
    border-radius: var(--radius-pill);
    background: #F2F6FA;
    color: var(--text-soft);
    cursor: pointer;
    transition: background 0.14s ease, color 0.14s ease, border-color 0.14s ease;
  }
  .cal-sub-chip:hover {
    background: var(--primary-soft);
    color: var(--primary-dark);
  }
  .cal-sub-chip.is-selected {
    background: var(--primary);
    color: #FFFFFF;
    border-color: var(--primary);
    font-weight: 700;
  }

  /* ================= Settings View ================= */
  .settings-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 18px;
  }
  .setting-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
  }
  .setting-title {
    font-size: 15px;
    font-weight: 700;
    color: var(--text);
    margin-bottom: 3px;
  }
  .setting-desc {
    font-size: 12.5px;
    color: var(--muted);
    line-height: 1.45;
  }
  .mode-select {
    border: 1px solid var(--hairline);
    background: #F6F9FB;
    color: var(--text);
    border-radius: var(--radius-pill);
    padding: 8px 14px;
    font-size: 13px;
    font-weight: 700;
    cursor: pointer;
  }
  .switch {
    position: relative;
    display: inline-block;
    width: 46px;
    height: 26px;
    flex-shrink: 0;
  }
  .switch input { opacity: 0; width: 0; height: 0; }
  .switch-slider {
    position: absolute;
    inset: 0;
    cursor: pointer;
    background: #D7E0E8;
    border-radius: var(--radius-pill);
    transition: 0.2s;
  }
  .switch-slider::before {
    content: '';
    position: absolute;
    height: 20px;
    width: 20px;
    right: 3px;
    bottom: 3px;
    background: #FFFFFF;
    border-radius: 50%;
    transition: 0.2s;
    box-shadow: 0 2px 6px rgba(0, 0, 0, 0.14);
  }
  .switch input:checked + .switch-slider { background: var(--primary); }
  .switch input:checked + .switch-slider::before { transform: translateX(-20px); }

  /* ================= Generic Helpers ================= */
  .btn-ghost {
    background: #FFFFFF;
    border: 1px solid var(--hairline);
    color: var(--text-soft);
    padding: 6px 12px;
    border-radius: var(--radius-pill);
    font-size: 12px;
    font-weight: 700;
    cursor: pointer;
    transition: background 0.14s ease;
  }
  .btn-ghost:hover { background: #F4F7FA; color: var(--text); }

  .empty-state {
    background: var(--surface);
    border: 2px dashed rgba(27, 39, 51, 0.12);
    border-radius: 20px;
    padding: 46px 22px;
    text-align: center;
    color: var(--muted);
  }

  /* ================= Modal ================= */
  .modal-backdrop {
    position: fixed;
    inset: 0;
    background: rgba(27, 39, 51, 0.40);
    backdrop-filter: blur(4px);
    -webkit-backdrop-filter: blur(4px);
    display: none;
    align-items: center;
    justify-content: center;
    padding: 16px;
    z-index: 100;
  }
  .modal-backdrop.open { display: flex; }
  .modal-card {
    background: #FFFFFF;
    width: 100%;
    max-width: 560px;
    border-radius: 22px;
    padding: 24px 26px;
    box-shadow: var(--shadow-lg);
    border: 1px solid var(--hairline);
    max-height: 92vh;
    overflow-y: auto;
  }
  .modal-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 16px;
    border-bottom: 1px solid var(--hairline);
    padding-bottom: 12px;
  }
  .modal-top h2 { margin: 0; font-size: 19px; font-weight: 700; color: var(--text); }
  .close-x {
    width: 32px;
    height: 32px;
    border-radius: 50%;
    background: #F4F7FA;
    border: none;
    font-size: 20px;
    cursor: pointer;
    color: var(--text-soft);
    display: inline-flex;
    align-items: center;
    justify-content: center;
  }
  .close-x:hover { background: #E9EFF4; }
  .field { margin-bottom: 13px; }
  .field label {
    display: block;
    font-size: 13px;
    font-weight: 700;
    color: var(--text-soft);
    margin-bottom: 5px;
  }
  .field input, .field select, .field textarea {
    width: 100%;
    padding: 10px 13px;
    border: 1px solid rgba(27, 39, 51, 0.14);
    border-radius: 12px;
    font-size: 14px;
    background: #FAFBFD;
    color: var(--text);
    outline: none;
  }
  .field input:focus, .field select:focus, .field textarea:focus {
    background: #FFFFFF;
    border-color: var(--primary);
    box-shadow: 0 0 0 3px rgba(20, 154, 131, 0.12);
  }
  .row-2 {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
  }
  .garden-card-preview {
    background: var(--primary-soft);
    border: 1px solid rgba(20, 154, 131, 0.22);
    border-radius: 12px;
    padding: 10px 13px;
    font-size: 12.5px;
    color: var(--primary-dark);
    margin-bottom: 13px;
    line-height: 1.5;
  }
  .day-avail-preview {
    background: var(--sky-soft);
    border: 1px solid rgba(47, 174, 229, 0.22);
    border-radius: 12px;
    padding: 10px 13px;
    font-size: 12.5px;
    color: #165B7D;
    margin-bottom: 13px;
    line-height: 1.5;
  }
  .checks {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    background: #F7F9FB;
    border: 1px solid var(--hairline);
    border-radius: 12px;
    padding: 10px 12px;
  }
  .checks label {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    margin: 0;
    font-weight: 600;
    cursor: pointer;
  }
  .checks input { width: auto; accent-color: var(--primary); }
  .modal-actions {
    display: flex;
    justify-content: flex-end;
    gap: 10px;
    margin-top: 18px;
  }
  .btn-submit {
    background: linear-gradient(135deg, #F47852 0%, #F78D68 100%);
    color: #FFFFFF;
    border: none;
    padding: 10px 20px;
    border-radius: var(--radius-pill);
    font-size: 14.5px;
    font-weight: 700;
    cursor: pointer;
    box-shadow: 0 6px 16px rgba(244, 120, 82, 0.28);
  }
  .btn-submit:disabled { opacity: 0.6; cursor: wait; }

  .toast {
    position: fixed;
    bottom: 22px;
    left: 22px;
    background: #1B2733;
    color: #FFFFFF;
    padding: 12px 18px;
    border-radius: 14px;
    font-size: 13.5px;
    font-weight: 600;
    box-shadow: var(--shadow-lg);
    display: none;
    z-index: 120;
  }

  /* ================= Responsive Collapse ================= */
  @media (max-width: 1120px) {
    .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .bento-main { grid-template-columns: 1fr; }
    .calendar-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .settings-grid { grid-template-columns: 1fr; }
  }
  @media (max-width: 900px) {
    .app-shell { flex-direction: column; }
    .sidebar {
      width: 100%;
      height: auto;
      position: static;
      border-left: none;
      border-bottom: 1px solid var(--hairline);
      padding: 12px 16px;
      gap: 10px;
    }
    .brand-lockup { padding: 0; margin: 0; border-bottom: none; }
    .sidebar-nav { flex-direction: row; flex-wrap: wrap; }
    .nav-item { width: auto; padding: 8px 12px; font-size: 13px; }
    .ai-status-pill { display: none; }
    .workspace { padding: 14px 14px 32px; }
    .topbar { flex-wrap: wrap; position: static; }
    .search-wrap { max-width: none; width: 100%; order: 2; }
    .topbar-right { width: 100%; justify-content: space-between; order: 1; }
    .rank-row { grid-template-columns: 1fr auto; }
    .score-box { grid-column: 1 / -1; }
  }
  @media (max-width: 560px) {
    .kpi-grid { grid-template-columns: 1fr; }
    .calendar-grid { grid-template-columns: 1fr; }
    .sync-badge { display: none; }
  }

/* ===== Weekly Template (תבנית שבועית) ===== */
.wt-garden-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 14px;
}
.wt-garden-tab {
  border: 1px solid var(--hairline);
  background: var(--surface);
  color: var(--text-soft);
  padding: 9px 18px;
  border-radius: var(--radius-pill);
  font-family: inherit;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  box-shadow: var(--shadow-sm);
  transition: all 0.16s ease;
}
.wt-garden-tab:hover {
  border-color: var(--primary);
  color: var(--primary-dark);
}
.wt-garden-tab.active {
  background: var(--primary);
  border-color: var(--primary);
  color: #FFFFFF;
}
.wt-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  background: var(--surface);
  border: 1px solid var(--hairline);
  border-radius: var(--radius-card);
  padding: 12px 16px;
  margin-bottom: 12px;
  box-shadow: var(--shadow-sm);
}
.wt-week-nav {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.wt-nav-btn {
  border: 1px solid var(--hairline);
  background: var(--surface);
  color: var(--text);
  padding: 7px 14px;
  border-radius: var(--radius-pill);
  font-family: inherit;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s ease;
}
.wt-nav-btn:hover {
  background: var(--primary-soft);
  border-color: var(--primary);
  color: var(--primary-dark);
}
.wt-nav-btn.wt-current-btn {
  background: var(--primary-soft);
  color: var(--primary-dark);
  border-color: rgba(20, 154, 131, 0.25);
}
.wt-week-range {
  font-size: 15px;
  font-weight: 700;
  color: var(--text);
}
.wt-garden-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 20px;
  font-size: 13px;
  color: var(--text-soft);
  margin-bottom: 12px;
  padding: 0 4px;
}
.wt-garden-meta strong {
  color: var(--text);
}
.wt-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  align-items: center;
  font-size: 12.5px;
  color: var(--text-soft);
  margin-bottom: 14px;
  padding: 0 4px;
}
.wt-legend-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.wt-legend-swatch {
  width: 12px;
  height: 12px;
  border-radius: 4px;
  display: inline-block;
}
.wt-legend-swatch.regular { background: #E6F7F4; border: 1.5px solid #149A83; }
.wt-legend-swatch.sub { background: #FEE2E2; border: 1.5px solid #DC2626; }
.wt-legend-swatch.pending { background: #FEF2F2; border: 1.5px dashed #DC2626; }
.wt-legend-swatch.friday { background: #F1F5F9; border: 1.5px solid #94A3B8; }
.wt-grid {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 12px;
}
@media (max-width: 1200px) {
  .wt-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@media (max-width: 680px) {
  .wt-grid { grid-template-columns: 1fr; }
}
.wt-day-col {
  background: var(--surface);
  border: 1px solid var(--hairline);
  border-radius: var(--radius-card);
  box-shadow: var(--shadow-sm);
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-height: 170px;
}
.wt-day-col.is-today {
  border-color: var(--sky);
  box-shadow: 0 0 0 2px rgba(47, 174, 229, 0.16), var(--shadow-sm);
}
.wt-day-header {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 6px;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--hairline);
}
.wt-day-name {
  font-size: 14px;
  font-weight: 700;
  color: var(--text);
}
.wt-day-date {
  font-size: 12px;
  color: var(--muted);
  font-weight: 600;
}
.wt-today-badge {
  font-size: 10.5px;
  font-weight: 700;
  background: var(--sky-soft);
  color: var(--sky);
  padding: 2px 7px;
  border-radius: var(--radius-pill);
  margin-inline-start: 4px;
}
.wt-cell {
  border-radius: 12px;
  padding: 10px 11px;
  display: flex;
  flex-direction: column;
  gap: 5px;
  font-size: 13px;
  line-height: 1.45;
}
.wt-cell-regular {
  background: #E6F7F4;
  border: 1.5px solid #8AD8C9;
  color: #0F5C4E;
}
.wt-cell-sub {
  background: #FEE2E2;
  border: 1.5px solid #EF4444;
  color: #7F1D1D;
}
.wt-cell-pending {
  background: #FEF2F2;
  border: 1.5px dashed #DC2626;
  color: #991B1B;
}
.wt-cell-friday {
  background: #F1F5F9;
  border: 1.5px solid #CBD5E1;
  color: #475569;
}
.wt-cell-badge {
  display: inline-flex;
  align-self: flex-start;
  font-size: 11px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: var(--radius-pill);
}
.wt-cell-regular .wt-cell-badge { background: rgba(20, 154, 131, 0.16); color: #0B5C4E; }
.wt-cell-sub .wt-cell-badge { background: rgba(220, 38, 38, 0.15); color: #991B1B; }
.wt-cell-pending .wt-cell-badge { background: rgba(220, 38, 38, 0.12); color: #991B1B; }
.wt-cell-friday .wt-cell-badge { background: rgba(100, 116, 139, 0.16); color: #334155; }
.wt-staff-name {
  font-size: 14px;
  font-weight: 700;
}
.wt-cell-detail {
  font-size: 12px;
  opacity: 0.94;
}
.wt-hours {
  font-weight: 700;
  font-size: 12.5px;
  display: inline-block;
}
.wt-teacher-alert {
  margin-top: 4px;
  padding: 6px 8px;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.78);
  border: 1px solid #F87171;
  color: #7F1D1D;
  font-size: 11.5px;
  font-weight: 700;
  line-height: 1.4;
}
.wt-empty {
  background: var(--surface);
  border: 1px dashed var(--hairline);
  border-radius: var(--radius-card);
  padding: 28px;
  text-align: center;
  color: var(--muted);
}
</style>
</head>
<body>

<div class="app-shell">
  <!-- Right Vertical Sidebar -->
  <aside class="sidebar" aria-label="ניווט ראשי">
    <div class="brand-lockup">
      <div class="brand-icon" aria-hidden="true">
        <svg viewBox="0 0 40 40" width="38" height="38" fill="none" xmlns="http://www.w3.org/2000/svg">
          <path d="M20 4C15.8 4 13 8.2 15.2 12.8L20 20L24.8 12.8C27 8.2 24.2 4 20 4Z" fill="#149A83"/>
          <path d="M36 20C36 15.8 31.8 13 27.2 15.2L20 20L27.2 24.8C31.8 27 36 24.2 36 20Z" fill="#F47852"/>
          <path d="M20 36C24.2 36 27 31.8 24.8 27.2L20 20L15.2 27.2C13 31.8 15.8 36 20 36Z" fill="#F6B74C"/>
          <path d="M4 20C4 24.2 8.2 27 12.8 24.8L20 20L12.8 15.2C8.2 13 4 15.8 4 20Z" fill="#2FAEE5"/>
          <circle cx="20" cy="20" r="3.4" fill="#FFFFFF"/>
        </svg>
      </div>
      <div>
        <div class="brand-wordmark">שיבוצית</div>
        <div class="brand-sub">מוקד רכזת חכם</div>
      </div>
    </div>

    <nav class="sidebar-nav">
      <button type="button" class="nav-item active" data-view="dashboard">
        <span class="nav-item-main">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/></svg>
          <span>לוח בקרה</span>
        </span>
      </button>
      <button type="button" class="nav-item" data-view="live">
        <span class="nav-item-main">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M13 2L3 14h9l-1 8 10-12h-9l1-8z"/></svg>
          <span>קריאות חיות</span>
        </span>
        <span class="nav-count" id="navLiveCount">0</span>
      </button>
      <button type="button" class="nav-item" data-view="roster">
        <span class="nav-item-main">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>
          <span>מאגר סייעות</span>
        </span>
        <span class="nav-count" id="navRosterCount">0</span>
      </button>
      <button type="button" class="nav-item" data-view="calendar">
        <span class="nav-item-main">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="3"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
          <span>יומן שבועי</span>
        </span>
      </button>
      <button type="button" class="nav-item" data-view="weekly-template">
        <span class="nav-item-main">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="3" y1="10" x2="21" y2="10"/><line x1="9" y1="10" x2="9" y2="22"/><line x1="15" y1="10" x2="15" y2="22"/></svg>
          <span>תבנית שבועית</span>
        </span>
      </button>
      <button type="button" class="nav-item" data-view="settings">
        <span class="nav-item-main">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.604.852.997 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>
          <span>הגדרות</span>
        </span>
      </button>
    </nav>

    <div class="ai-status-pill" id="aiSidebarPill">
      <span class="glow-dot" id="aiSidebarDot"></span>
      <span>AI פעיל — מסונכרן</span>
    </div>
  </aside>

  <!-- Main Workspace -->
  <div class="workspace">
    <!-- Minimalist Top Header Bar -->
    <header class="topbar">
      <div class="search-wrap">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
        <input type="text" id="globalSearch" class="search-input" placeholder="חיפוש..." autocomplete="off" oninput="onSearchInput(this.value)" />
        <button type="button" id="searchClearBtn" class="search-clear" aria-label="נקה חיפוש">&times;</button>
      </div>

      <div class="topbar-right">
        <span class="sync-badge" id="liveSyncBadge">
          <span class="sync-dot"></span>
          <span id="liveSyncText">מסונכרן חי</span>
        </span>

        <div class="notif-wrap">
          <button type="button" class="icon-btn" id="notifBellBtn" aria-label="התראות">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>
            <span class="notif-badge" id="notifBadge">0</span>
          </button>
          <div class="notif-popover" id="notifPopover">
            <div class="notif-pop-head">
              <h3>התראות שיבוץ</h3>
              <button type="button" class="btn-ghost" id="markReadBtn">סמן כנקרא</button>
            </div>
            <div class="notif-pop-list" id="notifList"></div>
          </div>
        </div>

        <span class="coord-avatar" title="רכזת שיבוץ">רז</span>

        <button type="button" class="btn-report" id="openReportBtn">
          <span>+</span>
          <span>דיווח היעדרות</span>
        </button>
      </div>
    </header>

    <main>
      <div id="popupFallbackBanner" class="popup-fallback-banner" role="alert">
        <div id="popupFallbackText"><b>חלונות השיחה נחסמו על ידי הדפדפן.</b> ניתן לפתוח אותם ידנית בלחיצה כאן:</div>
        <div class="popup-fallback-actions" id="popupFallbackActions"></div>
      </div>

      <!-- VIEW 1: לוח בקרה -->
      <section id="viewDashboard">
        <div class="page-intro">
          <div>
            <h1>לוח בקרה</h1>
            <p>מעקב חי אחר קריאות היעדרות, דירוג AI וזמינות סייעות שבועית</p>
          </div>
        </div>

        <!-- 4-Card KPI Bento Row -->
        <div class="kpi-grid" id="kpiGrid">
          <div class="kpi-card kpi-coral">
            <div class="kpi-meta">
              <div class="kpi-label">קריאות פתוחות</div>
              <div class="kpi-value" id="kpiOpen">0</div>
              <div class="kpi-sub" id="kpiOpenSub">ממתינות לשיבוץ</div>
            </div>
            <div class="kpi-icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
            </div>
          </div>

          <div class="kpi-card kpi-sky">
            <div class="kpi-meta">
              <div class="kpi-label">בשיחה פעילה</div>
              <div class="kpi-value" id="kpiActiveChats">0</div>
              <div class="kpi-sub">שיחות סייעות פתוחות</div>
            </div>
            <div class="kpi-icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>
            </div>
          </div>

          <div class="kpi-card kpi-teal">
            <div class="kpi-meta">
              <div class="kpi-label">שובצו בהצלחה</div>
              <div class="kpi-value" id="kpiFilled">0</div>
              <div class="kpi-sub">משמרות שנסגרו</div>
            </div>
            <div class="kpi-icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>
            </div>
          </div>

          <div class="kpi-card kpi-violet">
            <div class="kpi-meta">
              <div class="kpi-label">סייעות זמינות</div>
              <div class="kpi-value" id="kpiAvailableSubs">0</div>
              <div class="kpi-sub" id="kpiAvailableSubsSub">במאגר הפעיל</div>
            </div>
            <div class="kpi-icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>
            </div>
          </div>
        </div>

        <!-- Asymmetric Two-Column Bento Grid -->
        <div class="bento-main">
          <div id="callsContainer" class="calls-list"></div>

          <aside class="bento-side">
            <div class="panel-card">
              <div class="panel-head">
                <h2>עדכונים חיים</h2>
                <span class="panel-sub" id="liveUpdatesCount">0 פריטים</span>
              </div>
              <div id="liveUpdatesList" class="timeline"></div>
            </div>

            <div class="panel-card">
              <div class="panel-head">
                <h2>כיסוי שבועי</h2>
                <span class="panel-sub">א'–ה'</span>
              </div>
              <div id="weeklyCoverageChart" class="coverage-chart" aria-label="כיסוי שבועי א עד ה"></div>
              <div class="cov-caption" id="coverageCaption">מספר סייעות זמינות בכל יום עבודה</div>
            </div>
          </aside>
        </div>
      </section>

      <!-- VIEW 2: קריאות חיות -->
      <section id="viewLive" style="display:none;">
        <div class="page-intro">
          <div>
            <h1>קריאות חיות</h1>
            <p>סינון ממוקד לפי סטטוס פניות, הכרעות רכזת וקריאות ששובצו</p>
          </div>
          <button type="button" class="btn-ghost" id="refreshLiveBtn">רענן נתונים</button>
        </div>
        <div class="filter-bar" id="liveFilterBar" aria-label="סינון קריאות"></div>
        <div id="liveCallsContainer" class="calls-list"></div>
      </section>

      <!-- VIEW 3: מאגר סייעות -->
      <section id="viewRoster" style="display:none;">
        <div class="page-intro">
          <div>
            <h1>מאגר סייעות</h1>
            <p>צפייה ועדכון ימי זמינות שבועיים לכל סייעת במאגר</p>
          </div>
        </div>
        <div class="roster-filter-row" id="rosterFilterBar" aria-label="סינון מאגר סייעות"></div>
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
      </section>

      <!-- VIEW 4: יומן שבועי -->
      <section id="viewCalendar" style="display:none;">
        <div class="page-intro">
          <div>
            <h1>יומן שבועי</h1>
            <p>פריסת קריאות קיימות וזמינות סייעות בימי ראשון עד חמישי</p>
          </div>
        </div>
        <div class="cal-legend" aria-label="מקרא סטטוסים">
          <span class="cal-legend-item"><span class="legend-dot today"></span>היום</span>
          <span class="cal-legend-item"><span class="legend-dot prog"></span>בטיפול פעיל</span>
          <span class="cal-legend-item"><span class="legend-dot decision"></span>דורש הכרעה</span>
          <span class="cal-legend-item"><span class="legend-dot filled"></span>שובץ</span>
        </div>
        <div id="weeklyCalendarGrid" class="calendar-grid"></div>
      </section>

      <!-- VIEW 4B: תבנית שבועית -->
      <section id="viewWeeklyTemplate" style="display:none;">
        <div class="page-intro">
          <div>
            <h1>תבנית שבועית</h1>
            <p>לוח שיבוץ שבועי לפי גן לימים ראשון עד שישי — צוות קבוע מול סייעות מחליפות</p>
          </div>
        </div>
        <div id="wtGardenTabs" class="wt-garden-tabs" role="tablist" aria-label="בחירת גן"></div>
        <div class="wt-toolbar">
          <div class="wt-week-nav">
            <button type="button" class="wt-nav-btn" id="wtPrevWeekBtn">שבוע קודם</button>
            <button type="button" class="wt-nav-btn wt-current-btn" id="wtCurrentWeekBtn">השבוע הנוכחי</button>
            <button type="button" class="wt-nav-btn" id="wtNextWeekBtn">שבוע הבא</button>
          </div>
          <div class="wt-week-range" id="wtWeekRange"></div>
        </div>
        <div id="wtGardenMeta" class="wt-garden-meta"></div>
        <div class="wt-legend" aria-label="מקרא תבנית שבועית">
          <span class="wt-legend-item"><span class="wt-legend-swatch regular"></span>סייעת קבועה</span>
          <span class="wt-legend-item"><span class="wt-legend-swatch sub"></span>סייעת מחליפה (כולל שעות)</span>
          <span class="wt-legend-item"><span class="wt-legend-swatch pending"></span>ממתינה למחליפה</span>
          <span class="wt-legend-item"><span class="wt-legend-swatch friday"></span>יום שישי ללא משמרת במאגר</span>
        </div>
        <div id="wtWeeklyGrid" class="wt-grid"></div>
      </section>

      <!-- VIEW 5: הגדרות -->
      <section id="viewSettings" style="display:none;">
        <div class="page-intro">
          <div>
            <h1>הגדרות</h1>
            <p>מצב הפעלת מודל השיחה והעדפות תצוגה למוקד</p>
          </div>
        </div>
        <div class="settings-grid">
          <div class="panel-card">
            <div class="setting-row">
              <div>
                <div class="setting-title">מצב הפעלה (AI)</div>
                <div class="setting-desc">בחירה בין הדמיה חכמה מהירה לבין מודל AI אמיתי עבור פנייה וטיפול בתגובות</div>
              </div>
              <select id="llmModeSelect" class="mode-select" onchange="saveModePref()">
                <option value="false" selected>הדמיה חכמה</option>
                <option value="true">מודל AI אמיתי</option>
              </select>
            </div>
          </div>

          <div class="panel-card">
            <div class="setting-row">
              <div>
                <div class="setting-title">פתיחה אוטומטית של חלונות שיחה</div>
                <div class="setting-desc">פתיחה אוטומטית של חלונות שיחה לסייעות לאחר דיווח היעדרות (עד 3 חלונות מדורגים במקביל)</div>
              </div>
              <label class="switch" aria-label="פתיחה אוטומטית של חלונות שיחה">
                <input type="checkbox" id="autoOpenChatToggle" checked onchange="saveAutoOpenPref(this.checked)" />
                <span class="switch-slider"></span>
              </label>
            </div>
            <div class="setting-actions">
              <button type="button" class="btn-ghost" id="testPopupsBtn">בדוק פתיחת חלונות</button>
              <span class="popup-test-status" id="popupTestStatus"></span>
            </div>
          </div>
        </div>
      </section>
    </main>
  </div>
</div>

<!-- Modal: דיווח היעדרות -->
<div id="reportModal" class="modal-backdrop">
  <div class="modal-card">
    <div class="modal-top">
      <h2>דיווח על היעדרות סייעת</h2>
      <button type="button" class="close-x" id="closeModalXBtn">&times;</button>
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
      <button type="button" class="btn-ghost" id="cancelReportBtn">ביטול</button>
      <button type="button" class="btn-submit" id="submitReportBtn">פתח קריאה ושלח אוטומטית ל-3 מובילות</button>
    </div>
  </div>
</div>

<!-- Shared Score Explainability Popover -->
<div id="scoreInfoPopover" class="score-info-popover" role="dialog" aria-label="הסבר חישוב ציון התאמה"></div>

<div id="toast" class="toast"></div>

<script>
const SUBSTITUTE_PORTAL_URL = '__SUBSTITUTE_PORTAL_PATH__';
const SCORING_WEIGHTS = __SCORING_WEIGHTS_JSON__;
let GARDENS = __INITIAL_GARDENS_JSON__;
let SUBSTITUTES = __INITIAL_SUBSTITUTES_JSON__;
let CURRENT_STATE = { gardens: GARDENS, substitutes: SUBSTITUTES, absences: [], outreach_threads: [], notifications: [], escalations: [] };
let activeView = 'dashboard';
let selectedTemplateGarden = '';
let templateWeekOffset = 0;
let searchQuery = '';
let lastStateSignature = '';
let toastTimer = null;
let liveUpdatesExpanded = false;
let liveFilter = 'all';
const expandedRankedCards = new Set();
const coordinatorReplyDrafts = new Map();
const sendingEscalations = new Set();
let highlightedCalendarSub = '';
let rosterDayFilter = '';
let rosterCertFilter = '';
const dirtyRosterMap = new Map();
const LIVE_UPDATES_LIMIT = 4;
const AUTO_OPEN_MAX_SLOTS = 3;
const AUTO_OPEN_PREF_KEY = 'shibutzit_auto_open_chat';

const DAYS_ORDER = ['ראשון', 'שני', 'שלישי', 'רביעי', 'חמישי', 'שישי'];
const WEEKDAYS_SUN_THU = [
  { full: 'ראשון', short: "א'" },
  { full: 'שני', short: "ב'" },
  { full: 'שלישי', short: "ג'" },
  { full: 'רביעי', short: "ד'" },
  { full: 'חמישי', short: "ה'" }
];
const JS_DAY_TO_HEBREW = ['ראשון', 'שני', 'שלישי', 'רביעי', 'חמישי', 'שישי', 'שבת'];

const AVATAR_PALETTES = [
  { bg: '#E6F7F4', fg: '#0F7F6C' },
  { bg: '#EAF6FD', fg: '#1678A8' },
  { bg: '#F3EEFC', fg: '#6B49C8' },
  { bg: '#FFF1EC', fg: '#C8522E' },
  { bg: '#FEF7E8', fg: '#A36A0B' }
];

const CHAT_ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>';
const SPARK_ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.9 5.8a2 2 0 0 0 1.3 1.3L21 12l-5.8 1.9a2 2 0 0 0-1.3 1.3L12 21l-1.9-5.8a2 2 0 0 0-1.3-1.3L3 12l5.8-1.9a2 2 0 0 0 1.3-1.3L12 3z"/></svg>';

function escapeHtml(str) {
  return String(str == null ? '' : str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function getInitials(fullName) {
  const parts = String(fullName || '').trim().split(/\s+/).filter(Boolean);
  if (parts.length >= 2) return parts[0][0] + parts[1][0];
  if (parts.length === 1) return parts[0].slice(0, 2);
  return 'ס';
}

function getAvatarPalette(name) {
  const str = String(name || '');
  let sum = 0;
  for (let i = 0; i < str.length; i++) sum += str.charCodeAt(i);
  return AVATAR_PALETTES[sum % AVATAR_PALETTES.length];
}

function formatRealTimestamp(iso) {
  if (!iso) return '';
  const m = String(iso).match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/);
  if (!m) return String(iso);
  return m[3] + '/' + m[2] + ' · ' + m[4] + ':' + m[5];
}

function formatSignedScore(val, isPenalty) {
  const num = Number(val);
  if (Number.isNaN(num)) return escapeHtml(val);
  const label = (num > 0 && !isPenalty) ? ('+' + num) : String(num);
  const cls = (isPenalty || num < 0) ? 'bd-num bd-penalty' : 'bd-num bd-bonus';
  return '<span dir="ltr" class="' + cls + '">' + escapeHtml(label) + '</span>';
}

function formatHoursRangeLtr(hoursStr) {
  return '<span dir="ltr" class="ltr-hours">' + escapeHtml(String(hoursStr || '').replace(/\s*-\s*/g, '–')) + '</span>';
}

function formatLocalYmd(dt) {
  const y = dt.getFullYear();
  const m = String(dt.getMonth() + 1).padStart(2, '0');
  const d = String(dt.getDate()).padStart(2, '0');
  return y + '-' + m + '-' + d;
}

function getScoreTierClass(score) {
  const num = Number(score) || 0;
  if (num >= 65) return 'high';
  if (num >= 45) return 'mid';
  return 'low';
}

function getCertPillClass(cert) {
  const c = String(cert || '');
  if (c.includes('עזרה ראשונה')) return 'cert-fa';
  if (c.includes('חינוך מיוחד')) return 'cert-spec';
  if (c.includes('גיל הרך')) return 'cert-early';
  return 'cert-other';
}

function renderCertPillHtml(cert) {
  return '<span class="cert-pill ' + getCertPillClass(cert) + '">' + escapeHtml(cert) + '</span>';
}

function buildScorePopoverHtml() {
  const w = SCORING_WEIGHTS || {};
  const wExp = w.experience_weight != null ? w.experience_weight : 10;
  const wDist = w.distance_penalty_weight != null ? w.distance_penalty_weight : 2;
  const wCert = w.certification_match_bonus != null ? w.certification_match_bonus : 15;
  const wDelay = w.delay_penalty_per_minute != null ? w.delay_penalty_per_minute : 0.5;
  return (
    '<div class="score-pop-head">' +
      '<strong>נוסחת ציון ההתאמה (AI)</strong>' +
      '<button type="button" class="close-x" id="closeScorePopBtn" style="width:24px;height:24px;font-size:16px;" aria-label="סגור">&times;</button>' +
    '</div>' +
    '<ul class="score-pop-list">' +
      '<li><span>לכל שנת ניסיון</span>' + formatSignedScore(wExp, false) + '</li>' +
      '<li><span>לכל ק״מ מרחק מהגן</span>' + formatSignedScore(-wDist, true) + '</li>' +
      '<li><span>לכל הכשרה נדרשת תואמת</span>' + formatSignedScore(wCert, false) + '</li>' +
      '<li><span>לכל דקת איחור (דירוג מחדש)</span>' + formatSignedScore(-wDelay, true) + '</li>' +
    '</ul>' +
    '<div class="score-pop-note">נוסחה: <span dir="ltr" class="ltr-hours">(exp × ' + escapeHtml(wExp) + ') − (km × ' + escapeHtml(wDist) + ') + (certs × ' + escapeHtml(wCert) + ')</span><br/>שובר שוויון: מרחק קצר יותר ← יותר שנות ניסיון.</div>'
  );
}

let activeScoreInfoTrigger = null;

function closeScoreInfoPopover() {
  const pop = document.getElementById('scoreInfoPopover');
  if (pop) pop.classList.remove('open');
  if (activeScoreInfoTrigger) {
    activeScoreInfoTrigger.setAttribute('aria-expanded', 'false');
    activeScoreInfoTrigger = null;
  }
}

function toggleScoreInfoPopover(triggerBtn) {
  const pop = document.getElementById('scoreInfoPopover');
  if (!pop || !triggerBtn) return;
  if (pop.classList.contains('open') && activeScoreInfoTrigger === triggerBtn) {
    closeScoreInfoPopover();
    return;
  }
  closeScoreInfoPopover();
  pop.innerHTML = buildScorePopoverHtml();
  const closeBtn = document.getElementById('closeScorePopBtn');
  if (closeBtn) closeBtn.addEventListener('click', closeScoreInfoPopover);

  pop.classList.add('open');
  const rect = triggerBtn.getBoundingClientRect();
  const popW = pop.offsetWidth || 295;
  const popH = pop.offsetHeight || 190;
  let left = rect.left;
  if (left + popW > window.innerWidth - 12) left = window.innerWidth - popW - 12;
  if (left < 12) left = 12;
  let top = rect.bottom + 8;
  if (top + popH > window.innerHeight - 12) top = Math.max(12, rect.top - popH - 8);
  pop.style.left = Math.round(left) + 'px';
  pop.style.top = Math.round(top) + 'px';

  triggerBtn.setAttribute('aria-expanded', 'true');
  activeScoreInfoTrigger = triggerBtn;
}

function isEscalationOpen(esc) {
  if (!esc) return false;
  const st = String(esc.status || 'OPEN').toUpperCase();
  return st === 'OPEN' || st === 'PENDING' || st === 'ESCALATED' || st === 'UNRESOLVED';
}

function escalationMatchesAbsence(esc, absence, allThreads) {
  if (!esc || !absence) return false;
  if (esc.absence_code && esc.absence_code === absence.ticket_code) return true;
  if (esc.thread_id) {
    const linked = (allThreads || []).find(t => t.thread_id === esc.thread_id);
    if (linked && linked.absence_code === absence.ticket_code) return true;
  }
  return (
    String(esc.garden_name || '').trim() === String(absence.garden_name || '').trim() &&
    String(esc.shift_date || '').trim() === String(absence.date || '').trim()
  );
}

function formatCoordinatorReplyPreview(candidateName, rawReply) {
  const clean = String(rawReply || '').trim();
  if (clean.startsWith('היי') || clean.startsWith('לגבי שאלתך')) {
    return clean;
  }
  const parts = String(candidateName || '').trim().split(/\s+/).filter(Boolean);
  const firstName = parts.length > 0 ? parts[0] : '';
  const body = clean || '...';
  if (firstName) {
    return 'היי ' + firstName + ', לגבי שאלתך — הרכזת ענתה:\n' + body;
  }
  return 'לגבי שאלתך — הרכזת ענתה:\n' + body;
}

function absenceNeedsDecision(absence, allThreads, allEscalations) {
  if (!absence || absence.status === 'FILLED') return false;
  const hasOpenEsc = (allEscalations || []).some(esc =>
    isEscalationOpen(esc) && escalationMatchesAbsence(esc, absence, allThreads)
  );
  if (hasOpenEsc) return true;
  return (allThreads || []).some(t =>
    t.absence_code === absence.ticket_code &&
    (t.status === 'PARTIAL_OFFER' || t.status === 'ESCALATED')
  );
}

function showToast(msg) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.style.display = 'block';
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.style.display = 'none'; }, 4200);
}

function isAutoOpenEnabled() {
  const toggle = document.getElementById('autoOpenChatToggle');
  if (toggle) return Boolean(toggle.checked);
  try {
    return localStorage.getItem(AUTO_OPEN_PREF_KEY) !== 'false';
  } catch (_) {
    return true;
  }
}

function loadPrefs() {
  try {
    const rawAuto = localStorage.getItem(AUTO_OPEN_PREF_KEY);
    const autoOpen = rawAuto === null ? true : rawAuto !== 'false';
    const toggle = document.getElementById('autoOpenChatToggle');
    if (toggle) toggle.checked = autoOpen;
    const savedMode = localStorage.getItem('shibutzit_use_llm');
    const modeSel = document.getElementById('llmModeSelect');
    if (modeSel && (savedMode === 'true' || savedMode === 'false')) {
      modeSel.value = savedMode;
    }
  } catch (_) {}
}

function saveAutoOpenPref(checked) {
  try { localStorage.setItem(AUTO_OPEN_PREF_KEY, checked ? 'true' : 'false'); } catch (_) {}
  showToast(checked ? 'פתיחה אוטומטית של חלונות שיחה הופעלה' : 'פתיחה אוטומטית של חלונות שיחה כובתה');
}

function saveModePref() {
  const modeSel = document.getElementById('llmModeSelect');
  if (!modeSel) return;
  try { localStorage.setItem('shibutzit_use_llm', modeSel.value); } catch (_) {}
  showToast(modeSel.value === 'true' ? 'מצב הפעלה: מודל AI אמיתי' : 'מצב הפעלה: הדמיה חכמה');
}

function switchView(viewName) {
  activeView = viewName;
  const views = {
    dashboard: 'viewDashboard',
    live: 'viewLive',
    roster: 'viewRoster',
    calendar: 'viewCalendar',
    'weekly-template': 'viewWeeklyTemplate',
    settings: 'viewSettings'
  };
  Object.keys(views).forEach(k => {
    const el = document.getElementById(views[k]);
    if (el) el.style.display = (k === viewName) ? 'block' : 'none';
  });
  document.querySelectorAll('.nav-item').forEach(btn => {
    btn.classList.toggle('active', btn.getAttribute('data-view') === viewName);
  });
}

function onSearchInput(val) {
  searchQuery = String(val || '').trim().toLowerCase();
  const clearBtn = document.getElementById('searchClearBtn');
  if (clearBtn) clearBtn.classList.toggle('visible', searchQuery.length > 0);
  renderAllViews(CURRENT_STATE, { preserveRosterInputs: false });
}

function clearSearch() {
  const input = document.getElementById('globalSearch');
  if (input) input.value = '';
  onSearchInput('');
}

function matchesAbsenceSearch(a, q) {
  if (!q) return true;
  const haystack = [
    a.garden_name,
    a.ticket_code,
    a.absent_staff_member,
    a.assigned_candidate_name,
    a.day_of_week,
    a.date,
    a.notes,
    (a.requirements || []).join(' '),
    (a.ranked_candidates || []).map(c => [c.full_name, c.neighborhood, (c.certifications || []).join(' ')].join(' ')).join(' ')
  ].join(' ').toLowerCase();
  return haystack.includes(q);
}

function matchesSubstituteSearch(s, q) {
  if (!q) return true;
  const haystack = [
    s.full_name,
    s.neighborhood,
    s.phone_number,
    (s.certifications || []).join(' '),
    (s.available_days || []).join(' ')
  ].join(' ').toLowerCase();
  return haystack.includes(q);
}

function toggleNotifPopover(evt) {
  evt.stopPropagation();
  const pop = document.getElementById('notifPopover');
  if (pop) pop.classList.toggle('open');
}

document.addEventListener('click', (evt) => {
  const pop = document.getElementById('notifPopover');
  const bell = document.getElementById('notifBellBtn');
  if (pop && pop.classList.contains('open')) {
    if (!pop.contains(evt.target) && (!bell || !bell.contains(evt.target))) {
      pop.classList.remove('open');
    }
  }
});

function setSyncStatus(ok) {
  const badge = document.getElementById('liveSyncBadge');
  const text = document.getElementById('liveSyncText');
  const dot = document.getElementById('aiSidebarDot');
  if (badge) badge.classList.toggle('offline', !ok);
  if (text) text.textContent = ok ? 'מסונכרן חי' : 'מנסה להתחבר...';
  if (dot) dot.classList.toggle('offline', !ok);
}

function getHebrewDayFromInput(dateStr) {
  if (!dateStr) return '';
  const parts = dateStr.split('-').map(Number);
  if (parts.length !== 3) return '';
  const dt = new Date(parts[0], parts[1] - 1, parts[2]);
  return JS_DAY_TO_HEBREW[dt.getDay()] || '';
}

function getAbsenceWeekday(absence) {
  if (absence.day_of_week) return absence.day_of_week;
  return getHebrewDayFromInput(absence.date);
}

function buildSubstituteChatUrl(name, threadId, absenceId) {
  const qp = ['name=' + encodeURIComponent(name || '')];
  if (threadId) qp.push('thread_id=' + encodeURIComponent(threadId));
  if (absenceId) qp.push('absence_id=' + encodeURIComponent(absenceId));
  return SUBSTITUTE_PORTAL_URL + '?' + qp.join('&');
}

function getChatWindowKey(name, threadId, absenceId) {
  const rawKey = threadId || ((absenceId ? absenceId + '_' : '') + (name || 'sub'));
  let safe = '';
  for (let i = 0; i < rawKey.length; i++) {
    const ch = rawKey[i];
    if (/[a-zA-Z0-9_-]/.test(ch)) {
      safe += ch;
    } else {
      safe += '_' + ch.charCodeAt(0).toString(16);
    }
  }
  return 'shibutzit_chat_' + (safe || 'sub').slice(0, 48);
}

function computeTiledWindowFeatures(slotIndex, totalSlots) {
  const targetW = 390;
  const targetH = 780;
  const gap = 12;
  const availLeft = (typeof screen.availLeft === 'number') ? screen.availLeft : 0;
  const availTop = (typeof screen.availTop === 'number') ? screen.availTop : 0;
  const availW = screen.availWidth || window.innerWidth || 1280;
  const availH = screen.availHeight || window.innerHeight || 820;

  const winW = Math.min(targetW, Math.max(320, availW - 20));
  const winH = Math.min(targetH, Math.max(480, availH - 28));
  const maxCols = Math.max(1, Math.floor((availW - gap) / (winW + gap)));
  const count = Math.max(1, Math.min(totalSlots || 3, maxCols));
  const col = slotIndex % maxCols;
  const row = Math.floor(slotIndex / maxCols);

  const rawLeft = availLeft + gap + col * (winW + gap);
  const maxLeft = Math.max(availLeft, availLeft + availW - winW);
  const left = Math.min(maxLeft, Math.max(availLeft, rawLeft));

  const rawTop = availTop + gap + row * 36;
  const maxTop = Math.max(availTop, availTop + availH - winH);
  const top = Math.min(maxTop, Math.max(availTop, rawTop));

  return 'width=' + Math.round(winW) + ',height=' + Math.round(winH) +
    ',left=' + Math.round(left) + ',top=' + Math.round(top) +
    ',resizable=yes,scrollbars=yes';
}

function writePlaceholderContent(win) {
  if (!win || win.closed) return;
  try {
    win.document.open();
    win.document.write(
      '<!DOCTYPE html><html lang="he" dir="rtl"><head><meta charset="UTF-8"><title>שיבוצית — טוען שיחה...</title></head>' +
      '<body style="margin:0;height:100vh;display:flex;align-items:center;justify-content:center;font-family:Assistant,system-ui,sans-serif;background:#F4FAF8;color:#149A83;font-weight:700;">' +
      'פותח שיחה עם הסייעת...' +
      '</body></html>'
    );
    win.document.close();
  } catch (_) {}
}

function preOpenChatPlaceholders(slotCount) {
  const slots = [];
  for (let i = 0; i < slotCount; i++) {
    const winName = 'shibutzit_slot_' + i;
    let w = null;
    try {
      w = window.open('about:blank', winName, computeTiledWindowFeatures(i, slotCount));
      if (w && !w.closed) {
        writePlaceholderContent(w);
      } else {
        w = null;
      }
    } catch (_) {
      w = null;
    }
    slots.push(w);
  }
  return slots;
}

function closePlaceholderWindows(slots) {
  (slots || []).forEach(w => {
    try {
      if (w && !w.closed) w.close();
    } catch (_) {}
  });
}

function hidePopupFallbackBanner() {
  const banner = document.getElementById('popupFallbackBanner');
  if (banner) banner.classList.remove('visible');
}

function showPopupFallbackBanner(threads, absenceCode) {
  const banner = document.getElementById('popupFallbackBanner');
  const actionsEl = document.getElementById('popupFallbackActions');
  const textEl = document.getElementById('popupFallbackText');
  if (!banner || !actionsEl || !textEl) return;

  textEl.innerHTML = '<b>חלונות השיחה נחסמו על ידי הדפדפן.</b> לחצי לפתיחה ידנית של הסייעות שנפנו אליהן:';
  actionsEl.innerHTML = '';

  threads.forEach((t, idx) => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'btn-open-chat-fallback';
    btn.setAttribute('data-name', t.candidate_name || '');
    btn.setAttribute('data-tid', t.thread_id || '');
    btn.setAttribute('data-aid', t.absence_code || absenceCode || '');
    btn.setAttribute('data-slot', String(idx));
    btn.textContent = 'פתח צ׳אט · ' + (t.candidate_name || ('סייעת ' + (idx + 1)));
    btn.addEventListener('click', () => {
      openSubstituteChat(
        btn.getAttribute('data-name'),
        btn.getAttribute('data-tid'),
        btn.getAttribute('data-aid'),
        Number(btn.getAttribute('data-slot') || 0)
      );
    });
    actionsEl.appendChild(btn);
  });

  const dismissBtn = document.createElement('button');
  dismissBtn.type = 'button';
  dismissBtn.className = 'btn-ghost';
  dismissBtn.textContent = 'סגור';
  dismissBtn.addEventListener('click', hidePopupFallbackBanner);
  actionsEl.appendChild(dismissBtn);

  banner.classList.add('visible');
}

function testPopupPermission() {
  const statusEl = document.getElementById('popupTestStatus');
  let probe = null;
  try {
    probe = window.open('about:blank', 'shibutzit_popup_probe', computeTiledWindowFeatures(0, 1));
  } catch (_) {
    probe = null;
  }
  if (!probe || probe.closed) {
    if (statusEl) {
      statusEl.className = 'popup-test-status blocked';
      statusEl.textContent = 'חלונות קופצים חסומים בדפדפן — יש לאשר פופאפים בשורת הכתובת';
    }
    showToast('חלונות קופצים חסומים בדפדפן');
    return;
  }
  try { probe.close(); } catch (_) {}
  if (statusEl) {
    statusEl.className = 'popup-test-status ok';
    statusEl.textContent = 'פתיחת חלונות קופצים מאושרת ומוכנה לפעולה';
  }
  showToast('פתיחת חלונות קופצים מאושרת!');
}

function openSubstituteChat(name, threadId, absenceId, slotIndex) {
  const url = buildSubstituteChatUrl(name, threadId, absenceId);
  const winName = getChatWindowKey(name, threadId, absenceId);
  const features = computeTiledWindowFeatures(typeof slotIndex === 'number' ? slotIndex : 0, AUTO_OPEN_MAX_SLOTS);
  const win = window.open(url, winName, features);
  if (!win || win.closed) {
    showPopupFallbackBanner([{ candidate_name: name, thread_id: threadId, absence_code: absenceId }], absenceId);
    return false;
  }
  try { win.focus(); } catch (_) {}
  return true;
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
    box.innerHTML = '<b>יום ' + escapeHtml(dayHeb) + ':</b> אין סייעות שמוגדרות כזמינות ביום זה.';
  } else {
    const names = availSubs.map(s => escapeHtml(s.full_name) + ' (' + escapeHtml(s.neighborhood) + ')').join(', ');
    box.innerHTML = '<b>יום ' + escapeHtml(dayHeb) + ' — ' + availSubs.length + ' סייעות זמינות:</b> ' + names +
      '<br/><small>מיד לאחר פתיחת הקריאה יבוצע דירוג אוטומטי והודעת אישור תישלח ל-3 המדורגות הגבוהות ביותר.</small>';
  }
}

function openReportModal(prefillDate) {
  onGardenSelect();
  if (prefillDate) {
    const dateInput = document.getElementById('mDate');
    if (dateInput) dateInput.value = prefillDate;
  }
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
  const shouldAutoOpen = isAutoOpenEnabled();
  // Synchronously pre-open placeholder windows inside the click gesture to avoid popup blockers
  const placeholders = shouldAutoOpen ? preOpenChatPlaceholders(AUTO_OPEN_MAX_SLOTS) : [];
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
    if (!res.ok || data.error) {
      closePlaceholderWindows(placeholders);
      alert(data.error || ('שגיאה בפתיחת הקריאה (' + res.status + ')'));
      return;
    }

    const newThreads = data.outreach_threads || [];
    const absenceCode = (data.absence && data.absence.ticket_code) || '';
    const blockedThreads = [];

    if (shouldAutoOpen) {
      // Close any unused pre-opened placeholders
      for (let u = newThreads.length; u < placeholders.length; u++) {
        try {
          if (placeholders[u] && !placeholders[u].closed) placeholders[u].close();
        } catch (_) {}
      }

      newThreads.forEach((t, idx) => {
        const url = buildSubstituteChatUrl(t.candidate_name, t.thread_id, t.absence_code || absenceCode);
        const winKey = getChatWindowKey(t.candidate_name, t.thread_id, t.absence_code || absenceCode);
        if (idx < placeholders.length && placeholders[idx] && !placeholders[idx].closed) {
          try {
            placeholders[idx].name = winKey;
            placeholders[idx].location.replace(url);
            placeholders[idx].focus();
          } catch (_) {
            blockedThreads.push(t);
          }
        } else if (idx >= placeholders.length) {
          const extraWin = window.open(url, winKey, computeTiledWindowFeatures(idx, newThreads.length));
          if (!extraWin || extraWin.closed) {
            blockedThreads.push(t);
          } else {
            try { extraWin.focus(); } catch (_) {}
          }
        } else {
          blockedThreads.push(t);
        }
      });

      if (blockedThreads.length > 0) {
        showPopupFallbackBanner(blockedThreads, absenceCode);
      } else {
        hidePopupFallbackBanner();
      }
    }

    document.getElementById('mNotes').value = '';
    closeReportModal();
    const sentCount = newThreads.length;
    showToast('קריאה ' + absenceCode + ' נפתחה! בוצע דירוג אוטומטי ונשלחו הודעות ל-' + sentCount + ' סייעות מובילות');
    await refreshApp(true);
  } catch (err) {
    closePlaceholderWindows(placeholders);
    alert('שגיאה בפתיחת הקריאה: ' + err);
  } finally {
    btn.disabled = false;
  }
}

async function approvePartialOffer(threadId) {
  const res = await fetch('/api/outreach/approve', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ thread_id: threadId })
  });
  const data = await res.json();
  if (data.error) {
    alert(data.error);
    return;
  }
  showToast('השיבוץ אושר ונשלחה הודעת אישור לסייעת');
  await refreshApp(true);
}

async function rejectPartialOffer(threadId) {
  const res = await fetch('/api/outreach/reject', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ thread_id: threadId })
  });
  const data = await res.json();
  if (data.error) {
    alert(data.error);
    return;
  }
  showToast('ההצעה החלקית נדחתה — ההמתנה לשאר הסייעות נמשכת');
  await refreshApp(true);
}

async function sendEscalationReply(ticketId, candidateName) {
  if (!ticketId || sendingEscalations.has(ticketId)) return;
  const draftRaw = coordinatorReplyDrafts.has(ticketId)
    ? coordinatorReplyDrafts.get(ticketId)
    : '';
  const replyText = String(draftRaw || '').trim();
  if (!replyText) {
    showToast('יש לכתוב תשובה לפני השליחה');
    const ta = document.querySelector('[data-esc-textarea="' + ticketId.replace(/"/g, '') + '"]');
    if (ta) ta.focus();
    return;
  }

  sendingEscalations.add(ticketId);
  document.querySelectorAll('[data-esc-send="' + ticketId.replace(/"/g, '') + '"]').forEach(b => {
    b.disabled = true;
    b.textContent = 'שולח...';
  });

  try {
    const res = await fetch('/api/escalations/reply', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        ticket_id: ticketId,
        reply_text: replyText
      })
    });
    const data = await res.json();
    if (!res.ok || data.error) {
      showToast(data.error || ('שגיאה בשליחת התשובה (' + res.status + ')'));
      return;
    }
    coordinatorReplyDrafts.delete(ticketId);
    const firstName = String(candidateName || '').trim().split(/\s+/)[0] || '';
    showToast('התשובה נשלחה' + (firstName ? (' ל' + firstName) : '') + ' דרך שיבוצית');
    await refreshApp(true);
  } catch (_) {
    showToast('שגיאת רשת בשליחת התשובה. נסי שוב.');
  } finally {
    sendingEscalations.delete(ticketId);
    document.querySelectorAll('[data-esc-send="' + ticketId.replace(/"/g, '') + '"]').forEach(b => {
      b.disabled = false;
      b.textContent = 'שלח דרך שיבוצית';
    });
  }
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
  dirtyRosterMap.delete(String(subId));
  showToast('ימי הזמינות של ' + data.substitute.full_name + ' עודכנו');
  await refreshApp(true);
}

async function markAlertsRead() {
  await fetch('/api/notifications/read', { method: 'POST' });
  await refreshApp(true);
}

function renderNotifications(notifs) {
  const unreadCount = notifs.filter(n => !n.is_read).length;
  const badge = document.getElementById('notifBadge');
  if (badge) {
    badge.textContent = unreadCount;
    badge.classList.toggle('visible', unreadCount > 0);
  }
  const listEl = document.getElementById('notifList');
  if (!listEl) return;
  if (notifs.length === 0) {
    listEl.innerHTML = '<div class="notif-empty">אין התראות חדשות כרגע</div>';
    return;
  }
  listEl.innerHTML = notifs.slice(0, 8).map(n => {
    const cls = n.is_read ? '' : ' unread';
    const timeStr = formatRealTimestamp(n.created_at);
    return (
      '<div class="notif-item' + cls + '">' +
        '<div class="notif-item-title">' +
          '<span>' + escapeHtml(n.title) + '</span>' +
          (timeStr ? '<span class="notif-item-time">' + escapeHtml(timeStr) + '</span>' : '') +
        '</div>' +
        '<div>' + escapeHtml(n.message) + '</div>' +
      '</div>'
    );
  }).join('');
}

function renderKpis(data) {
  const absences = data.absences || [];
  const threads = data.outreach_threads || [];
  const subs = data.substitutes || [];

  const openOnly = absences.filter(a => a.status === 'OPEN').length;
  const inProgress = absences.filter(a => a.status === 'IN_PROGRESS').length;
  const unresolved = openOnly + inProgress;
  const activeChats = threads.filter(t => ['SENT', 'PENDING', 'QUESTION_ANSWERED', 'PARTIAL_OFFER', 'ESCALATED'].includes(t.status)).length;
  const filled = absences.filter(a => a.status === 'FILLED').length;

  document.getElementById('kpiOpen').textContent = unresolved;
  document.getElementById('kpiOpenSub').textContent = openOnly + ' חדשות · ' + inProgress + ' בטיפול';
  document.getElementById('kpiActiveChats').textContent = activeChats;
  document.getElementById('kpiFilled').textContent = filled;
  document.getElementById('kpiAvailableSubs').textContent = subs.length;

  const avgDays = subs.length > 0
    ? (subs.reduce((acc, s) => acc + (s.available_days || []).filter(d => WEEKDAYS_SUN_THU.some(w => w.full === d)).length, 0) / subs.length).toFixed(1)
    : '0';
  document.getElementById('kpiAvailableSubsSub').textContent = 'ממוצע ' + avgDays + " ימי א'–ה' לסייעת";

  const liveNavBadge = document.getElementById('navLiveCount');
  if (liveNavBadge) liveNavBadge.textContent = unresolved;
  const rosterNavBadge = document.getElementById('navRosterCount');
  if (rosterNavBadge) rosterNavBadge.textContent = subs.length;
}

function renderAbsenceCardHtml(a, allThreads, allEscalations, containerId) {
  const threads = allThreads.filter(t => t.absence_code === a.ticket_code);
  const threadByName = {};
  threads.forEach(t => { threadByName[t.candidate_name] = t; });

  const candidates = a.ranked_candidates || [];
  const excluded = a.excluded_candidates || [];
  const contactedSet = new Set(a.contacted_candidates || []);

  const statusText = {
    'OPEN': 'פתוחה',
    'IN_PROGRESS': 'בטיפול פעיל',
    'FILLED': 'שובצה בהצלחה'
  };
  const waStatusLabels = {
    'SENT': 'ממתין לתשובה',
    'PENDING': 'בבירור',
    'QUESTION_ANSWERED': 'נענתה שאלה',
    'PARTIAL_OFFER': 'זמינות חלקית',
    'CONFIRMED_ASSIGNED': 'שובצה',
    'DECLINED': 'סירבה',
    'CLOSED_FILLED': 'נסגר',
    'ESCALATED': 'הועבר לרכזת'
  };

  const reqPills = (a.requirements || []).map(r => '<span class="req-pill">' + escapeHtml(r) + '</span>').join('');
  const dayLabel = getAbsenceWeekday(a);
  const assignedHtml = a.assigned_candidate_name
    ? '<div class="assigned-banner">' +
        '<span>שובצה למשמרת: ' + escapeHtml(a.assigned_candidate_name) +
        (a.arrival_time ? ' · הגעה ב-' + escapeHtml(a.arrival_time) : ' · הגעה בזמן') + '</span>' +
      '</div>'
    : '';
  const noteHtml = a.notes
    ? '<div class="call-note"><b>דגש למשמרת:</b> ' + escapeHtml(a.notes) + '</div>'
    : '';

  const contactedCount = contactedSet.size || threads.length;
  let aiBannerText = '';
  if (candidates.length > 0) {
    const top = candidates[0];
    aiBannerText = 'פנייה אוטומטית נשלחה ל-<b>' + contactedCount + '</b> מועמדות מדורגות. ' +
      'התאמה מובילה: <b>' + escapeHtml(top.full_name) + '</b> עם ציון <b>' + escapeHtml(top.score) + '</b>' +
      (top.distance_km != null ? ' (' + escapeHtml(top.distance_km) + ' ק״מ מהגן).' : '.');
  } else if (excluded.length > 0) {
    aiBannerText = 'לא נמצאו מועמדות זמינות התואמות ליום ולשעות המשמרת (' + excluded.length + ' סוננו אוטומטית).';
  } else {
    aiBannerText = 'הקריאה פתוחה וממתינה לדירוג מועמדות.';
  }

  let rankedHtml = '';
  if (candidates.length > 0) {
    const expandKey = (containerId || 'calls') + '::' + (a.ticket_code || '');
    const isExpanded = expandedRankedCards.has(expandKey);
    const hasAnyContacted = candidates.some(c => Boolean(threadByName[c.full_name] || contactedSet.has(c.full_name)));
    const primaryCandidates = hasAnyContacted
      ? candidates.filter(c => Boolean(threadByName[c.full_name] || contactedSet.has(c.full_name)))
      : candidates.slice(0, 3);
    const hiddenCount = Math.max(0, candidates.length - primaryCandidates.length);
    const visibleCandidates = (isExpanded || hiddenCount === 0) ? candidates : primaryCandidates;

    rankedHtml = '<div class="rank-list">' + visibleCandidates.map((c, idx) => {
      const pal = getAvatarPalette(c.full_name);
      const bd = c.breakdown || {};
      const expScore = bd.experience_score != null ? bd.experience_score : 0;
      const distPenalty = bd.distance_penalty != null ? bd.distance_penalty : 0;
      const certBonus = bd.certification_bonus != null ? bd.certification_bonus : 0;
      const barWidth = Math.max(4, Math.min(100, Number(c.score) || 0));
      const tierCls = getScoreTierClass(c.score);

      const t = threadByName[c.full_name];
      const isContacted = Boolean(t || contactedSet.has(c.full_name));
      const stCode = t ? t.status : (contactedSet.has(c.full_name) ? 'SENT' : 'NONE');
      const stLabel = t
        ? (waStatusLabels[t.status] || t.status) + (t.arrival_time ? ' (' + t.arrival_time + ')' : '')
        : (contactedSet.has(c.full_name) ? 'נשלחה הודעה' : 'דורגה');

      const certsHtml = (c.certifications || []).map(cert => renderCertPillHtml(cert)).join('');
      const expHtml = c.experience_years != null ? '<span class="mini-pill exp">' + escapeHtml(c.experience_years) + ' שנות ניסיון</span>' : '';
      const distHtml = c.distance_km != null ? '<span class="mini-pill">' + escapeHtml(c.distance_km) + ' ק״מ</span>' : '';
      const tidAttr = t ? escapeHtml(t.thread_id || '') : '';
      const aidAttr = escapeHtml((t && t.absence_code) || a.ticket_code || '');
      const chatBtnCls = isContacted ? 'chat-launch-btn contacted' : 'chat-launch-btn ranked-only';
      const chatTitle = isContacted
        ? 'פתיחת שיחה פעילה עם ' + c.full_name
        : 'פתיחת שיחה חדשה עם ' + c.full_name + ' (דורגה, טרם נשלחה פנייה)';

      return (
        '<div class="rank-row">' +
          '<div class="cand-identity">' +
            '<span class="cand-avatar" style="background:' + pal.bg + '; color:' + pal.fg + ';">' +
              escapeHtml(getInitials(c.full_name)) +
              '<span class="cand-rank-dot">' + escapeHtml(c.rank) + '</span>' +
            '</span>' +
            '<div class="cand-info">' +
              '<div class="cand-name">' + escapeHtml(c.full_name) + '</div>' +
              '<div class="cand-phone">' + escapeHtml(c.phone_number || '') + (c.neighborhood ? ' · ' + escapeHtml(c.neighborhood) : '') + '</div>' +
              '<div class="cand-tags">' + expHtml + distHtml + certsHtml + '</div>' +
            '</div>' +
          '</div>' +
          '<div class="score-box">' +
            '<div class="score-top">' +
              '<span class="score-top-label">' +
                '<span>ציון התאמה</span>' +
                '<button type="button" class="score-info-btn" aria-label="הסבר נוסחת דירוג" aria-expanded="false" data-info-trigger="score">ⓘ</button>' +
              '</span>' +
              '<span class="score-value tier-' + tierCls + '">' + escapeHtml(c.score) + '</span>' +
            '</div>' +
            '<div class="score-bar-track"><div class="score-bar-fill score-' + tierCls + '" style="width:' + barWidth + '%;"></div></div>' +
            '<div class="score-breakdown">' +
              '<span>ניסיון ' + formatSignedScore(expScore, false) + '</span>' +
              '<span>מרחק ' + formatSignedScore(distPenalty, true) + '</span>' +
              '<span>הכשרות ' + formatSignedScore(certBonus, false) + '</span>' +
            '</div>' +
          '</div>' +
          '<span class="row-status-pill rs-' + escapeHtml(stCode) + '">' + escapeHtml(stLabel) + '</span>' +
          '<button type="button" class="' + chatBtnCls + '" title="' + escapeHtml(chatTitle) + '" aria-label="' + escapeHtml(chatTitle) + '" data-name="' + escapeHtml(c.full_name) + '" data-tid="' + tidAttr + '" data-aid="' + aidAttr + '" data-slot="' + idx + '">' +
            CHAT_ICON_SVG +
          '</button>' +
        '</div>'
      );
    }).join('') + '</div>';

    if (hiddenCount > 0) {
      rankedHtml += '<button type="button" class="rank-expand-btn" data-expand-card="' + escapeHtml(expandKey) + '">' +
        (isExpanded ? 'הסתר מדורגות' : 'הצג עוד ' + hiddenCount + ' מדורגות') +
        '</button>';
    }
  }

  let escalationsHtml = '';
  let decisionsHtml = '';
  if (a.status !== 'FILLED') {
    const openEscalations = (allEscalations || []).filter(esc =>
      isEscalationOpen(esc) && escalationMatchesAbsence(esc, a, allThreads)
    );
    escalationsHtml = openEscalations.map(esc => {
      const escId = String(esc.ticket_id || '');
      const candName = String(esc.candidate_name || '');
      const draftVal = coordinatorReplyDrafts.has(escId) ? coordinatorReplyDrafts.get(escId) : '';
      const previewText = formatCoordinatorReplyPreview(candName, draftVal);
      const isSending = sendingEscalations.has(escId);
      const reasonText = esc.question || '';
      return (
        '<div class="escalation-card" data-esc-card="' + escapeHtml(escId) + '">' +
          '<div class="escalation-head">' +
            '<div class="escalation-head-main">' +
              '<span class="escalation-title">פנייה פתוחה לרכזת · ' + escapeHtml(candName) + '</span>' +
              '<span class="escalation-ticket-pill">' + escapeHtml(escId) + '</span>' +
            '</div>' +
          '</div>' +
          '<div class="escalation-question">' +
            '<span class="escalation-question-label">שאלה / סיבה:</span>' +
            escapeHtml(reasonText) +
          '</div>' +
          '<textarea class="escalation-reply-area" rows="2" placeholder="כתבי תשובה לסייעת..." data-esc-textarea="' + escapeHtml(escId) + '" data-esc-candidate="' + escapeHtml(candName) + '">' + escapeHtml(draftVal) + '</textarea>' +
          '<div class="escalation-preview">' +
            '<span class="escalation-preview-label">תצוגה מקדימה לשיבוצית:</span>' +
            '<span data-esc-preview="' + escapeHtml(escId) + '">' + escapeHtml(previewText) + '</span>' +
          '</div>' +
          '<div class="escalation-actions">' +
            '<button type="button" class="btn-send-escalation" data-esc-send="' + escapeHtml(escId) + '" data-esc-candidate="' + escapeHtml(candName) + '"' + (isSending ? ' disabled' : '') + '>' +
              (isSending ? 'שולח...' : 'שלח דרך שיבוצית') +
            '</button>' +
          '</div>' +
        '</div>'
      );
    }).join('');

    const pendingDecisions = threads.filter(t => t.status === 'PARTIAL_OFFER' || t.status === 'ESCALATED');
    decisionsHtml = pendingDecisions.map(t => {
      const candMsgs = (t.messages || []).filter(m => m.sender === 'candidate');
      const lastText = candMsgs.length > 0 ? candMsgs[candMsgs.length - 1].text : '';
      const arrText = t.arrival_time ? ' · שעת הגעה מוצעת: <b>' + escapeHtml(t.arrival_time) + '</b>' : '';
      return (
        '<div class="decision-card">' +
          '<div class="decision-info">' +
            '<b>דורש החלטת רכזת — ' + escapeHtml(t.candidate_name) + '</b>' + arrText + '<br/>' +
            '<span>הודעה אחרונה: "' + escapeHtml(lastText) + '"</span>' +
          '</div>' +
          '<div class="decision-actions">' +
            '<button type="button" class="btn-approve-partial" data-tid="' + escapeHtml(t.thread_id) + '">אשר שיבוץ חלקי</button>' +
            '<button type="button" class="btn-reject-partial" data-tid="' + escapeHtml(t.thread_id) + '">דחה הצעה</button>' +
          '</div>' +
        '</div>'
      );
    }).join('');
  }

  const excludedHtml = excluded.length > 0
    ? '<div class="excluded-note"><b>סוננו אוטומטית:</b> ' +
      excluded.map(e => '<b>' + escapeHtml(e.candidate_name) + '</b> (' + escapeHtml(e.reason) + ')').join(' · ') +
      '</div>'
    : '';

  return (
    '<article class="call-card" data-ticket-code="' + escapeHtml(a.ticket_code || '') + '">' +
      '<div class="call-top">' +
        '<div>' +
          '<div class="call-title-row">' +
            '<h3>' + escapeHtml(a.garden_name) + '</h3>' +
            '<span class="ticket-pill">' + escapeHtml(a.ticket_code) + '</span>' +
          '</div>' +
          '<div class="call-chips">' +
            '<span class="meta-pill">' + escapeHtml((dayLabel ? 'יום ' + dayLabel + ' · ' : '') + (a.date || '')) + (a.shift_hours ? ' · ' + formatHoursRangeLtr(a.shift_hours) : '') + '</span>' +
            '<span class="meta-pill">נעדרת: ' + escapeHtml(a.absent_staff_member || 'סייעת קבועה') + '</span>' +
            reqPills +
          '</div>' +
          noteHtml +
        '</div>' +
        '<span class="status-pill status-' + escapeHtml(a.status) + '">' + escapeHtml(statusText[a.status] || a.status) + '</span>' +
      '</div>' +
      assignedHtml +
      '<div class="ai-hint-banner">' +
        '<span class="ai-hint-icon" aria-hidden="true">' + SPARK_ICON_SVG + '</span>' +
        '<span>' + aiBannerText + '</span>' +
      '</div>' +
      rankedHtml +
      escalationsHtml +
      decisionsHtml +
      excludedHtml +
    '</article>'
  );
}

function captureFocusedEscTextarea(container) {
  const active = document.activeElement;
  if (!active || !container || !container.contains(active)) return null;
  if (!active.matches || !active.matches('[data-esc-textarea]')) return null;
  return {
    ticketId: active.getAttribute('data-esc-textarea') || '',
    selectionStart: active.selectionStart,
    selectionEnd: active.selectionEnd
  };
}

function restoreFocusedEscTextarea(container, saved) {
  if (!saved || !saved.ticketId || !container) return;
  const selector = '[data-esc-textarea="' + saved.ticketId.replace(/"/g, '') + '"]';
  const nextTa = container.querySelector(selector);
  if (!nextTa) return;
  nextTa.focus();
  try {
    if (typeof saved.selectionStart === 'number' && typeof saved.selectionEnd === 'number') {
      nextTa.setSelectionRange(saved.selectionStart, saved.selectionEnd);
    }
  } catch (_) {}
}

function renderAbsenceList(containerId, absences, allThreads, allEscalations, emptyTitle, emptySub) {
  const container = document.getElementById(containerId);
  if (!container) return;
  const savedFocus = captureFocusedEscTextarea(container);
  if (absences.length === 0) {
    container.innerHTML =
      '<div class="empty-state">' +
        '<div style="font-size:16px; font-weight:700; color:var(--text-soft);">' + escapeHtml(emptyTitle) + '</div>' +
        '<div style="font-size:13.5px; margin-top:5px;">' + escapeHtml(emptySub) + '</div>' +
      '</div>';
    return;
  }
  container.innerHTML = absences.map(a => renderAbsenceCardHtml(a, allThreads, allEscalations, containerId)).join('');
  container.querySelectorAll('.chat-launch-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      openSubstituteChat(
        btn.getAttribute('data-name') || '',
        btn.getAttribute('data-tid') || '',
        btn.getAttribute('data-aid') || '',
        Number(btn.getAttribute('data-slot') || 0)
      );
    });
  });
  container.querySelectorAll('.btn-approve-partial').forEach(btn => {
    btn.addEventListener('click', () => approvePartialOffer(btn.getAttribute('data-tid') || ''));
  });
  container.querySelectorAll('.btn-reject-partial').forEach(btn => {
    btn.addEventListener('click', () => rejectPartialOffer(btn.getAttribute('data-tid') || ''));
  });
  container.querySelectorAll('[data-esc-textarea]').forEach(ta => {
    ta.addEventListener('input', () => {
      const escId = ta.getAttribute('data-esc-textarea') || '';
      const candName = ta.getAttribute('data-esc-candidate') || '';
      coordinatorReplyDrafts.set(escId, ta.value);
      const previewText = formatCoordinatorReplyPreview(candName, ta.value);
      document.querySelectorAll('[data-esc-preview="' + escId.replace(/"/g, '') + '"]').forEach(el => {
        el.textContent = previewText;
      });
    });
  });
  container.querySelectorAll('[data-esc-send]').forEach(btn => {
    btn.addEventListener('click', () => {
      sendEscalationReply(
        btn.getAttribute('data-esc-send') || '',
        btn.getAttribute('data-esc-candidate') || ''
      );
    });
  });
  container.querySelectorAll('.score-info-btn').forEach(btn => {
    btn.addEventListener('click', (evt) => {
      evt.stopPropagation();
      toggleScoreInfoPopover(btn);
    });
  });
  container.querySelectorAll('.rank-expand-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const key = btn.getAttribute('data-expand-card') || '';
      if (!key) return;
      if (expandedRankedCards.has(key)) {
        expandedRankedCards.delete(key);
      } else {
        expandedRankedCards.add(key);
      }
      renderAllViews(CURRENT_STATE, { preserveRosterInputs: true });
    });
  });
  restoreFocusedEscTextarea(container, savedFocus);
}

function renderLiveFilterBar(absences, allThreads, allEscalations) {
  const bar = document.getElementById('liveFilterBar');
  if (!bar) return;
  const searched = absences.filter(a => matchesAbsenceSearch(a, searchQuery));
  const activeAll = searched.filter(a => a.status === 'OPEN' || a.status === 'IN_PROGRESS');
  const decisionList = activeAll.filter(a => absenceNeedsDecision(a, allThreads, allEscalations));
  const awaitingList = activeAll.filter(a => !absenceNeedsDecision(a, allThreads, allEscalations));
  const filledList = searched.filter(a => a.status === 'FILLED');

  const chips = [
    { id: 'all', label: 'הכל', count: activeAll.length },
    { id: 'awaiting', label: 'ממתין לתשובה', count: awaitingList.length },
    { id: 'decision', label: 'דורש הכרעה', count: decisionList.length },
    { id: 'filled', label: 'שובץ', count: filledList.length }
  ];

  bar.innerHTML = chips.map(ch =>
    '<button type="button" class="filter-chip' + (liveFilter === ch.id ? ' active' : '') + '" data-live-filter="' + ch.id + '">' +
      '<span>' + escapeHtml(ch.label) + '</span>' +
      '<span class="filter-count">' + ch.count + '</span>' +
    '</button>'
  ).join('');

  bar.querySelectorAll('[data-live-filter]').forEach(btn => {
    btn.addEventListener('click', () => {
      liveFilter = btn.getAttribute('data-live-filter') || 'all';
      renderAllViews(CURRENT_STATE, { preserveRosterInputs: true });
    });
  });
}

function renderLiveUpdates(data) {
  const listEl = document.getElementById('liveUpdatesList');
  const countEl = document.getElementById('liveUpdatesCount');
  if (!listEl) return;

  const events = [];
  (data.notifications || []).forEach(n => {
    events.push({
      ts: n.created_at || '',
      dot: 'teal',
      title: 'שיבוץ נסגר · ' + (n.garden_name || '') + (n.candidate_name ? ' · ' + n.candidate_name : '')
    });
  });

  (data.escalations || []).forEach(esc => {
    if (esc.resolved_at) {
      events.push({
        ts: esc.resolved_at,
        dot: 'teal',
        title: 'תשובת רכזת נשלחה · ' + (esc.garden_name || '') + (esc.candidate_name ? ' · ' + esc.candidate_name : '')
      });
    } else if (isEscalationOpen(esc)) {
      events.push({
        ts: esc.created_at || '',
        dot: 'coral',
        title: 'פנייה פתוחה לרכזת · ' + (esc.garden_name || '') + (esc.candidate_name ? ' · ' + esc.candidate_name : '')
      });
    }
  });

  (data.outreach_threads || []).forEach(t => {
    const msgs = t.messages || [];
    if (msgs.length === 0) return;
    const last = msgs[msgs.length - 1];
    let label = 'פנייה נשלחה';
    let dotColor = 'violet';
    if (t.status === 'CONFIRMED_ASSIGNED') {
      label = 'אישרה שיבוץ';
      dotColor = 'teal';
    } else if (t.status === 'ESCALATED' || t.status === 'PARTIAL_OFFER') {
      label = t.status === 'PARTIAL_OFFER' ? 'הצעה חלקית' : 'הועבר לרכזת';
      dotColor = 'coral';
    } else if (t.status === 'DECLINED') {
      label = 'סירבה';
      dotColor = 'amber';
    } else if (last.sender === 'candidate') {
      label = 'תשובה התקבלה';
      dotColor = 'sky';
    }
    events.push({
      ts: last.timestamp || t.updated_at || t.created_at || '',
      dot: dotColor,
      title: label + ' · ' + (t.garden_name || '') + ' · ' + (t.candidate_name || '')
    });
  });

  events.sort((a, b) => String(b.ts).localeCompare(String(a.ts)));
  const totalCount = events.length;
  const shown = liveUpdatesExpanded ? events.slice(0, 12) : events.slice(0, LIVE_UPDATES_LIMIT);
  if (countEl) countEl.textContent = shown.length + (totalCount > shown.length ? ' מתוך ' + totalCount : '') + ' פריטים';

  if (shown.length === 0) {
    listEl.innerHTML = '<div style="font-size:13px; color:var(--muted); text-align:center; padding:12px 6px;">אין עדכונים חיים עדיין</div>';
    return;
  }

  let html = shown.map(ev => {
    const timeStr = formatRealTimestamp(ev.ts);
    return (
      '<div class="timeline-item">' +
        '<div class="timeline-rail">' +
          '<span class="timeline-dot ' + ev.dot + '"></span>' +
          '<span class="timeline-line"></span>' +
        '</div>' +
        '<div class="timeline-body">' +
          '<div class="timeline-row">' +
            '<div class="timeline-title" title="' + escapeHtml(ev.title) + '">' + escapeHtml(ev.title) + '</div>' +
            (timeStr ? '<span class="timeline-time">' + escapeHtml(timeStr) + '</span>' : '') +
          '</div>' +
        '</div>' +
      '</div>'
    );
  }).join('');

  if (totalCount > LIVE_UPDATES_LIMIT) {
    const remaining = Math.min(totalCount, 12) - LIVE_UPDATES_LIMIT;
    html += '<button type="button" class="timeline-toggle-btn" id="toggleLiveUpdatesBtn">' +
      (liveUpdatesExpanded ? 'צמצם עדכונים' : 'הצג עוד (' + remaining + ')') +
      '</button>';
  }

  listEl.innerHTML = html;
  const toggleBtn = document.getElementById('toggleLiveUpdatesBtn');
  if (toggleBtn) {
    toggleBtn.addEventListener('click', () => {
      liveUpdatesExpanded = !liveUpdatesExpanded;
      renderLiveUpdates(CURRENT_STATE);
    });
  }
}

function renderWeeklyCoverageChart(subs) {
  const chartEl = document.getElementById('weeklyCoverageChart');
  const capEl = document.getElementById('coverageCaption');
  if (!chartEl) return;

  const total = subs.length;
  const maxForScale = Math.max(total, 1);

  chartEl.innerHTML = WEEKDAYS_SUN_THU.map(day => {
    const count = subs.filter(s => (s.available_days || []).includes(day.full)).length;
    const pct = total > 0 ? Math.round((count / total) * 100) : 0;
    const heightPct = total > 0 ? Math.max(6, Math.round((count / maxForScale) * 100)) : 4;
    const colorCls = pct >= 80 ? '' : (pct >= 60 ? ' mid' : ' low');
    return (
      '<div class="cov-col" role="button" tabindex="0" data-cov-day="' + escapeHtml(day.full) + '" title="סינון מאגר ליום ' + escapeHtml(day.full) + ' (' + count + ' מתוך ' + total + ' סייעות, ' + pct + '%)">' +
        '<div class="cov-val">' + count + '</div>' +
        '<div class="cov-track">' +
          '<div class="cov-bar' + colorCls + '" style="height:' + heightPct + '%;"></div>' +
        '</div>' +
        '<div class="cov-day">' + escapeHtml(day.short) + '</div>' +
        '<div class="cov-pct">' + pct + '%</div>' +
      '</div>'
    );
  }).join('');

  chartEl.querySelectorAll('[data-cov-day]').forEach(col => {
    const goFilter = () => {
      const dayName = col.getAttribute('data-cov-day') || '';
      rosterDayFilter = dayName;
      switchView('roster');
      renderAllViews(CURRENT_STATE, { preserveRosterInputs: true });
    };
    col.addEventListener('click', goFilter);
    col.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        goFilter();
      }
    });
  });

  if (capEl) {
    capEl.textContent = "לחצי על יום לסינון מאגר הסייעות (מתוך " + total + ' במאגר)';
  }
}

function renderRosterFilterBar(subs) {
  const bar = document.getElementById('rosterFilterBar');
  if (!bar) return;

  const certSet = new Set();
  subs.forEach(s => (s.certifications || []).forEach(c => {
    if (c && String(c).trim()) certSet.add(String(c).trim());
  }));
  const certs = Array.from(certSet);

  const dayChipsHtml = '<button type="button" class="filter-chip compact' + (!rosterDayFilter ? ' active' : '') + '" data-rday="">כל הימים</button>' +
    WEEKDAYS_SUN_THU.map(d =>
      '<button type="button" class="filter-chip compact' + (rosterDayFilter === d.full ? ' active' : '') + '" data-rday="' + escapeHtml(d.full) + '">' + escapeHtml(d.short) + '</button>'
    ).join('');

  const certChipsHtml = '<button type="button" class="filter-chip compact' + (!rosterCertFilter ? ' active' : '') + '" data-rcert="">כל ההכשרות</button>' +
    certs.map(c =>
      '<button type="button" class="filter-chip compact' + (rosterCertFilter === c ? ' active' : '') + '" data-rcert="' + escapeHtml(c) + '">' + escapeHtml(c) + '</button>'
    ).join('');

  const clearHtml = (rosterDayFilter || rosterCertFilter)
    ? '<button type="button" class="btn-ghost" id="clearRosterFiltersBtn">נקה סינונים</button>'
    : '';

  bar.innerHTML =
    '<div class="roster-filter-group"><span class="roster-filter-label">יום זמינות:</span>' + dayChipsHtml + '</div>' +
    (certs.length > 0 ? '<div class="roster-filter-group"><span class="roster-filter-label">הכשרה:</span>' + certChipsHtml + '</div>' : '') +
    clearHtml;

  bar.querySelectorAll('[data-rday]').forEach(btn => {
    btn.addEventListener('click', () => {
      rosterDayFilter = btn.getAttribute('data-rday') || '';
      renderAllViews(CURRENT_STATE, { preserveRosterInputs: true });
    });
  });
  bar.querySelectorAll('[data-rcert]').forEach(btn => {
    btn.addEventListener('click', () => {
      rosterCertFilter = btn.getAttribute('data-rcert') || '';
      renderAllViews(CURRENT_STATE, { preserveRosterInputs: true });
    });
  });
  const clrBtn = document.getElementById('clearRosterFiltersBtn');
  if (clrBtn) {
    clrBtn.addEventListener('click', () => {
      rosterDayFilter = '';
      rosterCertFilter = '';
      renderAllViews(CURRENT_STATE, { preserveRosterInputs: true });
    });
  }
}

function isRosterRowDirty(subObj, selectedDaysSet) {
  const savedSet = new Set((subObj && subObj.available_days) || []);
  if (savedSet.size !== selectedDaysSet.size) return true;
  for (const d of selectedDaysSet) {
    if (!savedSet.has(d)) return true;
  }
  return false;
}

function renderRosterTable(subs) {
  const tbody = document.getElementById('rosterBody');
  if (!tbody) return;
  renderRosterFilterBar(subs);

  const filtered = subs.filter(s => {
    if (!matchesSubstituteSearch(s, searchQuery)) return false;
    if (rosterDayFilter && !(s.available_days || []).includes(rosterDayFilter)) return false;
    if (rosterCertFilter && !(s.certifications || []).includes(rosterCertFilter)) return false;
    return true;
  });

  if (filtered.length === 0) {
    tbody.innerHTML = '<tr><td colspan="12" style="text-align:center; color:var(--muted); padding:24px;">לא נמצאו סייעות התואמות לסינון או לחיפוש</td></tr>';
    return;
  }

  tbody.innerHTML = filtered.map(s => {
    const subKey = String(s.substitute_id);
    const savedDays = s.available_days || [];
    const activeDaysSet = dirtyRosterMap.has(subKey) ? dirtyRosterMap.get(subKey) : new Set(savedDays);
    const isDirty = isRosterRowDirty(s, activeDaysSet);

    const certsHtml = (s.certifications || []).length > 0
      ? (s.certifications || []).map(cert => renderCertPillHtml(cert)).join('')
      : '<span style="color:var(--muted); font-size:12px;">ללא</span>';

    const dayChecks = DAYS_ORDER.map(dayName => {
      const checked = activeDaysSet.has(dayName) ? ' checked' : '';
      return '<td class="day-cell"><input type="checkbox" class="roster-day-cb" data-sub-id="' + escapeHtml(subKey) + '" name="subDay-' + escapeHtml(subKey) +
        '" value="' + escapeHtml(dayName) + '"' + checked + ' /></td>';
    }).join('');
    return (
      '<tr data-roster-row="' + escapeHtml(subKey) + '">' +
        '<td><b>' + escapeHtml(s.full_name) + '</b><br/><small style="color:var(--muted);">' + escapeHtml(s.phone_number) + '</small></td>' +
        '<td>' + escapeHtml(s.neighborhood) + '</td>' +
        '<td>' + escapeHtml(s.experience_years) + ' שנים</td>' +
        '<td>' + certsHtml + '</td>' +
        '<td>' + formatHoursRangeLtr((s.available_start || '07:30') + '-' + (s.available_end || '15:00')) + '</td>' +
        dayChecks +
        '<td><button type="button" class="btn-save-row' + (isDirty ? ' is-dirty' : '') + '" data-save-sub="' + escapeHtml(subKey) + '"' + (isDirty ? '' : ' disabled') + '>שמור</button></td>' +
      '</tr>'
    );
  }).join('');

  tbody.querySelectorAll('.roster-day-cb').forEach(cb => {
    cb.addEventListener('change', () => {
      const subKey = cb.getAttribute('data-sub-id') || '';
      const subObj = subs.find(x => String(x.substitute_id) === subKey);
      const checkedNow = new Set(
        Array.from(tbody.querySelectorAll('input[name="subDay-' + subKey + '"]:checked')).map(el => el.value)
      );
      const dirty = isRosterRowDirty(subObj, checkedNow);
      if (dirty) {
        dirtyRosterMap.set(subKey, checkedNow);
      } else {
        dirtyRosterMap.delete(subKey);
      }
      const saveBtn = tbody.querySelector('[data-save-sub="' + subKey + '"]');
      if (saveBtn) {
        saveBtn.classList.toggle('is-dirty', dirty);
        saveBtn.disabled = !dirty;
      }
    });
  });

  tbody.querySelectorAll('[data-save-sub]').forEach(btn => {
    btn.addEventListener('click', () => {
      if (btn.disabled) return;
      saveSubDays(Number(btn.getAttribute('data-save-sub')));
    });
  });
}

function jumpToAbsenceRequest(ticketCode, status, needsDecision) {
  if (status === 'FILLED') {
    liveFilter = 'filled';
  } else if (liveFilter === 'filled') {
    liveFilter = 'all';
  } else if (liveFilter === 'decision' && !needsDecision) {
    liveFilter = 'all';
  } else if (liveFilter === 'awaiting' && needsDecision) {
    liveFilter = 'all';
  }
  switchView('live');
  renderAllViews(CURRENT_STATE, { preserveRosterInputs: true });

  requestAnimationFrame(() => {
    const liveContainer = document.getElementById('liveCallsContainer');
    if (!liveContainer) return;
    const card = liveContainer.querySelector('[data-ticket-code="' + ticketCode + '"]');
    if (!card) return;
    card.scrollIntoView({ behavior: 'smooth', block: 'center' });
    card.classList.remove('card-pulse');
    void card.offsetWidth;
    card.classList.add('card-pulse');
    setTimeout(() => card.classList.remove('card-pulse'), 2200);
  });
}

function renderWeeklyCalendar(data) {
  const grid = document.getElementById('weeklyCalendarGrid');
  if (!grid) return;
  const subs = data.substitutes || [];
  const absences = data.absences || [];
  const allThreads = data.outreach_threads || [];
  const allEscalations = data.escalations || [];

  // Browser local date (avoid UTC date shift)
  const now = new Date();
  const todayDow = now.getDay(); // 0 = Sun .. 6 = Sat
  const todayYmd = formatLocalYmd(now);
  const weekStart = new Date(now.getFullYear(), now.getMonth(), now.getDate() - todayDow);

  grid.innerHTML = WEEKDAYS_SUN_THU.map((day, idx) => {
    const colDate = new Date(weekStart.getFullYear(), weekStart.getMonth(), weekStart.getDate() + idx);
    const colYmd = formatLocalYmd(colDate);
    const isToday = (idx === todayDow);

    const availSubs = subs.filter(s => (s.available_days || []).includes(day.full));
    const dayAbsences = absences.filter(a => getAbsenceWeekday(a) === day.full);

    let colCls = 'cal-col';
    if (isToday) colCls += ' is-today';
    if (highlightedCalendarSub) {
      const hasSub = availSubs.some(s => s.full_name === highlightedCalendarSub);
      colCls += hasSub ? ' is-sub-match' : ' is-sub-dim';
    }

    const shiftsHtml = dayAbsences.length > 0
      ? dayAbsences.map(a => {
          const needsDec = absenceNeedsDecision(a, allThreads, allEscalations);
          let cls = 'cal-shift-card';
          if (a.status === 'FILLED') cls += ' filled';
          else if (needsDec) cls += ' decision';
          else if (a.status === 'IN_PROGRESS') cls += ' prog';
          if (a.date === todayYmd) cls += ' is-today-shift';

          const statusLbl = a.status === 'FILLED'
            ? ('שובצה: ' + (a.assigned_candidate_name || ''))
            : (needsDec ? 'דורש הכרעה' : (a.status === 'IN_PROGRESS' ? 'בטיפול פעיל' : 'פתוחה'));
          return (
            '<button type="button" class="' + cls + '" data-jump-ticket="' + escapeHtml(a.ticket_code || '') + '" data-jump-status="' + escapeHtml(a.status || '') + '" data-jump-decision="' + (needsDec ? '1' : '0') + '">' +
              '<b>' + escapeHtml(a.garden_name) + '</b> (' + escapeHtml(a.ticket_code) + ')<br/>' +
              '<span>' + escapeHtml(a.date || '') + (a.shift_hours ? ' · ' + formatHoursRangeLtr(a.shift_hours) : '') + '</span><br/>' +
              '<small>' + escapeHtml(statusLbl) + '</small>' +
            '</button>'
          );
        }).join('')
      : '<div style="font-size:12px; color:var(--muted);">אין קריאות משויכות ליום זה</div>';

    const subsHtml = availSubs.map(s => {
      const selCls = highlightedCalendarSub === s.full_name ? ' is-selected' : '';
      return '<button type="button" class="cal-sub-chip' + selCls + '" data-cal-sub="' + escapeHtml(s.full_name) + '">' + escapeHtml(s.full_name) + '</button>';
    }).join('');

    return (
      '<div class="' + colCls + '">' +
        '<div class="cal-head">' +
          '<div class="cal-head-title">' +
            '<h3>יום ' + escapeHtml(day.full) + '</h3>' +
            (isToday ? '<span class="today-pill">היום</span>' : '') +
          '</div>' +
          '<div class="cal-head-actions">' +
            '<span class="cal-avail-pill">' + availSubs.length + ' זמינות</span>' +
            '<button type="button" class="cal-add-btn" data-cal-date="' + escapeHtml(colYmd) + '" title="דיווח היעדרות ליום ' + escapeHtml(day.full) + ' (' + escapeHtml(colYmd) + ')" aria-label="דיווח היעדרות ליום ' + escapeHtml(day.full) + '">+</button>' +
          '</div>' +
        '</div>' +
        '<div>' +
          '<div class="cal-section-lbl">קריאות ומשמרות</div>' +
          '<div style="display:flex; flex-direction:column; gap:7px;">' + shiftsHtml + '</div>' +
        '</div>' +
        '<div style="margin-top:auto; padding-top:8px; border-top:1px solid var(--hairline);">' +
          '<div class="cal-section-lbl">זמינות במאגר (לחצי להדגשה)</div>' +
          '<div class="cal-sub-chips">' + (subsHtml || '<span style="font-size:11.5px; color:var(--muted);">אין</span>') + '</div>' +
        '</div>' +
      '</div>'
    );
  }).join('');

  grid.querySelectorAll('[data-cal-date]').forEach(btn => {
    btn.addEventListener('click', () => {
      openReportModal(btn.getAttribute('data-cal-date') || '');
    });
  });

  grid.querySelectorAll('[data-jump-ticket]').forEach(btn => {
    btn.addEventListener('click', () => {
      jumpToAbsenceRequest(
        btn.getAttribute('data-jump-ticket') || '',
        btn.getAttribute('data-jump-status') || '',
        btn.getAttribute('data-jump-decision') === '1'
      );
    });
  });

  grid.querySelectorAll('[data-cal-sub]').forEach(btn => {
    btn.addEventListener('click', () => {
      const subName = btn.getAttribute('data-cal-sub') || '';
      highlightedCalendarSub = (highlightedCalendarSub === subName) ? '' : subName;
      renderWeeklyCalendar(CURRENT_STATE);
    });
  });
}

const TEMPLATE_DAYS_SUN_FRI = ['ראשון', 'שני', 'שלישי', 'רביעי', 'חמישי', 'שישי'];

function wtPad2(n) {
  return String(n).padStart(2, '0');
}

function wtFormatIsoLocal(dt) {
  return dt.getFullYear() + '-' + wtPad2(dt.getMonth() + 1) + '-' + wtPad2(dt.getDate());
}

function wtFormatShortIl(dt) {
  return wtPad2(dt.getDate()) + '.' + wtPad2(dt.getMonth() + 1);
}

function wtFormatFullIl(dt) {
  return wtPad2(dt.getDate()) + '.' + wtPad2(dt.getMonth() + 1) + '.' + dt.getFullYear();
}

function wtFormatHoursLtr(hoursStr) {
  return String(hoursStr || '').trim().replace(/\s*-\s*/g, '–');
}

function wtNormalizeHoursKey(hoursStr) {
  return String(hoursStr || '').replace(/\s+/g, '').replace(/[–—]/g, '-');
}

function wtGetWeekStartSunday(offsetWeeks) {
  const now = new Date();
  const sun = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  sun.setDate(sun.getDate() - sun.getDay() + (Number(offsetWeeks || 0) * 7));
  return sun;
}

function wtExtractStaff(garden) {
  const staff = Array.isArray(garden && garden.staff_members) ? garden.staff_members : [];
  const assistantRaw = staff.find(s => String(s).includes('סייעת')) || '';
  const teacherRaw = staff.find(s => String(s).includes('גננת')) || '';
  const cleanName = txt => String(txt || '').replace(/\s*\([^)]*\)\s*/g, '').trim();
  return {
    assistantName: cleanName(assistantRaw) || 'לא הוגדרה סייעת קבועה',
    teacherName: cleanName(teacherRaw) || 'לא הוגדרה גננת'
  };
}

function shiftTemplateWeek(delta) {
  templateWeekOffset += delta;
  renderWeeklyTemplate(CURRENT_STATE);
}

function resetTemplateWeek() {
  templateWeekOffset = 0;
  renderWeeklyTemplate(CURRENT_STATE);
}

function renderWeeklyTemplate(data) {
  const tabsEl = document.getElementById('wtGardenTabs');
  const rangeEl = document.getElementById('wtWeekRange');
  const metaEl = document.getElementById('wtGardenMeta');
  const gridEl = document.getElementById('wtWeeklyGrid');
  if (!tabsEl || !gridEl) return;

  const safeData = data || {};
  const gardens = Array.isArray(safeData.gardens) ? safeData.gardens : [];
  const absences = Array.isArray(safeData.absences) ? safeData.absences : [];
  const shifts = Array.isArray(safeData.shifts) ? safeData.shifts : [];

  const sun = wtGetWeekStartSunday(templateWeekOffset);
  const fri = new Date(sun.getFullYear(), sun.getMonth(), sun.getDate() + 5);
  if (rangeEl) {
    rangeEl.innerHTML = 'שבוע: <span dir="ltr">' + wtFormatFullIl(sun) + ' – ' + wtFormatFullIl(fri) + '</span>';
  }

  if (gardens.length === 0) {
    tabsEl.innerHTML = '';
    if (metaEl) metaEl.innerHTML = '';
    gridEl.innerHTML = '<div class="wt-empty">לא נמצאו גנים במאגר להצגה.</div>';
    return;
  }

  const gardenNames = gardens.map(g => String(g.garden_name || '').trim()).filter(Boolean);
  if (!selectedTemplateGarden || gardenNames.indexOf(selectedTemplateGarden) === -1) {
    selectedTemplateGarden = gardenNames[0];
  }

  tabsEl.innerHTML = '';
  gardens.forEach(g => {
    const gName = String(g.garden_name || '').trim();
    if (!gName) return;
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'wt-garden-tab' + (gName === selectedTemplateGarden ? ' active' : '');
    btn.setAttribute('role', 'tab');
    btn.setAttribute('aria-selected', gName === selectedTemplateGarden ? 'true' : 'false');
    btn.textContent = gName;
    btn.addEventListener('click', () => {
      selectedTemplateGarden = gName;
      renderWeeklyTemplate(CURRENT_STATE);
    });
    tabsEl.appendChild(btn);
  });

  const activeGarden = gardens.find(g => String(g.garden_name || '').trim() === selectedTemplateGarden) || gardens[0];
  const staff = wtExtractStaff(activeGarden);
  const defaultHours = (activeGarden.default_start && activeGarden.default_end)
    ? (activeGarden.default_start + '-' + activeGarden.default_end)
    : '08:00-14:00';

  if (metaEl) {
    const parts = [
      '<span><strong>גננת:</strong> ' + escapeHtml(staff.teacherName) + '</span>',
      '<span><strong>סייעת קבועה:</strong> ' + escapeHtml(staff.assistantName) + '</span>',
      '<span><strong>שעות פעילות רגילות (א\'–ה\'):</strong> <span dir="ltr">' + escapeHtml(wtFormatHoursLtr(defaultHours)) + '</span></span>'
    ];
    if (activeGarden.address) {
      parts.push('<span><strong>כתובת:</strong> ' + escapeHtml(activeGarden.address) + '</span>');
    }
    metaEl.innerHTML = parts.join('');
  }

  const todayIso = wtFormatIsoLocal(new Date());
  const colsHtml = [];

  for (let idx = 0; idx < 6; idx++) {
    const dayDate = new Date(sun.getFullYear(), sun.getMonth(), sun.getDate() + idx);
    const iso = wtFormatIsoLocal(dayDate);
    const isToday = (iso === todayIso);
    const isFriday = (idx === 5);

    const dayAbsences = absences.filter(a =>
      String(a.garden_name || '').trim() === selectedTemplateGarden &&
      String(a.date || '').trim() === iso
    );
    const dayShifts = shifts.filter(s =>
      String(s.garden_name || '').trim() === selectedTemplateGarden &&
      String(s.shift_date || '').trim() === iso
    );

    const entries = [];
    const coveredHours = new Set();

    dayAbsences.forEach(a => {
      const hours = a.shift_hours || ((a.start_time && a.end_time) ? (a.start_time + '-' + a.end_time) : '');
      const hKey = wtNormalizeHoursKey(hours);
      if (hKey) coveredHours.add(hKey);
      const absentName = String(a.absent_staff_member || '').trim();
      entries.push({
        status: String(a.status || '').toUpperCase(),
        assignedName: String(a.assigned_candidate_name || '').trim(),
        hours: hours,
        absentName: absentName,
        isTeacherAbsent: absentName.includes('גננת'),
        ticketCode: String(a.ticket_code || '').trim(),
        arrivalTime: String(a.arrival_time || '').trim()
      });
    });

    dayShifts.forEach(s => {
      const hours = String(s.shift_hours || '').trim();
      const hKey = wtNormalizeHoursKey(hours);
      if (hKey && coveredHours.has(hKey)) return;
      entries.push({
        status: String(s.status || '').toUpperCase(),
        assignedName: String(s.assigned_candidate || '').trim(),
        hours: hours,
        absentName: '',
        isTeacherAbsent: false,
        ticketCode: '',
        arrivalTime: String(s.arrival_time || '').trim()
      });
    });

    let bodyHtml = '';
    if (entries.length === 0) {
      if (isFriday) {
        bodyHtml =
          '<div class="wt-cell wt-cell-friday">' +
            '<span class="wt-cell-badge">ללא משמרת בשישי</span>' +
            '<div class="wt-staff-name">' + escapeHtml(staff.assistantName) + '</div>' +
            '<div class="wt-cell-detail">אין משמרת רשומה במאגר ליום זה</div>' +
          '</div>';
      } else {
        bodyHtml =
          '<div class="wt-cell wt-cell-regular">' +
            '<span class="wt-cell-badge">סייעת קבועה</span>' +
            '<div class="wt-staff-name">' + escapeHtml(staff.assistantName) + '</div>' +
            '<div class="wt-cell-detail">שעות: <span class="wt-hours" dir="ltr">' + escapeHtml(wtFormatHoursLtr(defaultHours)) + '</span></div>' +
          '</div>';
      }
    } else {
      bodyHtml = entries.map(entry => {
        const isFilled = Boolean(entry.assignedName) || entry.status === 'FILLED' || entry.status === 'ASSIGNED';
        const cellClass = isFilled ? 'wt-cell-sub' : 'wt-cell-pending';
        let badge = '';
        if (entry.isTeacherAbsent) {
          badge = isFilled ? 'החלפת גננת' : 'היעדרות גננת';
        } else {
          badge = isFilled ? 'סייעת מחליפה' : 'ממתינה למחליפה';
        }
        const headline = isFilled ? (entry.assignedName || 'שובצה מחליפה') : 'טרם שובצה מחליפה';
        const lines = [];
        if (entry.hours) {
          lines.push('<div class="wt-cell-detail">' + (isFilled ? 'שעות החלפה: ' : 'שעות נדרשות: ') + '<span class="wt-hours" dir="ltr">' + escapeHtml(wtFormatHoursLtr(entry.hours)) + '</span></div>');
        }
        if (entry.absentName) {
          lines.push('<div class="wt-cell-detail">נעדרת: ' + escapeHtml(entry.absentName) + '</div>');
        }
        if (entry.ticketCode) {
          lines.push('<div class="wt-cell-detail">קריאה: <span dir="ltr">' + escapeHtml(entry.ticketCode) + '</span></div>');
        }
        if (entry.arrivalTime) {
          lines.push('<div class="wt-cell-detail">שעת הגעה: <span dir="ltr">' + escapeHtml(entry.arrivalTime) + '</span></div>');
        }
        const alertHtml = entry.isTeacherAbsent
          ? '<div class="wt-teacher-alert">⚠️ מציאת סייעת מחליפה מותנית באישור רשמי מהפיקוח.</div>'
          : '';

        return (
          '<div class="wt-cell ' + cellClass + '">' +
            '<span class="wt-cell-badge">' + escapeHtml(badge) + '</span>' +
            '<div class="wt-staff-name">' + escapeHtml(headline) + '</div>' +
            lines.join('') +
            alertHtml +
          '</div>'
        );
      }).join('');
    }

    colsHtml.push(
      '<div class="wt-day-col' + (isToday ? ' is-today' : '') + '">' +
        '<div class="wt-day-header">' +
          '<span class="wt-day-name">' + TEMPLATE_DAYS_SUN_FRI[idx] + (isToday ? '<span class="wt-today-badge">היום</span>' : '') + '</span>' +
          '<span class="wt-day-date" dir="ltr">' + wtFormatShortIl(dayDate) + '</span>' +
        '</div>' +
        bodyHtml +
      '</div>'
    );
  }

  gridEl.innerHTML = colsHtml.join('');
}

(function bindWeeklyTemplateControls() {
  const prevBtn = document.getElementById('wtPrevWeekBtn');
  const currentBtn = document.getElementById('wtCurrentWeekBtn');
  const nextBtn = document.getElementById('wtNextWeekBtn');
  if (prevBtn) prevBtn.addEventListener('click', () => shiftTemplateWeek(-1));
  if (currentBtn) currentBtn.addEventListener('click', () => resetTemplateWeek());
  if (nextBtn) nextBtn.addEventListener('click', () => shiftTemplateWeek(1));
})();

function renderAllViews(data, opts) {
  const options = opts || {};
  const absences = data.absences || [];
  const allThreads = data.outreach_threads || [];
  const allEscalations = data.escalations || [];
  const notifs = data.notifications || [];
  const subs = data.substitutes || [];

  renderKpis(data);
  renderNotifications(notifs);
  renderLiveUpdates(data);
  renderWeeklyCoverageChart(subs);
  renderWeeklyCalendar(data);
  renderWeeklyTemplate(data);
  renderLiveFilterBar(absences, allThreads, allEscalations);

  const filteredDashboard = absences.filter(a => matchesAbsenceSearch(a, searchQuery));
  renderAbsenceList(
    'callsContainer',
    filteredDashboard,
    allThreads,
    allEscalations,
    searchQuery ? 'לא נמצאו קריאות התואמות לחיפוש' : 'אין קריאות היעדרות פתוחות כרגע',
    searchQuery ? 'נסי לנקות את החיפוש או להקליד שם גן, סייעת או קוד קריאה אחר' : 'לחצי על "+ דיווח היעדרות" למעלה — המערכת תדרג אוטומטית ותפנה ל-3 המובילות'
  );

  const searchedAbsences = absences.filter(a => matchesAbsenceSearch(a, searchQuery));
  let liveFiltered = [];
  if (liveFilter === 'filled') {
    liveFiltered = searchedAbsences.filter(a => a.status === 'FILLED');
  } else {
    const activeOnes = searchedAbsences.filter(a => a.status === 'OPEN' || a.status === 'IN_PROGRESS');
    if (liveFilter === 'decision') {
      liveFiltered = activeOnes.filter(a => absenceNeedsDecision(a, allThreads, allEscalations));
    } else if (liveFilter === 'awaiting') {
      liveFiltered = activeOnes.filter(a => !absenceNeedsDecision(a, allThreads, allEscalations));
    } else {
      liveFiltered = activeOnes;
    }
  }
  renderAbsenceList(
    'liveCallsContainer',
    liveFiltered,
    allThreads,
    allEscalations,
    searchQuery ? 'אין קריאות התואמות לחיפוש' : 'אין קריאות בקטגוריה זו כרגע',
    'ניתן לעבור לסינון אחר או לפתוח קריאה חדשה'
  );

  const rosterSection = document.getElementById('viewRoster');
  const active = document.activeElement;
  const editingRoster = options.preserveRosterInputs && active && rosterSection && rosterSection.contains(active) && active.tagName === 'INPUT';
  if (!editingRoster) {
    renderRosterTable(subs);
  }
}

function computeStateSignature(data) {
  return JSON.stringify({
    a: (data.absences || []).map(x => [x.ticket_code, x.status, x.assigned_candidate_name, x.arrival_time, (x.ranked_candidates || []).length]),
    t: (data.outreach_threads || []).map(x => [x.thread_id, x.status, x.arrival_time, (x.messages || []).length]),
    e: (data.escalations || []).map(x => [x.ticket_id, x.status, x.resolved_at || '']),
    n: (data.notifications || []).map(x => [x.notification_id, x.is_read]),
    s: (data.substitutes || []).map(x => [x.substitute_id, (x.available_days || []).join(',')])
  });
}

async function refreshApp(forceRender) {
  try {
    const res = await fetch('/api/state');
    if (!res.ok) {
      setSyncStatus(false);
      return;
    }
    const data = await res.json();
    setSyncStatus(true);
    if (data.gardens && data.gardens.length > 0) GARDENS = data.gardens;
    if (data.substitutes && data.substitutes.length > 0) SUBSTITUTES = data.substitutes;
    CURRENT_STATE = data;

    const sig = computeStateSignature(data);
    if (forceRender || sig !== lastStateSignature) {
      lastStateSignature = sig;
      renderAllViews(data, { preserveRosterInputs: !forceRender });
    }
  } catch (_) {
    setSyncStatus(false);
  }
}

// Silent live polling that preserves active sidebar tab, search text, open modal, and open popover
setInterval(() => {
  refreshApp(false);
}, 2500);

document.addEventListener('click', (evt) => {
  const scorePop = document.getElementById('scoreInfoPopover');
  if (scorePop && scorePop.classList.contains('open')) {
    if (!scorePop.contains(evt.target) && (!activeScoreInfoTrigger || !activeScoreInfoTrigger.contains(evt.target))) {
      closeScoreInfoPopover();
    }
  }
});

document.addEventListener('keydown', (evt) => {
  if (evt.key === 'Escape') {
    closeScoreInfoPopover();
    const pop = document.getElementById('notifPopover');
    if (pop) pop.classList.remove('open');
    const modal = document.getElementById('reportModal');
    if (modal && modal.classList.contains('open')) closeReportModal();
  }
});

// Wire static UI controls cleanly without inline onclick handlers
document.querySelectorAll('.nav-item[data-view]').forEach(btn => {
  btn.addEventListener('click', () => switchView(btn.getAttribute('data-view') || 'dashboard'));
});
const searchClearBtnEl = document.getElementById('searchClearBtn');
if (searchClearBtnEl) searchClearBtnEl.addEventListener('click', clearSearch);
const notifBellBtnEl = document.getElementById('notifBellBtn');
if (notifBellBtnEl) notifBellBtnEl.addEventListener('click', toggleNotifPopover);
const notifPopoverEl = document.getElementById('notifPopover');
if (notifPopoverEl) notifPopoverEl.addEventListener('click', (e) => e.stopPropagation());
const markReadBtnEl = document.getElementById('markReadBtn');
if (markReadBtnEl) markReadBtnEl.addEventListener('click', markAlertsRead);
const openReportBtnEl = document.getElementById('openReportBtn');
if (openReportBtnEl) openReportBtnEl.addEventListener('click', () => openReportModal());
const refreshLiveBtnEl = document.getElementById('refreshLiveBtn');
if (refreshLiveBtnEl) refreshLiveBtnEl.addEventListener('click', () => refreshApp(true));
const reportModalEl = document.getElementById('reportModal');
if (reportModalEl) reportModalEl.addEventListener('click', (e) => { if (e.target === reportModalEl) closeReportModal(); });
const closeModalXBtnEl = document.getElementById('closeModalXBtn');
if (closeModalXBtnEl) closeModalXBtnEl.addEventListener('click', closeReportModal);
const cancelReportBtnEl = document.getElementById('cancelReportBtn');
if (cancelReportBtnEl) cancelReportBtnEl.addEventListener('click', closeReportModal);
const submitReportBtnEl = document.getElementById('submitReportBtn');
if (submitReportBtnEl) submitReportBtnEl.addEventListener('click', submitReport);

const testPopupsBtn = document.getElementById('testPopupsBtn');
if (testPopupsBtn) {
  testPopupsBtn.addEventListener('click', testPopupPermission);
}

loadPrefs();
refreshApp(true);
</script>
</body>
</html>
"""


def _build_app_html() -> str:
    store = get_default_store()
    weights = ScoringWeights()
    weights_payload = {
        "experience_weight": weights.experience_weight,
        "distance_penalty_weight": weights.distance_penalty_weight,
        "delay_penalty_per_minute": weights.delay_penalty_per_minute,
        "certification_match_bonus": weights.certification_match_bonus,
        "base_score": weights.base_score,
    }
    gardens_json = json.dumps(_get_gardens_catalog(), ensure_ascii=False).replace("</", "<\\/")
    subs_json = json.dumps(store.list_substitutes(), ensure_ascii=False).replace("</", "<\\/")
    weights_json = json.dumps(weights_payload, ensure_ascii=False).replace("</", "<\\/")
    return (
        APP_HTML_TEMPLATE
        .replace("__GARDEN_OPTIONS__", _render_garden_options_html())
        .replace("__SUBSTITUTE_PORTAL_PATH__", SUBSTITUTE_PORTAL_PATH)
        .replace("__SCORING_WEIGHTS_JSON__", weights_json)
        .replace("__INITIAL_GARDENS_JSON__", gardens_json)
        .replace("__INITIAL_SUBSTITUTES_JSON__", subs_json)
    )


def _format_coordinator_reply_message(candidate_name: str, reply_text: str) -> str:
    """Format coordinator reply naturally in Hebrew without duplicating greetings or exposing ticket IDs."""
    clean_reply = (reply_text or "").strip()
    if clean_reply.startswith("היי") or clean_reply.startswith("לגבי שאלתך"):
        return clean_reply
    parts = (candidate_name or "").strip().split()
    first_name = parts[0] if parts else ""
    if first_name:
        return f"היי {first_name}, לגבי שאלתך — הרכזת ענתה:\n{clean_reply}"
    return f"לגבי שאלתך — הרכזת ענתה:\n{clean_reply}"


def _find_matching_thread_for_escalation(
    store: LiveDataStore,
    escalation: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """Locate the outreach thread corresponding to an escalation record."""
    explicit_tid = str(escalation.get("thread_id") or "").strip()
    if explicit_tid:
        found = store.get_outreach_thread(explicit_tid)
        if found is not None:
            return found

    cand_name = str(escalation.get("candidate_name") or "").strip()
    garden_name = store.resolve_garden_name(str(escalation.get("garden_name") or ""))
    shift_date = str(escalation.get("shift_date") or "").strip()
    explicit_abs = str(escalation.get("absence_code") or "").strip()

    candidates: List[Dict[str, Any]] = []
    for thread in store.list_outreach_threads():
        if (
            str(thread.get("candidate_name") or "").strip() == cand_name
            and store.resolve_garden_name(str(thread.get("garden_name") or "")) == garden_name
            and str(thread.get("shift_date") or "").strip() == shift_date
        ):
            candidates.append(thread)

    if not candidates:
        return None
    if explicit_abs:
        exact_abs = [t for t in candidates if t.get("absence_code") == explicit_abs]
        if exact_abs:
            candidates = exact_abs
    active_statuses = {"ESCALATED", "PENDING", "QUESTION_ANSWERED", "SENT", "PARTIAL_OFFER"}
    active_candidates = [t for t in candidates if t.get("status") in active_statuses]
    pool = active_candidates if active_candidates else candidates
    pool.sort(key=lambda x: str(x.get("updated_at") or x.get("created_at") or ""), reverse=True)
    return pool[0]


def _reply_to_escalation_by_coordinator(
    ticket_id: str,
    reply_text: str,
) -> Dict[str, Any]:
    """Validate, send coordinator reply into substitute thread, and resolve escalation ticket."""
    clean_ticket = (ticket_id or "").strip()
    clean_reply = (reply_text or "").strip()
    if not clean_ticket:
        raise ValueError("חסר מזהה פנייה (ticket_id).")
    if not clean_reply:
        raise ValueError("יש להזין תוכן תשובה לסייעת.")

    store = get_default_store()
    store.reload_if_changed()

    target_esc = next(
        (e for e in store._escalations if str(e.get("ticket_id") or "").strip() == clean_ticket),
        None,
    )
    if target_esc is None:
        raise KeyError(f"הפנייה '{clean_ticket}' לא נמצאה במערכת.")

    esc_status = str(target_esc.get("status") or "OPEN").upper()
    if esc_status not in ("OPEN", "PENDING", "ESCALATED", "UNRESOLVED"):
        raise ValueError("הפנייה כבר נענתה ונסגרה.")

    matched_thread = _find_matching_thread_for_escalation(store, target_esc)
    if matched_thread is None:
        raise KeyError(f"לא נמצא שרשור שיחה מתאים עבור הפנייה '{clean_ticket}'.")

    thread_id = str(matched_thread["thread_id"])
    outgoing_msg = _format_coordinator_reply_message(
        candidate_name=str(target_esc.get("candidate_name") or matched_thread.get("candidate_name") or ""),
        reply_text=clean_reply,
    )

    current_status = str(matched_thread.get("status") or "").upper()
    new_thread_status: Optional[str] = None
    if current_status in ("SENT", "PENDING", "QUESTION_ANSWERED", "ESCALATED"):
        new_thread_status = "QUESTION_ANSWERED"

    updated_thread = store.append_outreach_message(
        thread_id=thread_id,
        sender="bot",
        text=outgoing_msg,
        new_status=new_thread_status,
    )

    now_iso = datetime.datetime.now().isoformat(timespec="seconds")
    esc_ref = next(
        (e for e in store._escalations if str(e.get("ticket_id") or "").strip() == clean_ticket),
        None,
    )
    resolved_esc: Dict[str, Any] = {}
    if esc_ref is not None:
        esc_ref["status"] = "RESOLVED"
        esc_ref["coordinator_reply"] = clean_reply
        esc_ref["resolved_at"] = now_iso
        esc_ref["thread_id"] = thread_id
        if matched_thread.get("absence_code"):
            esc_ref["absence_code"] = matched_thread["absence_code"]
        store._persist_if_configured()
        resolved_esc = dict(esc_ref)

    return {
        "ok": True,
        "escalation": resolved_esc,
        "thread": updated_thread,
        "outgoing_message": outgoing_msg,
        "bot_reply": outgoing_msg,
    }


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
        path = self.path.split("?", 1)[0]
        if path == "/" or path.startswith("/index"):
            raw = _build_app_html().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        elif path == SUBSTITUTE_PORTAL_PATH:
            from source.whatsapp_portal import build_whatsapp_html
            wa_bytes = build_whatsapp_html().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(wa_bytes)))
            self.end_headers()
            self.wfile.write(wa_bytes)
        elif path == "/api/state":
            store = get_default_store()
            self._send_json(
                {
                    "gardens": _get_gardens_catalog(),
                    "substitutes": store.list_substitutes(),
                    "absences": store.list_absence_requests(),
                    "shifts": store.list_shifts(),
                    "outreach_threads": store.list_outreach_threads(),
                    "notifications": store.list_notifications(),
                    "escalations": store.list_escalations(),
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
            elif self.path == "/api/outreach/approve":
                result = approve_partial_offer_by_coordinator(
                    thread_id=body.get("thread_id", ""),
                )
                self._send_json(result)
            elif self.path == "/api/outreach/reject":
                result = reject_partial_offer_by_coordinator(
                    thread_id=body.get("thread_id", ""),
                )
                self._send_json(result)
            elif self.path == "/api/substitutes/availability":
                updated = get_default_store().update_substitute_availability(
                    substitute_id=int(body["substitute_id"]),
                    available_days=body.get("available_days", []),
                )
                self._send_json({"substitute": updated})
            elif self.path == "/api/escalations/reply":
                ticket_id = (
                    body.get("ticket_id")
                    or body.get("ticket_code")
                    or body.get("escalation_id")
                    or ""
                )
                result = _reply_to_escalation_by_coordinator(
                    ticket_id=str(ticket_id),
                    reply_text=str(body.get("reply_text") or ""),
                )
                self._send_json(result)
            elif self.path == "/api/notifications/read":
                get_default_store().mark_notifications_read()
                self._send_json({"ok": True})
            else:
                self._send_json({"error": "Unknown endpoint"}, status=404)
        except KeyError as exc:
            err_msg = exc.args[0] if exc.args else str(exc)
            self._send_json({"error": str(err_msg)}, status=404)
        except Exception as exc:
            self._send_json({"error": str(exc)}, status=400)


def main() -> None:
    set_default_store(LiveDataStore(json_path="data/app_state.json", auto_load=True))
    port = 8501
    server = HTTPServer(("127.0.0.1", port), CoordinatorAppHandler)
    host, bound_port = server.server_address[0], server.server_address[1]
    coordinator_url = f"http://{host}:{bound_port}/"
    substitute_url = f"http://{host}:{bound_port}{SUBSTITUTE_PORTAL_PATH}"
    print(f"Coordinator URL: {coordinator_url}")
    print(f"Standalone Substitute URL: {substitute_url}")
    print("Press Ctrl+C in the terminal to stop the app.")
    threading.Timer(0.6, lambda: webbrowser.open(coordinator_url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nCoordinator App stopped.")
        server.server_close()


if __name__ == "__main__":
    main()