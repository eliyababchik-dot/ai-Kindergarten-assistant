"""
Dedicated Standalone Mobile Substitute Chat Portal (/whatsapp).
Connects to the shared LiveDataStore via GET /api/state and POST /api/whatsapp/reply.
Supports locked single-substitute "App Mode" via ?name=<encoded_full_name>
and optional ?thread_id= / ?absence_id= query parameters.
"""

WHATSAPP_HTML = r"""<!DOCTYPE html>
<html lang="he" dir="rtl">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <title>שיבוצית — צ׳אט סייעות</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Assistant:wght@400;600;700&family=Gveret+Levin&display=swap" rel="stylesheet" />
  <style>
    :root {
      --primary: #149A83;
      --primary-dark: #0F7F6C;
      --primary-soft: #E6F7F4;
      --cta: #F47852;
      --cta-soft: #FFF1EC;
      --sky: #2FAEE5;
      --sky-soft: #EAF6FD;
      --violet: #9A7BE8;
      --violet-soft: #F3EEFC;
      --amber: #F6B74C;
      --amber-soft: #FEF7E8;
      --bubble-out: #D9FDD3;
      --bubble-in: #FFFFFF;
      --canvas-bg: #F3EFEA;
      --text: #1B2733;
      --text-soft: #4A5B6C;
      --muted: #728292;
      --hairline: rgba(27, 39, 51, 0.08);
      --shadow-card: 0 20px 56px rgba(27, 39, 51, 0.14), 0 4px 16px rgba(27, 39, 51, 0.06);
      --shadow-bubble: 0 1px 2px rgba(27, 39, 51, 0.09);
      --radius-pill: 999px;
    }

    * {
      box-sizing: border-box;
      margin: 0;
      padding: 0;
      -webkit-tap-highlight-color: transparent;
    }

    html, body {
      width: 100%;
      height: 100%;
      font-family: 'Assistant', system-ui, -apple-system, sans-serif;
      color: var(--text);
      overflow: hidden;
    }

    body {
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 18px;
      background:
        radial-gradient(circle at 86% 12%, rgba(20, 154, 131, 0.13), transparent 38%),
        radial-gradient(circle at 14% 16%, rgba(47, 174, 229, 0.14), transparent 38%),
        radial-gradient(circle at 82% 86%, rgba(244, 120, 82, 0.11), transparent 40%),
        radial-gradient(circle at 18% 84%, rgba(154, 123, 232, 0.12), transparent 40%),
        linear-gradient(135deg, #F3FBF8 0%, #F1F8FE 36%, #FFF7F2 72%, #F6F2FE 100%);
    }

    button, input, textarea, select {
      font-family: 'Assistant', system-ui, -apple-system, sans-serif;
    }

    /* ================= Mobile App Shell ================= */
    .app-frame {
      width: 100%;
      max-width: 440px;
      height: min(820px, calc(100vh - 36px));
      height: min(820px, calc(100dvh - 36px));
      display: flex;
      flex-direction: column;
      background: var(--canvas-bg);
      border-radius: 26px;
      border: 1px solid rgba(255, 255, 255, 0.72);
      box-shadow: var(--shadow-card);
      overflow: hidden;
      position: relative;
    }

    /* ================= Sticky Teal Header ================= */
    .app-header {
      flex-shrink: 0;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      padding: 12px 14px;
      background: linear-gradient(135deg, #149A83 0%, #108A75 100%);
      color: #FFFFFF;
      box-shadow: 0 3px 14px rgba(15, 127, 108, 0.22);
      position: sticky;
      top: 0;
      z-index: 20;
    }

    .brand-group {
      display: flex;
      align-items: center;
      gap: 10px;
      min-width: 0;
    }

    .logo-circle {
      width: 40px;
      height: 40px;
      border-radius: 50%;
      background: #FFFFFF;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
      box-shadow: 0 3px 10px rgba(0, 0, 0, 0.12);
    }

    .brand-text {
      min-width: 0;
    }

    .brand-title {
      font-family: 'Gveret Levin', cursive;
      font-weight: 400;
      font-size: 23px;
      line-height: 1.05;
      color: #FFFFFF;
      letter-spacing: 0.2px;
    }

    .brand-sub {
      display: flex;
      align-items: center;
      gap: 5px;
      font-size: 11.5px;
      font-weight: 600;
      color: rgba(255, 255, 255, 0.92);
      margin-top: 2px;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .conn-dot {
      width: 7px;
      height: 7px;
      border-radius: 50%;
      background: #80F7D8;
      box-shadow: 0 0 0 3px rgba(128, 247, 216, 0.26);
      flex-shrink: 0;
      transition: background 0.2s ease, box-shadow 0.2s ease;
    }

    .conn-dot.offline {
      background: #F47852;
      box-shadow: 0 0 0 3px rgba(244, 120, 82, 0.35);
    }

    .header-left {
      display: flex;
      align-items: center;
      gap: 6px;
      flex-shrink: 0;
    }

    .sub-pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 4px 10px 4px 6px;
      border-radius: var(--radius-pill);
      background: rgba(255, 255, 255, 0.17);
      border: 1px solid rgba(255, 255, 255, 0.24);
      font-size: 12px;
      font-weight: 700;
      color: #FFFFFF;
      max-width: 158px;
    }

    .sub-pill-name {
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .sub-mini-avatar {
      width: 24px;
      height: 24px;
      border-radius: 50%;
      background: #FFFFFF;
      color: var(--primary-dark);
      font-size: 10.5px;
      font-weight: 700;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }

    .header-icon-btn {
      width: 32px;
      height: 32px;
      border-radius: 50%;
      border: 1px solid rgba(255, 255, 255, 0.22);
      background: rgba(255, 255, 255, 0.14);
      color: #FFFFFF;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      cursor: pointer;
      flex-shrink: 0;
      transition: background 0.15s ease, transform 0.12s ease;
    }

    .header-icon-btn:hover {
      background: rgba(255, 255, 255, 0.26);
    }

    .header-icon-btn:active {
      transform: scale(0.94);
    }

    .header-icon-btn svg {
      width: 16px;
      height: 16px;
    }

    .header-icon-btn.spinning svg {
      animation: spin 0.7s linear infinite;
    }

    @keyframes spin {
      to { transform: rotate(-360deg); }
    }

    /* ================= Thread Switcher Pills (2+ threads) ================= */
    .thread-switcher {
      flex-shrink: 0;
      display: none;
      gap: 7px;
      padding: 8px 12px;
      background: rgba(255, 255, 255, 0.94);
      border-bottom: 1px solid var(--hairline);
      overflow-x: auto;
      scrollbar-width: none;
    }

    .thread-switcher::-webkit-scrollbar {
      display: none;
    }

    .thread-switcher.visible {
      display: flex;
    }

    .thread-pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 6px 12px;
      border-radius: var(--radius-pill);
      border: 1px solid var(--hairline);
      background: #F6F8FA;
      color: var(--text-soft);
      font-size: 12.5px;
      font-weight: 600;
      white-space: nowrap;
      flex-shrink: 0;
      cursor: pointer;
      transition: background 0.15s ease, color 0.15s ease, border-color 0.15s ease;
    }

    .thread-pill.active {
      background: var(--primary);
      color: #FFFFFF;
      border-color: var(--primary);
      font-weight: 700;
      box-shadow: 0 3px 10px rgba(20, 154, 131, 0.24);
    }

    .tp-dot {
      width: 7px;
      height: 7px;
      border-radius: 50%;
      flex-shrink: 0;
      background: var(--sky);
    }

    .tp-dot.st-assigned { background: #149A83; }
    .tp-dot.st-pending { background: #F6B74C; }
    .tp-dot.st-escalated { background: #F47852; }
    .tp-dot.st-closed { background: #9AA5B1; }
    .thread-pill.active .tp-dot {
      background: #FFFFFF;
    }

    /* ================= Context Strip ================= */
    .context-bar {
      flex-shrink: 0;
      display: none;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      padding: 8px 14px;
      background: rgba(255, 255, 255, 0.88);
      backdrop-filter: blur(10px);
      -webkit-backdrop-filter: blur(10px);
      border-bottom: 1px solid var(--hairline);
      z-index: 15;
    }

    .context-bar.visible {
      display: flex;
    }

    .context-info {
      display: flex;
      flex-direction: column;
      gap: 1px;
      min-width: 0;
    }

    .context-garden {
      font-size: 13.5px;
      font-weight: 700;
      color: var(--text);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .context-time {
      font-size: 12px;
      font-weight: 600;
      color: var(--muted);
      display: flex;
      align-items: center;
      gap: 5px;
      white-space: nowrap;
    }

    .ltr-num {
      direction: ltr;
      unicode-bidi: isolate;
      display: inline-block;
    }

    .status-pill {
      padding: 4px 10px;
      border-radius: var(--radius-pill);
      font-size: 11.5px;
      font-weight: 700;
      white-space: nowrap;
      flex-shrink: 0;
    }

    .sp-SENT { background: var(--sky-soft); color: #1678A8; }
    .sp-PENDING, .sp-QUESTION_ANSWERED { background: var(--amber-soft); color: #9C6509; }
    .sp-PARTIAL_OFFER, .sp-ESCALATED { background: var(--cta-soft); color: #C24124; }
    .sp-CONFIRMED_ASSIGNED { background: var(--primary-soft); color: var(--primary-dark); }
    .sp-DECLINED { background: #FEECEB; color: #B43B32; }
    .sp-CLOSED_FILLED { background: #ECEFF3; color: #5C6B7A; }

    /* ================= Bare /whatsapp Picker View ================= */
    .picker-view {
      flex: 1;
      overflow-y: auto;
      padding: 22px 18px 24px;
      display: none;
      flex-direction: column;
      gap: 16px;
      background:
        radial-gradient(circle at 80% 0%, rgba(20, 154, 131, 0.08), transparent 44%),
        radial-gradient(circle at 12% 100%, rgba(154, 123, 232, 0.09), transparent 45%),
        #FAFBFD;
    }

    .picker-view.visible {
      display: flex;
    }

    .picker-hero {
      text-align: center;
      padding: 8px 6px 4px;
    }

    .picker-hero h2 {
      font-size: 18px;
      font-weight: 700;
      color: var(--text);
      margin-bottom: 4px;
    }

    .picker-hero p {
      font-size: 13.5px;
      color: var(--muted);
      line-height: 1.45;
    }

    .picker-list {
      display: flex;
      flex-direction: column;
      gap: 9px;
    }

    .picker-card {
      width: 100%;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 12px 14px;
      border-radius: 16px;
      border: 1px solid var(--hairline);
      background: #FFFFFF;
      box-shadow: 0 2px 10px rgba(27, 39, 51, 0.04);
      cursor: pointer;
      text-align: right;
      transition: transform 0.12s ease, border-color 0.15s ease, box-shadow 0.15s ease;
    }

    .picker-card:hover {
      border-color: rgba(20, 154, 131, 0.35);
      box-shadow: 0 6px 18px rgba(20, 154, 131, 0.10);
      transform: translateY(-1px);
    }

    .picker-card-main {
      display: flex;
      align-items: center;
      gap: 11px;
      min-width: 0;
    }

    .picker-avatar {
      width: 40px;
      height: 40px;
      border-radius: 50%;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      font-size: 14px;
      font-weight: 700;
      flex-shrink: 0;
    }

    .picker-name {
      font-size: 15px;
      font-weight: 700;
      color: var(--text);
    }

    .picker-meta {
      font-size: 12px;
      color: var(--muted);
      margin-top: 1px;
    }

    .picker-badge {
      padding: 3px 9px;
      border-radius: var(--radius-pill);
      font-size: 11.5px;
      font-weight: 700;
      white-space: nowrap;
      flex-shrink: 0;
    }

    .picker-badge.has-open {
      background: var(--primary-soft);
      color: var(--primary-dark);
    }

    .picker-badge.quiet {
      background: #F1F4F7;
      color: var(--muted);
    }

    /* ================= Chat Canvas ================= */
    .chat-view {
      flex: 1;
      display: none;
      flex-direction: column;
      min-height: 0;
    }

    .chat-view.visible {
      display: flex;
    }

    .chat-canvas {
      flex: 1;
      overflow-y: auto;
      padding: 14px 13px 12px;
      display: flex;
      flex-direction: column;
      gap: 7px;
      background-color: var(--canvas-bg);
      background-image: url("data:image/svg+xml,%3Csvg width='68' height='68' viewBox='0 0 68 68' xmlns='http://www.w3.org/2000/svg'%3E%3Cg fill='none' fill-rule='evenodd'%3E%3Cg fill='%23b7aea2' fill-opacity='0.22'%3E%3Ccircle cx='12' cy='12' r='1.5'/%3E%3Ccircle cx='48' cy='18' r='1.2'/%3E%3Ccircle cx='28' cy='46' r='1.4'/%3E%3Ccircle cx='58' cy='54' r='1.2'/%3E%3Cpath d='M36 9l2.5 2.5L36 14l-2.5-2.5z'/%3E%3Cpath d='M10 42l2 2-2 2-2-2z'/%3E%3Cpath d='M48 34c1.5 0 2.5 1 2.5 2.5S49.5 39 48 39s-2.5-1-2.5-2.5S46.5 34 48 34z' fill-opacity='0.14'/%3E%3C/g%3E%3C/g%3E%3C/svg%3E");
      background-size: 68px 68px;
      scroll-behavior: smooth;
    }

    .date-divider {
      align-self: center;
      margin: 8px 0 4px;
      padding: 4px 12px;
      border-radius: var(--radius-pill);
      background: rgba(255, 255, 255, 0.86);
      border: 1px solid rgba(27, 39, 51, 0.06);
      color: var(--text-soft);
      font-size: 11.5px;
      font-weight: 700;
      box-shadow: 0 1px 4px rgba(27, 39, 51, 0.05);
    }

    .msg-row {
      display: flex;
      flex-direction: column;
      max-width: 84%;
      animation: msgIn 0.16s ease-out;
    }

    @keyframes msgIn {
      from { opacity: 0; transform: translateY(4px); }
      to { opacity: 1; transform: translateY(0); }
    }

    /* Incoming bot on RIGHT (flex-start in RTL) */
    .msg-row.bot {
      align-self: flex-start;
    }

    /* Outgoing substitute on LEFT (flex-end in RTL) */
    .msg-row.candidate {
      align-self: flex-end;
    }

    .msg-bubble {
      position: relative;
      padding: 8px 12px 7px;
      border-radius: 14px;
      font-size: 14.5px;
      line-height: 1.46;
      white-space: pre-wrap;
      word-break: break-word;
      box-shadow: var(--shadow-bubble);
    }

    .msg-row.bot .msg-bubble {
      background: var(--bubble-in);
      color: var(--text);
      border-top-right-radius: 4px;
    }

    .msg-row.bot .msg-bubble::before {
      content: '';
      position: absolute;
      top: 0;
      right: -6px;
      width: 0;
      height: 0;
      border-top: 8px solid var(--bubble-in);
      border-left: 7px solid transparent;
    }

    .msg-row.candidate .msg-bubble {
      background: var(--bubble-out);
      color: #11241B;
      border-top-left-radius: 4px;
    }

    .msg-row.candidate .msg-bubble::before {
      content: '';
      position: absolute;
      top: 0;
      left: -6px;
      width: 0;
      height: 0;
      border-top: 8px solid var(--bubble-out);
      border-right: 7px solid transparent;
    }

    .msg-meta {
      display: flex;
      align-items: center;
      justify-content: flex-end;
      gap: 4px;
      margin-top: 3px;
      padding: 0 2px;
      font-size: 10.5px;
      font-weight: 600;
      color: var(--muted);
    }

    .check-ticks {
      display: inline-flex;
      align-items: center;
      color: var(--sky);
    }

    .check-ticks svg {
      width: 15px;
      height: 12px;
      display: block;
    }

    /* ================= Typing Bubble ================= */
    .typing-row {
      display: none;
      align-self: flex-start;
      max-width: 78%;
    }

    .typing-row.visible {
      display: flex;
    }

    .typing-bubble {
      position: relative;
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 9px 13px;
      border-radius: 14px;
      border-top-right-radius: 4px;
      background: #FFFFFF;
      color: var(--muted);
      font-size: 12.5px;
      font-weight: 600;
      box-shadow: var(--shadow-bubble);
    }

    .typing-bubble::before {
      content: '';
      position: absolute;
      top: 0;
      right: -6px;
      width: 0;
      height: 0;
      border-top: 8px solid #FFFFFF;
      border-left: 7px solid transparent;
    }

    .typing-dots {
      display: inline-flex;
      align-items: center;
      gap: 3px;
    }

    .typing-dots span {
      width: 6px;
      height: 6px;
      border-radius: 50%;
      background: var(--primary);
      opacity: 0.45;
      animation: typingBounce 1.15s infinite ease-in-out;
    }

    .typing-dots span:nth-child(2) { animation-delay: 0.16s; }
    .typing-dots span:nth-child(3) { animation-delay: 0.32s; }

    @keyframes typingBounce {
      0%, 80%, 100% { transform: translateY(0); opacity: 0.35; }
      40% { transform: translateY(-4px); opacity: 1; }
    }

    /* ================= Empty State ================= */
    .empty-state {
      margin: auto;
      text-align: center;
      max-width: 290px;
      padding: 26px 22px;
      border-radius: 22px;
      background: rgba(255, 255, 255, 0.90);
      border: 1px solid rgba(255, 255, 255, 0.95);
      box-shadow: 0 8px 24px rgba(27, 39, 51, 0.06);
    }

    .empty-icon {
      width: 56px;
      height: 56px;
      margin: 0 auto 12px;
      border-radius: 50%;
      background: linear-gradient(135deg, var(--primary-soft) 0%, var(--sky-soft) 100%);
      color: var(--primary);
      display: inline-flex;
      align-items: center;
      justify-content: center;
    }

    .empty-icon svg {
      width: 26px;
      height: 26px;
    }

    .empty-state h3 {
      font-size: 16px;
      font-weight: 700;
      color: var(--text);
      margin-bottom: 6px;
    }

    .empty-state p {
      font-size: 13px;
      line-height: 1.5;
      color: var(--muted);
    }

    /* ================= Composer & Quick Replies ================= */
    .quick-replies {
      flex-shrink: 0;
      display: flex;
      gap: 6px;
      padding: 7px 10px 3px;
      background: rgba(247, 245, 242, 0.95);
      border-top: 1px solid var(--hairline);
      overflow-x: auto;
      scrollbar-width: none;
    }

    .quick-replies::-webkit-scrollbar {
      display: none;
    }

    .quick-replies.hidden {
      display: none;
    }

    .qr-chip {
      padding: 5px 11px;
      border-radius: var(--radius-pill);
      border: 1px solid rgba(20, 154, 131, 0.24);
      background: #FFFFFF;
      color: var(--primary-dark);
      font-size: 12px;
      font-weight: 600;
      white-space: nowrap;
      flex-shrink: 0;
      cursor: pointer;
      transition: background 0.14s ease, border-color 0.14s ease;
    }

    .qr-chip:hover {
      background: var(--primary-soft);
      border-color: var(--primary);
    }

    .qr-chip:disabled {
      opacity: 0.45;
      cursor: not-allowed;
    }

    .composer {
      flex-shrink: 0;
      display: flex;
      align-items: flex-end;
      gap: 8px;
      padding: 8px 10px calc(10px + env(safe-area-inset-bottom));
      background: rgba(247, 245, 242, 0.96);
      position: sticky;
      bottom: 0;
      z-index: 15;
    }

    .input-pill {
      flex: 1;
      display: flex;
      align-items: center;
      background: #FFFFFF;
      border-radius: 24px;
      border: 1px solid rgba(27, 39, 51, 0.08);
      padding: 7px 15px;
      box-shadow: 0 2px 8px rgba(27, 39, 51, 0.05);
      transition: border-color 0.15s ease, box-shadow 0.15s ease;
    }

    .input-pill:focus-within {
      border-color: rgba(20, 154, 131, 0.48);
      box-shadow: 0 0 0 3px rgba(20, 154, 131, 0.11);
    }

    .input-pill textarea {
      width: 100%;
      border: none;
      outline: none;
      resize: none;
      background: transparent;
      color: var(--text);
      font-size: 14.5px;
      line-height: 1.4;
      max-height: 92px;
      min-height: 22px;
      direction: rtl;
    }

    .input-pill textarea::placeholder {
      color: var(--muted);
    }

    .input-pill textarea:disabled {
      color: var(--muted);
      cursor: not-allowed;
    }

    .send-btn {
      width: 44px;
      height: 44px;
      border-radius: 50%;
      border: none;
      background: linear-gradient(135deg, #149A83 0%, #19B298 100%);
      color: #FFFFFF;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      cursor: pointer;
      flex-shrink: 0;
      box-shadow: 0 5px 14px rgba(20, 154, 131, 0.30);
      transition: transform 0.12s ease, opacity 0.15s ease, filter 0.15s ease;
    }

    .send-btn:hover:not(:disabled) {
      filter: brightness(1.04);
      transform: translateY(-1px);
    }

    .send-btn:active:not(:disabled) {
      transform: scale(0.95);
    }

    .send-btn:disabled {
      background: #B8C4CE;
      box-shadow: none;
      cursor: not-allowed;
    }

    .send-btn svg {
      width: 19px;
      height: 19px;
      transform: scaleX(-1);
    }

    .error-toast {
      position: absolute;
      bottom: 72px;
      left: 14px;
      right: 14px;
      background: #23303E;
      color: #FFFFFF;
      font-size: 12.5px;
      font-weight: 600;
      padding: 10px 14px;
      border-radius: 13px;
      text-align: center;
      box-shadow: 0 8px 22px rgba(0, 0, 0, 0.22);
      display: none;
      z-index: 30;
    }

    .error-toast.visible {
      display: block;
    }

    /* ================= Edge-to-Edge Phone Viewport ================= */
    @media (max-width: 520px) {
      body {
        padding: 0;
        background: var(--canvas-bg);
      }

      .app-frame {
        max-width: none;
        width: 100%;
        height: 100vh;
        height: 100dvh;
        border-radius: 0;
        border: none;
        box-shadow: none;
      }

      .sub-pill {
        max-width: 132px;
      }
    }
  </style>
</head>
<body>
  <div class="app-frame">
    <!-- Sticky Emerald Teal Header -->
    <header class="app-header">
      <div class="brand-group">
        <div class="logo-circle" aria-hidden="true">
          <svg viewBox="0 0 40 40" width="26" height="26" fill="none" xmlns="http://www.w3.org/2000/svg">
            <path d="M20 4C15.8 4 13 8.2 15.2 12.8L20 20L24.8 12.8C27 8.2 24.2 4 20 4Z" fill="#149A83"/>
            <path d="M36 20C36 15.8 31.8 13 27.2 15.2L20 20L27.2 24.8C31.8 27 36 24.2 36 20Z" fill="#F47852"/>
            <path d="M20 36C24.2 36 27 31.8 24.8 27.2L20 20L15.2 27.2C13 31.8 15.8 36 20 36Z" fill="#F6B74C"/>
            <path d="M4 20C4 24.2 8.2 27 12.8 24.8L20 20L12.8 15.2C8.2 13 4 15.8 4 20Z" fill="#2FAEE5"/>
            <circle cx="20" cy="20" r="3.4" fill="#FFFFFF"/>
          </svg>
        </div>
        <div class="brand-text">
          <div class="brand-title">שיבוצית</div>
          <div class="brand-sub">
            <span class="conn-dot" id="connDot" title="מחוברת"></span>
            <span id="connText">מחוברת כעת • עוזר שיבוץ AI</span>
          </div>
        </div>
      </div>

      <div class="header-left">
        <div class="sub-pill" id="subPill" style="display:none;">
          <span class="sub-mini-avatar" id="subPillAvatar">ס</span>
          <span class="sub-pill-name" id="subPillName"></span>
        </div>

        <button type="button" class="header-icon-btn" id="switchSubBtn" title="החלפת סייעת" aria-label="החלפת סייעת" style="display:none;">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 18 15 12 9 6"/></svg>
        </button>

        <button type="button" class="header-icon-btn" id="refreshBtn" title="רענון" aria-label="רענון">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/></svg>
        </button>
      </div>
    </header>

    <!-- Bare /whatsapp Picker View -->
    <section class="picker-view" id="pickerView" aria-label="בחירת סייעת">
      <div class="picker-hero">
        <h2>בחרי סייעת להתחלת הצ׳אט</h2>
        <p>כל סייעת נפתחת במצב אפליקציה אישי ומחוברת חי למוקד שיבוצית</p>
      </div>
      <div class="picker-list" id="pickerList"></div>
    </section>

    <!-- Locked Single-Substitute Chat View -->
    <section class="chat-view" id="chatView">
      <div class="thread-switcher" id="threadSwitcher" aria-label="בחירת פנייה"></div>

      <div class="context-bar" id="contextBar">
        <div class="context-info">
          <div class="context-garden" id="ctxGarden"></div>
          <div class="context-time" id="ctxTime"></div>
        </div>
        <span class="status-pill" id="ctxStatus"></span>
      </div>

      <div class="chat-canvas" id="chatCanvas">
        <div id="messagesList" style="display:flex; flex-direction:column; gap:7px;"></div>
        <div class="typing-row" id="typingRow">
          <div class="typing-bubble">
            <span class="typing-dots" aria-hidden="true"><span></span><span></span><span></span></span>
            <span>שיבוצית מקלידה...</span>
          </div>
        </div>
      </div>

      <div class="quick-replies hidden" id="quickReplies">
        <button type="button" class="qr-chip" data-text="כן, מאשרת הגעה בזמן!">מאשרת הגעה</button>
        <button type="button" class="qr-chip" data-text="אוכל להגיע ב-08:15">אגיע ב-08:15</button>
        <button type="button" class="qr-chip" data-text="לצערי לא פנויה היום">לא פנויה</button>
      </div>

      <form class="composer" id="chatForm">
        <div class="input-pill">
          <textarea id="replyInput" rows="1" placeholder="כתיבת הודעה..." autocomplete="off"></textarea>
        </div>
        <button type="submit" class="send-btn" id="sendBtn" title="שליחה" aria-label="שליחה">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>
        </button>
      </form>
    </section>

    <div class="error-toast" id="errorToast" role="status"></div>
  </div>

  <script>
    (function () {
      const params = new URLSearchParams(window.location.search);
      const paramName = (params.get("name") || params.get("candidate") || "").trim();
      const paramThreadId = (params.get("thread_id") || params.get("thread") || "").trim();
      const paramAbsenceId = (params.get("absence_id") || "").trim();

      let lockedName = paramName;
      let isUrlLocked = Boolean(paramName);
      let selectedThreadId = "";
      let initialQueryApplied = false;
      let cachedState = null;
      let lastFingerprint = "";
      let isSending = false;
      let lastRenderedThreadId = "";
      let lastRenderedMessageCount = 0;
      let toastTimer = null;

      const ACTIVE_STATUSES = ["SENT", "PENDING", "QUESTION_ANSWERED", "PARTIAL_OFFER", "ESCALATED"];
      const AVATAR_PALETTES = [
        { bg: "#E6F7F4", fg: "#0F7F6C" },
        { bg: "#EAF6FD", fg: "#1678A8" },
        { bg: "#F3EEFC", fg: "#6B49C8" },
        { bg: "#FFF1EC", fg: "#C8522E" },
        { bg: "#FEF7E8", fg: "#A36A0B" }
      ];
      const DOUBLE_CHECK_SVG = '<svg viewBox="0 0 18 12" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="1 6.5 4.5 10 11 2.5"/><polyline points="6.5 6.5 10 10 16.5 2.5"/></svg>';
      const EMPTY_ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>';

      function escapeHtml(value) {
        return String(value == null ? "" : value)
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;")
          .replace(/"/g, "&quot;")
          .replace(/'/g, "&#39;");
      }

      function formatBotMessageHtml(value) {
        return escapeHtml(value).replace(/\*\*([^\*\n]+?)\*\*/g, "<strong>$1</strong>");
      }

      function getInitials(name) {
        const parts = String(name || "").trim().split(/\s+/).filter(Boolean);
        if (parts.length >= 2) return parts[0][0] + parts[1][0];
        if (parts.length === 1) return parts[0].slice(0, 2);
        return "ס";
      }

      function getAvatarPalette(name) {
        const s = String(name || "");
        let sum = 0;
        for (let i = 0; i < s.length; i++) sum += s.charCodeAt(i);
        return AVATAR_PALETTES[sum % AVATAR_PALETTES.length];
      }

      function showToast(msg) {
        const el = document.getElementById("errorToast");
        if (!el) return;
        el.textContent = msg;
        el.classList.add("visible");
        if (toastTimer) clearTimeout(toastTimer);
        toastTimer = setTimeout(() => el.classList.remove("visible"), 4000);
      }

      function setConnectionStatus(ok) {
        const dot = document.getElementById("connDot");
        const txt = document.getElementById("connText");
        if (dot) {
          dot.classList.toggle("offline", !ok);
          dot.title = ok ? "מחוברת" : "אין חיבור כרגע";
        }
        if (txt) {
          txt.textContent = ok ? "מחוברת כעת • עוזר שיבוץ AI" : "מנסה להתחבר מחדש...";
        }
      }

      function parseRealTimestamp(ts) {
        if (!ts) return { dateKey: "", dateLabel: "", timeLabel: "" };
        const raw = String(ts).trim();
        const isoMatch = raw.match(/^(\d{4})-(\d{2})-(\d{2})(?:T|\s)(\d{2}):(\d{2})/);
        if (isoMatch) {
          return {
            dateKey: isoMatch[1] + "-" + isoMatch[2] + "-" + isoMatch[3],
            dateLabel: isoMatch[3] + "/" + isoMatch[2] + "/" + isoMatch[1],
            timeLabel: isoMatch[4] + ":" + isoMatch[5]
          };
        }
        const dateOnlyMatch = raw.match(/^(\d{4})-(\d{2})-(\d{2})$/);
        if (dateOnlyMatch) {
          return {
            dateKey: raw,
            dateLabel: dateOnlyMatch[3] + "/" + dateOnlyMatch[2] + "/" + dateOnlyMatch[1],
            timeLabel: ""
          };
        }
        const hhmmMatch = raw.match(/(?:T|\s)(\d{2}:\d{2})/);
        return {
          dateKey: "",
          dateLabel: "",
          timeLabel: hhmmMatch ? hhmmMatch[1] : ""
        };
      }

      function formatShiftDateLtr(dateStr) {
        if (!dateStr) return "";
        const m = String(dateStr).match(/^(\d{4})-(\d{2})-(\d{2})$/);
        if (m) return m[3] + "/" + m[2] + "/" + m[1];
        return String(dateStr);
      }

      function formatShiftHoursLtr(hoursStr) {
        if (!hoursStr) return "";
        return String(hoursStr).replace(/\s*-\s*/g, "–");
      }

      function statusInfo(status) {
        const map = {
          "SENT": { label: "ממתינה לתשובתך", short: "פתוחה", dotCls: "st-open" },
          "PENDING": { label: "בבירור", short: "בבירור", dotCls: "st-pending" },
          "QUESTION_ANSWERED": { label: "נענתה שאלה", short: "ממתינה", dotCls: "st-pending" },
          "PARTIAL_OFFER": { label: "ממתין לאישור רכזת", short: "חלקי", dotCls: "st-escalated" },
          "ESCALATED": { label: "הועבר לרכזת", short: "בבדיקה", dotCls: "st-escalated" },
          "CONFIRMED_ASSIGNED": { label: "שובצת בהצלחה", short: "שובצת", dotCls: "st-assigned" },
          "DECLINED": { label: "לא זמינה", short: "נדחתה", dotCls: "st-closed" },
          "CLOSED_FILLED": { label: "אויש ע״י אחרת", short: "נסגרה", dotCls: "st-closed" }
        };
        return map[status] || { label: status || "פעיל", short: status || "פעיל", dotCls: "st-open" };
      }

      function getCandidateName(thread) {
        return String(thread.candidate_name || thread.substitute_name || "").trim();
      }

      function useLlmPreference() {
        try {
          return localStorage.getItem("shibutzit_use_llm") === "true";
        } catch (_) {
          return false;
        }
      }

      function threadSortKey(t) {
        return String(t.updated_at || t.created_at || t.thread_id || "");
      }

      function resolveAbsenceCodeForParam(absences) {
        if (!paramAbsenceId) return "";
        if (paramAbsenceId.toUpperCase().startsWith("ABS-")) return paramAbsenceId.toUpperCase();
        const found = (absences || []).find(a =>
          String(a.ticket_code || "") === paramAbsenceId ||
          String(a.absence_id || "") === paramAbsenceId
        );
        return found ? String(found.ticket_code || "") : paramAbsenceId;
      }

      function updateHeaderChrome(name) {
        const subPill = document.getElementById("subPill");
        const subAvatar = document.getElementById("subPillAvatar");
        const subName = document.getElementById("subPillName");
        const switchBtn = document.getElementById("switchSubBtn");

        if (name) {
          document.title = "שיבוצית — " + name;
          subPill.style.display = "inline-flex";
          subAvatar.textContent = getInitials(name);
          subName.textContent = "סייעת: " + name;
          switchBtn.style.display = isUrlLocked ? "none" : "inline-flex";
        } else {
          document.title = "שיבוצית — צ׳אט סייעות";
          subPill.style.display = "none";
          switchBtn.style.display = "none";
        }
      }

      function setComposerDisabled(disabled, placeholderText) {
        const inputEl = document.getElementById("replyInput");
        const sendBtn = document.getElementById("sendBtn");
        if (inputEl) {
          inputEl.disabled = Boolean(disabled);
          if (placeholderText != null) inputEl.placeholder = placeholderText;
        }
        if (sendBtn) sendBtn.disabled = Boolean(disabled);
        document.querySelectorAll(".qr-chip").forEach(chip => {
          chip.disabled = Boolean(disabled);
        });
      }

      function autoResizeTextarea() {
        const ta = document.getElementById("replyInput");
        if (!ta) return;
        ta.style.height = "auto";
        ta.style.height = Math.min(92, ta.scrollHeight) + "px";
      }

      function renderPicker(data) {
        const subs = data.substitutes || [];
        const threads = data.outreach_threads || [];
        const listEl = document.getElementById("pickerList");
        if (!listEl) return;

        const openCountByName = {};
        const totalCountByName = {};
        threads.forEach(t => {
          const n = getCandidateName(t);
          if (!n) return;
          totalCountByName[n] = (totalCountByName[n] || 0) + 1;
          if (ACTIVE_STATUSES.includes(t.status)) {
            openCountByName[n] = (openCountByName[n] || 0) + 1;
          }
        });

        const allNames = Array.from(new Set([
          ...subs.map(s => s.full_name),
          ...threads.map(getCandidateName)
        ].filter(Boolean)));

        if (allNames.length === 0) {
          listEl.innerHTML = '<div class="empty-state"><h3>אין סייעות במאגר כרגע</h3><p>כאשר יתווספו סייעות למערכת תוכלי לבחור כאן.</p></div>';
          return;
        }

        listEl.innerHTML = allNames.map(name => {
          const sub = subs.find(s => s.full_name === name);
          const pal = getAvatarPalette(name);
          const openCount = openCountByName[name] || 0;
          const totalCount = totalCountByName[name] || 0;
          const badgeHtml = openCount > 0
            ? '<span class="picker-badge has-open">' + openCount + ' פניות פתוחות</span>'
            : (totalCount > 0
                ? '<span class="picker-badge quiet">' + totalCount + ' שיחות</span>'
                : '<span class="picker-badge quiet">אין פניות</span>');
          const metaLine = sub
            ? escapeHtml((sub.neighborhood || "") + (sub.phone_number ? " • " + sub.phone_number : ""))
            : "סייעת במערכת";

          return (
            '<button type="button" class="picker-card" data-pick-name="' + escapeHtml(name) + '">' +
              '<div class="picker-card-main">' +
                '<span class="picker-avatar" style="background:' + pal.bg + '; color:' + pal.fg + ';">' + escapeHtml(getInitials(name)) + '</span>' +
                '<div>' +
                  '<div class="picker-name">' + escapeHtml(name) + '</div>' +
                  '<div class="picker-meta">' + metaLine + '</div>' +
                '</div>' +
              '</div>' +
              badgeHtml +
            '</button>'
          );
        }).join("");

        listEl.querySelectorAll(".picker-card").forEach(btn => {
          btn.addEventListener("click", () => {
            const targetName = btn.getAttribute("data-pick-name") || "";
            if (!targetName) return;
            window.location.href = "/whatsapp?name=" + encodeURIComponent(targetName);
          });
        });
      }

      function chooseDefaultThread(myThreads, absences) {
        if (myThreads.length === 0) return null;

        if (!initialQueryApplied) {
          initialQueryApplied = true;
          if (paramThreadId) {
            const byTid = myThreads.find(t => t.thread_id === paramThreadId);
            if (byTid) return byTid;
          }
          const targetAbsCode = resolveAbsenceCodeForParam(absences);
          if (targetAbsCode) {
            const byAbs = myThreads.find(t => String(t.absence_code || "").toUpperCase() === targetAbsCode.toUpperCase());
            if (byAbs) return byAbs;
          }
        }

        if (selectedThreadId) {
          const existing = myThreads.find(t => t.thread_id === selectedThreadId);
          if (existing) return existing;
        }

        const activeOnes = myThreads.filter(t => ACTIVE_STATUSES.includes(t.status));
        const pool = activeOnes.length > 0 ? activeOnes : myThreads;
        const sorted = pool.slice().sort((a, b) => threadSortKey(b).localeCompare(threadSortKey(a)));
        return sorted[0];
      }

      function renderChat(data, forceScroll) {
        const threads = data.outreach_threads || [];
        const absences = data.absences || [];
        const myThreads = threads.filter(t => getCandidateName(t) === lockedName);

        const switcherEl = document.getElementById("threadSwitcher");
        const ctxBar = document.getElementById("contextBar");
        const msgsEl = document.getElementById("messagesList");
        const canvasEl = document.getElementById("chatCanvas");
        const qrEl = document.getElementById("quickReplies");

        const currentThread = chooseDefaultThread(myThreads, absences);
        if (!currentThread) {
          selectedThreadId = "";
          switcherEl.classList.remove("visible");
          ctxBar.classList.remove("visible");
          qrEl.classList.add("hidden");
          msgsEl.innerHTML = (
            '<div class="empty-state">' +
              '<div class="empty-icon" aria-hidden="true">' + EMPTY_ICON_SVG + '</div>' +
              '<h3>אין פניות פעילות כרגע</h3>' +
              '<p>ברגע שהרכזת תפתח קריאה מתאימה עבור ' + escapeHtml(lockedName) + ', ההודעה תופיע כאן אוטומטית בזמן אמת.</p>' +
            '</div>'
          );
          lastRenderedThreadId = "";
          lastRenderedMessageCount = 0;
          setComposerDisabled(true, "אין שיחה פעילה כרגע");
          return;
        }

        selectedThreadId = currentThread.thread_id;

        // Compact horizontal thread switcher pills when 2+ threads exist
        if (myThreads.length > 1) {
          const orderedTabs = myThreads.slice().sort((a, b) => threadSortKey(b).localeCompare(threadSortKey(a)));
          switcherEl.classList.add("visible");
          switcherEl.innerHTML = orderedTabs.map(t => {
            const info = statusInfo(t.status);
            const isActive = t.thread_id === currentThread.thread_id;
            return (
              '<button type="button" class="thread-pill' + (isActive ? ' active' : '') + '" data-tid="' + escapeHtml(t.thread_id) + '">' +
                '<span class="tp-dot ' + info.dotCls + '" aria-hidden="true"></span>' +
                '<span>' + escapeHtml(t.garden_name || "גן") + '</span>' +
                '<span style="opacity:0.82; font-size:11px;">• ' + escapeHtml(info.short) + '</span>' +
              '</button>'
            );
          }).join("");
          switcherEl.querySelectorAll(".thread-pill").forEach(btn => {
            btn.addEventListener("click", () => {
              selectedThreadId = btn.getAttribute("data-tid") || "";
              renderChat(cachedState, true);
            });
          });
        } else {
          switcherEl.classList.remove("visible");
          switcherEl.innerHTML = "";
        }

        // Context bar with garden, LTR date/hours, and pastel status pill
        const stInfo = statusInfo(currentThread.status);
        ctxBar.classList.add("visible");
        document.getElementById("ctxGarden").textContent = currentThread.garden_name || "משמרת החלפה";
        const datePart = formatShiftDateLtr(currentThread.shift_date);
        const hoursPart = formatShiftHoursLtr(currentThread.shift_hours);
        const timePieces = [];
        if (datePart) timePieces.push('<span class="ltr-num">' + escapeHtml(datePart) + '</span>');
        if (hoursPart) timePieces.push('<span class="ltr-num">' + escapeHtml(hoursPart) + '</span>');
        document.getElementById("ctxTime").innerHTML = timePieces.join(" • ");

        const statusEl = document.getElementById("ctxStatus");
        statusEl.className = "status-pill sp-" + String(currentThread.status || "SENT").replace(/[^A-Z_]/g, "");
        statusEl.textContent = stInfo.label;

        // Render messages with real date dividers & LTR HH:MM timestamps
        const messages = currentThread.messages || [];
        const nearBottom = (canvasEl.scrollHeight - canvasEl.scrollTop - canvasEl.clientHeight) <= 90;
        const threadChanged = currentThread.thread_id !== lastRenderedThreadId;
        const countGrew = !threadChanged && messages.length > lastRenderedMessageCount;

        let prevDateKey = "";
        msgsEl.innerHTML = messages.map(m => {
          const isBot = m.sender === "bot";
          const rowCls = isBot ? "bot" : "candidate";
          const parsed = parseRealTimestamp(m.timestamp);
          let dividerHtml = "";
          if (parsed.dateKey && parsed.dateKey !== prevDateKey) {
            prevDateKey = parsed.dateKey;
            dividerHtml = '<div class="date-divider"><span class="ltr-num">' + escapeHtml(parsed.dateLabel) + '</span></div>';
          }
          const timeHtml = parsed.timeLabel
            ? '<span class="ltr-num">' + escapeHtml(parsed.timeLabel) + '</span>'
            : "";
          const ticksHtml = isBot
            ? ""
            : '<span class="check-ticks" aria-label="נשלחה">' + DOUBLE_CHECK_SVG + '</span>';
          const metaHtml = (timeHtml || ticksHtml)
            ? '<div class="msg-meta">' + timeHtml + ticksHtml + '</div>'
            : "";

          const bubbleHtml = isBot
            ? formatBotMessageHtml(m.text || "")
            : escapeHtml(m.text || "");
          return (
            dividerHtml +
            '<div class="msg-row ' + rowCls + '">' +
              '<div class="msg-bubble">' + bubbleHtml + '</div>' +
              metaHtml +
            '</div>'
          );
        }).join("");

        lastRenderedThreadId = currentThread.thread_id;
        lastRenderedMessageCount = messages.length;

        const isClosed = currentThread.status === "CLOSED_FILLED";
        const hideQuickReplies = isClosed || currentThread.status === "DECLINED";
        qrEl.classList.toggle("hidden", hideQuickReplies);
        setComposerDisabled(
          isClosed || isSending,
          isClosed ? "השיחה נסגרה — המשמרת אוישה על ידי מחליפה אחרת" : "כתיבת הודעה..."
        );

        if (forceScroll || threadChanged || (countGrew && nearBottom)) {
          requestAnimationFrame(() => {
            canvasEl.scrollTop = canvasEl.scrollHeight;
          });
        }
      }

      function renderAll(forceScroll) {
        if (!cachedState) return;
        const threads = cachedState.outreach_threads || [];
        const absences = cachedState.absences || [];

        if (!lockedName && (paramThreadId || paramAbsenceId)) {
          let found = null;
          if (paramThreadId) found = threads.find(t => t.thread_id === paramThreadId);
          if (!found && paramAbsenceId) {
            const code = resolveAbsenceCodeForParam(absences);
            found = threads.find(t => String(t.absence_code || "").toUpperCase() === code.toUpperCase());
          }
          if (found) {
            lockedName = getCandidateName(found);
          }
        }

        const pickerView = document.getElementById("pickerView");
        const chatView = document.getElementById("chatView");

        updateHeaderChrome(lockedName);

        if (!lockedName) {
          pickerView.classList.add("visible");
          chatView.classList.remove("visible");
          renderPicker(cachedState);
          return;
        }

        pickerView.classList.remove("visible");
        chatView.classList.add("visible");
        renderChat(cachedState, forceScroll);
      }

      async function sendReply(rawText) {
        const clean = String(rawText || "").trim();
        if (!clean || !selectedThreadId || isSending) return;
        isSending = true;

        const inputEl = document.getElementById("replyInput");
        const typingRow = document.getElementById("typingRow");
        const canvasEl = document.getElementById("chatCanvas");

        setComposerDisabled(true);
        typingRow.classList.add("visible");
        requestAnimationFrame(() => {
          canvasEl.scrollTop = canvasEl.scrollHeight;
        });

        let sentOk = false;
        try {
          const res = await fetch("/api/whatsapp/reply", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              thread_id: selectedThreadId,
              reply_text: clean,
              use_llm: useLlmPreference()
            })
          });
          if (!res.ok) {
            let errMsg = "קוד שגיאה " + res.status;
            try {
              const txt = await res.text();
              if (txt) {
                try {
                  const parsed = JSON.parse(txt);
                  errMsg = parsed.error || parsed.message || txt;
                } catch (_) {
                  errMsg = txt;
                }
              }
            } catch (_) {}
            showToast("שגיאה בשליחה: " + errMsg);
            return;
          }
          sentOk = true;
          if (inputEl) {
            inputEl.value = "";
            autoResizeTextarea();
          }
          await fetchState(true);
        } catch (_) {
          showToast("שגיאת רשת בשליחת ההודעה. נסי שוב.");
        } finally {
          isSending = false;
          typingRow.classList.remove("visible");
          renderAll(sentOk);
          if (sentOk && inputEl && !inputEl.disabled) {
            inputEl.focus();
          }
        }
      }

      async function fetchState(forceScroll) {
        try {
          const res = await fetch("/api/state");
          if (!res.ok) {
            setConnectionStatus(false);
            return;
          }
          const data = await res.json();
          setConnectionStatus(true);
          const fp = JSON.stringify({
            s: (data.substitutes || []).map(x => x.full_name),
            a: (data.absences || []).map(x => [x.ticket_code, x.status, x.assigned_candidate_name]),
            t: (data.outreach_threads || []).map(x => [
              x.thread_id,
              x.status,
              x.updated_at || "",
              (x.messages || []).length
            ])
          });
          if (fp !== lastFingerprint || forceScroll) {
            const isFirst = lastFingerprint === "";
            lastFingerprint = fp;
            cachedState = data;
            renderAll(Boolean(forceScroll || isFirst));
          }
        } catch (_) {
          setConnectionStatus(false);
        }
      }

      const formEl = document.getElementById("chatForm");
      const inputEl = document.getElementById("replyInput");
      const refreshBtn = document.getElementById("refreshBtn");
      const switchSubBtn = document.getElementById("switchSubBtn");

      formEl.addEventListener("submit", (e) => {
        e.preventDefault();
        sendReply(inputEl.value);
      });

      inputEl.addEventListener("input", autoResizeTextarea);
      inputEl.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey) {
          e.preventDefault();
          sendReply(inputEl.value);
        }
      });

      document.querySelectorAll(".qr-chip").forEach(chip => {
        chip.addEventListener("click", () => {
          sendReply(chip.getAttribute("data-text") || "");
        });
      });

      refreshBtn.addEventListener("click", async () => {
        refreshBtn.classList.add("spinning");
        await fetchState(true);
        setTimeout(() => refreshBtn.classList.remove("spinning"), 350);
      });

      switchSubBtn.addEventListener("click", () => {
        window.location.href = "/whatsapp";
      });

      setComposerDisabled(true);
      fetchState(true);
      setInterval(() => fetchState(false), 2000);
    })();
  </script>
</body>
</html>
"""


def build_whatsapp_html() -> str:
    return WHATSAPP_HTML
