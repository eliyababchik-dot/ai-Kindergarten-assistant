"""
Dedicated WhatsApp Substitute Simulator Portal (/whatsapp).
Connects to the shared LiveDataStore via /api/state and /api/whatsapp/reply.
"""

WHATSAPP_HTML = r"""<!DOCTYPE html>
<html lang="he" dir="rtl">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>וואטסאפ סייעות — שיבוצית</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      background: #dfe5e7;
      color: #111b21;
      min-height: 100vh;
      display: flex;
      flex-direction: column;
      align-items: center;
      padding: 14px;
    }
    .top-nav {
      width: 100%;
      max-width: 520px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      margin-bottom: 10px;
      background: #ffffff;
      padding: 8px 14px;
      border-radius: 12px;
      box-shadow: 0 2px 8px rgba(0,0,0,0.08);
      font-size: 13px;
    }
    .top-nav a {
      color: #008069;
      text-decoration: none;
      font-weight: 600;
    }
    .top-nav a:hover { text-decoration: underline; }
    .mode-box {
      display: flex;
      align-items: center;
      gap: 6px;
    }
    .mode-box select {
      border: 1px solid #d1d7db;
      border-radius: 8px;
      padding: 4px 8px;
      font-size: 12px;
      background: #f8fafc;
      color: #111b21;
    }

    .phone-frame {
      width: 100%;
      max-width: 520px;
      height: calc(100vh - 82px);
      min-height: 580px;
      background: #efeae2;
      border-radius: 20px;
      box-shadow: 0 12px 32px rgba(11, 20, 26, 0.22);
      display: flex;
      flex-direction: column;
      overflow: hidden;
      border: 1px solid #cbd5e1;
    }

    .wa-header {
      background: #008069;
      color: #ffffff;
      padding: 12px 16px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }
    .wa-profile {
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .wa-avatar {
      width: 40px;
      height: 40px;
      border-radius: 50%;
      background: #25d366;
      color: #075e54;
      font-weight: 800;
      font-size: 17px;
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }
    .wa-title { font-weight: 700; font-size: 15px; }
    .wa-subtitle { font-size: 12px; opacity: 0.9; margin-top: 2px; }
    .live-dot {
      font-size: 11px;
      background: rgba(255,255,255,0.18);
      padding: 4px 9px;
      border-radius: 999px;
      white-space: nowrap;
    }
    .live-dot.offline {
      background: #fee2e2;
      color: #991b1b;
      font-weight: 700;
    }

    .sub-selector-bar {
      background: #f0f2f5;
      padding: 10px 14px;
      border-bottom: 1px solid #d1d7db;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .selector-row {
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .selector-row label {
      font-size: 12px;
      font-weight: 700;
      color: #54656f;
      white-space: nowrap;
    }
    .selector-row select {
      flex: 1;
      padding: 7px 10px;
      border-radius: 10px;
      border: 1px solid #cbd5e1;
      background: #ffffff;
      font-size: 14px;
      font-weight: 600;
      color: #111b21;
    }
    .active-pills {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }
    .pill-btn {
      border: 1px solid #cbd5e1;
      background: #ffffff;
      color: #3b4a54;
      border-radius: 999px;
      padding: 4px 10px;
      font-size: 12px;
      cursor: pointer;
      transition: all 0.15s;
    }
    .pill-btn:hover { background: #e7fce3; border-color: #25d366; }
    .pill-btn.active {
      background: #008069;
      color: #ffffff;
      border-color: #008069;
      font-weight: 600;
    }

    .thread-tabs {
      background: #ffffff;
      padding: 8px 12px;
      border-bottom: 1px solid #e2e8f0;
      display: flex;
      gap: 6px;
      overflow-x: auto;
    }
    .thread-tab {
      border: 1px solid #e2e8f0;
      background: #f8fafc;
      border-radius: 10px;
      padding: 6px 10px;
      font-size: 12px;
      cursor: pointer;
      white-space: nowrap;
      color: #334155;
    }
    .thread-tab.active {
      background: #e7fce3;
      border-color: #008069;
      color: #075e54;
      font-weight: 700;
    }

    .status-banner {
      padding: 8px 14px;
      font-size: 12.5px;
      font-weight: 600;
      text-align: center;
      border-bottom: 1px solid rgba(0,0,0,0.06);
    }
    .banner-sent { background: #e0f2fe; color: #075985; }
    .banner-pending { background: #fef3c7; color: #92400e; }
    .banner-assigned { background: #dcfce7; color: #166534; }
    .banner-closed { background: #f1f5f9; color: #475569; }
    .banner-escalated { background: #ffedd5; color: #9a3412; }

    .chat-messages {
      flex: 1;
      padding: 14px 16px;
      overflow-y: auto;
      display: flex;
      flex-direction: column;
      gap: 10px;
      background-image: radial-gradient(#d4cdc3 0.75px, transparent 0.75px);
      background-size: 16px 16px;
    }
    .msg-row {
      display: flex;
      flex-direction: column;
      max-width: 84%;
    }
    .msg-row.bot { align-self: flex-start; }
    .msg-row.candidate { align-self: flex-end; }
    .msg-bubble {
      padding: 9px 12px;
      border-radius: 12px;
      font-size: 14px;
      line-height: 1.45;
      white-space: pre-wrap;
      box-shadow: 0 1px 2px rgba(11, 20, 26, 0.12);
    }
    .msg-row.bot .msg-bubble {
      background: #ffffff;
      border-top-right-radius: 2px;
    }
    .msg-row.candidate .msg-bubble {
      background: #d9fdd3;
      border-top-left-radius: 2px;
    }
    .msg-meta {
      font-size: 10.5px;
      color: #667781;
      margin-top: 3px;
      display: flex;
      justify-content: flex-end;
      gap: 4px;
    }
    .empty-state {
      margin: auto;
      text-align: center;
      background: rgba(255,255,255,0.92);
      padding: 20px;
      border-radius: 14px;
      color: #54656f;
      font-size: 14px;
      max-width: 340px;
      line-height: 1.5;
      box-shadow: 0 2px 8px rgba(0,0,0,0.06);
    }

    .quick-replies {
      background: #f0f2f5;
      padding: 8px 10px 4px;
      display: flex;
      gap: 6px;
      overflow-x: auto;
      border-top: 1px solid #d1d7db;
    }
    .qr-chip {
      background: #ffffff;
      border: 1px solid #cbd5e1;
      color: #008069;
      border-radius: 999px;
      padding: 5px 11px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
      white-space: nowrap;
      flex-shrink: 0;
    }
    .qr-chip:hover { background: #e7fce3; border-color: #008069; }
    .qr-chip:disabled {
      opacity: 0.5;
      cursor: not-allowed;
      background: #f1f5f9;
      color: #64748b;
    }
    .qr-chip:disabled:hover {
      background: #f1f5f9;
      border-color: #cbd5e1;
    }

    .chat-input-bar {
      background: #f0f2f5;
      padding: 8px 10px 10px;
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .chat-input-bar input {
      flex: 1;
      border: none;
      border-radius: 22px;
      padding: 10px 15px;
      font-size: 14px;
      background: #ffffff;
      color: #111b21;
      outline: none;
    }
    .send-btn {
      width: 42px;
      height: 42px;
      border-radius: 50%;
      border: none;
      background: #008069;
      color: #ffffff;
      font-size: 17px;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }
    .send-btn:disabled { background: #94a3b8; cursor: not-allowed; }
  </style>
</head>
<body>

  <div class="top-nav">
    <a href="/">← חזרה למסך הרכזת</a>
    <div class="mode-box">
      <label for="waUseLlm">מנוע תגובה:</label>
      <select id="waUseLlm">
        <option value="false">הדמיה חכמה</option>
        <option value="true">מודל AI אמיתי</option>
      </select>
    </div>
  </div>

  <div class="phone-frame">
    <div class="wa-header">
      <div class="wa-profile">
        <div class="wa-avatar" id="headerAvatar">ס</div>
        <div>
          <div class="wa-title" id="headerName">וואטסאפ סייעות — שיבוצית</div>
          <div class="wa-subtitle" id="headerSub">בחרי סייעת לצפייה בהודעות שנשלחו אליה</div>
        </div>
      </div>
      <div class="live-dot" id="liveDot">🟢 מחובר</div>
    </div>

    <div class="sub-selector-bar">
      <div class="selector-row">
        <label for="subSelect">מחוברת בתור:</label>
        <select id="subSelect"></select>
      </div>
      <div class="active-pills" id="activeSubPills"></div>
    </div>

    <div class="thread-tabs" id="threadTabs" style="display:none;"></div>
    <div class="status-banner banner-sent" id="statusBanner" style="display:none;"></div>

    <div class="chat-messages" id="chatMessages">
      <div class="empty-state">טוען הודעות...</div>
    </div>

    <div class="quick-replies" id="quickReplies">
      <button type="button" class="qr-chip" data-text="כן, מאשרת הגעה בזמן!">✅ מאשרת הגעה בזמן</button>
      <button type="button" class="qr-chip" data-text="אגיע באיחור ב-08:15">⏰ אגיע ב-08:15</button>
      <button type="button" class="qr-chip" data-text="אני לא בטוחה">🤔 אני לא בטוחה</button>
      <button type="button" class="qr-chip" data-text="איפה יש חניה ליד הגן?">🅿️ שאלה על חניה</button>
      <button type="button" class="qr-chip" data-text="לצערי לא פנויה היום">❌ לא פנויה היום</button>
    </div>

    <form class="chat-input-bar" id="chatForm">
      <input type="text" id="replyInput" placeholder="הקלידי תשובה בשם הסייעת..." autocomplete="off" />
      <button type="submit" class="send-btn" id="sendBtn" title="שליחה">➤</button>
    </form>
  </div>

  <script>
    const params = new URLSearchParams(window.location.search);
    let selectedCandidate = params.get("candidate") || "";
    let selectedThreadId = params.get("thread") || "";
    let cachedState = null;
    let lastFingerprint = "";
    let isSending = false;
    let lastRenderedThreadId = "";
    let lastRenderedMessageCount = 0;

    function escapeHtml(value) {
      return String(value == null ? "" : value)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
    }

    function setConnectionStatus(connected) {
      const dot = document.getElementById("liveDot") || document.querySelector(".live-dot");
      if (!dot) return;
      if (connected) {
        dot.classList.remove("offline");
        dot.textContent = "🟢 מחובר";
      } else {
        dot.classList.add("offline");
        dot.textContent = "🔴 מנותק";
      }
    }

    function setQuickRepliesDisabled(disabled) {
      document.querySelectorAll(".qr-chip").forEach(chip => {
        chip.disabled = Boolean(disabled);
      });
    }

    function formatMessageTime(ts) {
      if (!ts) return "";
      const raw = String(ts).trim();
      if (!raw) return "";
      const hhmmMatch = raw.match(/(?:T|\s)(\d{2}:\d{2})/);
      if (hhmmMatch) return hhmmMatch[1];
      const parsed = new Date(raw);
      if (!Number.isNaN(parsed.getTime())) {
        const hh = String(parsed.getHours()).padStart(2, "0");
        const mm = String(parsed.getMinutes()).padStart(2, "0");
        return `${hh}:${mm}`;
      }
      return raw.length <= 10 ? raw : raw.slice(0, 16);
    }

    const modeSelect = document.getElementById("waUseLlm");
    const savedMode = localStorage.getItem("shibutzit_use_llm");
    if (savedMode === "true" || savedMode === "false") {
      modeSelect.value = savedMode;
    }
    modeSelect.addEventListener("change", () => {
      localStorage.setItem("shibutzit_use_llm", modeSelect.value);
    });

    function statusMeta(status) {
      const map = {
        "SENT": { text: "התקבלה הצעת שיבוץ חדשה — ממתינה לתשובתך", cls: "banner-sent" },
        "PENDING": { text: "ממתינה לאישור סופי שלך", cls: "banner-pending" },
        "QUESTION_ANSWERED": { text: "השאלה נענתה — ממתינה לאישור שלך", cls: "banner-pending" },
        "CONFIRMED_ASSIGNED": { text: "✅ שובצת בהצלחה למשמרת זו!", cls: "banner-assigned" },
        "CLOSED_FILLED": { text: "המשמרת אוישה על ידי מחליפה אחרת", cls: "banner-closed" },
        "DECLINED": { text: "סימנת שאינך פנויה למשמרת זו", cls: "banner-closed" },
        "ESCALATED": { text: "הפנייה הועברה לרכזת לבדיקה ותחזור אלייך", cls: "banner-escalated" }
      };
      return map[status] || { text: "סטטוס שיחה: " + (status || "פעיל"), cls: "banner-sent" };
    }

    function getCandidateName(t) {
      return t.candidate_name || t.substitute_name || "";
    }

    function renderAll(forceScroll) {
      if (!cachedState) return;
      const subs = cachedState.substitutes || [];
      const threads = cachedState.outreach_threads || [];

      if (selectedThreadId && !selectedCandidate) {
        const found = threads.find(t => t.thread_id === selectedThreadId);
        if (found) selectedCandidate = getCandidateName(found);
      }

      const activeNames = [...new Set(threads.map(getCandidateName).filter(Boolean))];
      if (!selectedCandidate) {
        selectedCandidate = activeNames[0] || (subs[0] ? subs[0].full_name : "");
      }

      const subSelect = document.getElementById("subSelect");
      const allNames = [...new Set([...activeNames, ...subs.map(s => s.full_name)])];
      subSelect.innerHTML = allNames.map(name => {
        const hasMsg = activeNames.includes(name);
        const label = hasMsg ? `${name} (יש הודעות)` : name;
        const sel = name === selectedCandidate ? "selected" : "";
        return `<option value="${escapeHtml(name)}" ${sel}>${escapeHtml(label)}</option>`;
      }).join("");

      const pillsEl = document.getElementById("activeSubPills");
      if (activeNames.length > 0) {
        pillsEl.innerHTML = activeNames.map(name => {
          const activeCls = name === selectedCandidate ? "active" : "";
          return `<button type="button" class="pill-btn ${activeCls}" data-name="${escapeHtml(name)}">${escapeHtml(name)}</button>`;
        }).join("");
        pillsEl.querySelectorAll(".pill-btn").forEach(btn => {
          btn.addEventListener("click", () => {
            selectedCandidate = btn.getAttribute("data-name") || "";
            selectedThreadId = "";
            renderAll(true);
          });
        });
      } else {
        pillsEl.innerHTML = "";
      }

      const subObj = subs.find(s => s.full_name === selectedCandidate);
      document.getElementById("headerAvatar").textContent = selectedCandidate ? selectedCandidate.trim()[0] : "ס";
      document.getElementById("headerName").textContent = selectedCandidate || "וואטסאפ סייעות";
      document.getElementById("headerSub").textContent = subObj
        ? `${subObj.phone_number || ""} • ${subObj.neighborhood || ""}`
        : "מחוברת למערכת שיבוצית";

      const myThreads = threads.filter(t => getCandidateName(t) === selectedCandidate);
      const tabsEl = document.getElementById("threadTabs");
      const bannerEl = document.getElementById("statusBanner");
      const chatEl = document.getElementById("chatMessages");
      const inputEl = document.getElementById("replyInput");
      const sendBtn = document.getElementById("sendBtn");

      if (myThreads.length === 0) {
        tabsEl.style.display = "none";
        bannerEl.style.display = "none";
        chatEl.innerHTML = `
          <div class="empty-state">
            אין כרגע הודעות שיבוץ עבור <strong>${escapeHtml(selectedCandidate || "הסייעת שנבחרה")}</strong>.<br><br>
            ברגע שהרכזת תפתח קריאת היעדרות שמתאימה לה, ההודעה תופיע כאן אוטומטית.
          </div>`;
        lastRenderedThreadId = "";
        lastRenderedMessageCount = 0;
        inputEl.disabled = true;
        sendBtn.disabled = true;
        setQuickRepliesDisabled(true);
        return;
      }

      let currentThread = myThreads.find(t => t.thread_id === selectedThreadId) || myThreads[myThreads.length - 1];
      selectedThreadId = currentThread.thread_id;

      if (myThreads.length > 1) {
        tabsEl.style.display = "flex";
        tabsEl.innerHTML = myThreads.map(t => {
          const isAct = t.thread_id === currentThread.thread_id ? "active" : "";
          return `<button type="button" class="thread-tab ${isAct}" data-tid="${escapeHtml(t.thread_id)}">${escapeHtml(t.garden_name)} (${escapeHtml(t.shift_date)})</button>`;
        }).join("");
        tabsEl.querySelectorAll(".thread-tab").forEach(btn => {
          btn.addEventListener("click", () => {
            selectedThreadId = btn.getAttribute("data-tid") || "";
            renderAll(true);
          });
        });
      } else {
        tabsEl.style.display = "none";
      }

      const meta = statusMeta(currentThread.status);
      bannerEl.style.display = "block";
      bannerEl.className = "status-banner " + meta.cls;
      bannerEl.textContent = meta.text;

      const messages = currentThread.messages || [];
      const nearBottom = (chatEl.scrollHeight - chatEl.scrollTop - chatEl.clientHeight) <= 80;
      const messageCountGrew =
        currentThread.thread_id === lastRenderedThreadId &&
        messages.length > lastRenderedMessageCount;

      chatEl.innerHTML = messages.map(m => {
        const isBot = m.sender === "bot";
        const rowCls = isBot ? "bot" : "candidate";
        const senderTag = escapeHtml(isBot ? "שיבוצית • מערכת שיבוץ" : selectedCandidate);
        const timeStr = escapeHtml(formatMessageTime(m.timestamp));
        const ticks = isBot ? "" : " ✓✓";
        const safeText = escapeHtml(m.text || "");
        return `
          <div class="msg-row ${rowCls}">
            <div class="msg-bubble">${safeText}</div>
            <div class="msg-meta">${senderTag}${timeStr ? " • " + timeStr : ""}${ticks}</div>
          </div>`;
      }).join("");

      lastRenderedThreadId = currentThread.thread_id;
      lastRenderedMessageCount = messages.length;

      if (forceScroll || messageCountGrew || nearBottom) {
        chatEl.scrollTop = chatEl.scrollHeight;
      }

      const isClosed = currentThread.status === "CLOSED_FILLED";
      const controlsDisabled = isClosed || isSending;
      inputEl.disabled = controlsDisabled;
      sendBtn.disabled = controlsDisabled;
      setQuickRepliesDisabled(controlsDisabled);
      inputEl.placeholder = isClosed
        ? "השיחה נסגרה — המשמרת אוישה על ידי מחליפה אחרת"
        : `הקלידי תשובה בשם ${selectedCandidate}...`;
    }

    document.getElementById("subSelect").addEventListener("change", (e) => {
      selectedCandidate = e.target.value;
      selectedThreadId = "";
      renderAll(true);
    });

    async function sendReply(text) {
      const clean = String(text || "").trim();
      if (!clean || !selectedThreadId || isSending) return;
      isSending = true;
      let sentOk = false;
      const inputEl = document.getElementById("replyInput");
      const sendBtn = document.getElementById("sendBtn");
      inputEl.disabled = true;
      sendBtn.disabled = true;
      setQuickRepliesDisabled(true);

      try {
        const res = await fetch("/api/whatsapp/reply", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            thread_id: selectedThreadId,
            reply_text: clean,
            use_llm: modeSelect.value === "true"
          })
        });
        if (!res.ok) {
          let errMsg = `קוד שגיאה ${res.status}`;
          try {
            const rawBody = await res.text();
            if (rawBody) {
              try {
                const parsed = JSON.parse(rawBody);
                errMsg = parsed.error || parsed.message || rawBody;
              } catch (_) {
                errMsg = rawBody;
              }
            }
          } catch (_) {}
          alert("שגיאה בשליחת ההודעה: " + errMsg);
          return;
        }
        sentOk = true;
        inputEl.value = "";
        await fetchState(true);
      } catch (err) {
        alert("שגיאה בשליחת ההודעה: " + err);
      } finally {
        isSending = false;
        renderAll(sentOk);
        if (!inputEl.disabled) {
          inputEl.focus();
        }
      }
    }

    document.getElementById("chatForm").addEventListener("submit", (e) => {
      e.preventDefault();
      sendReply(document.getElementById("replyInput").value);
    });

    document.querySelectorAll(".qr-chip").forEach(chip => {
      chip.addEventListener("click", () => {
        sendReply(chip.getAttribute("data-text"));
      });
    });

    async function fetchState(forceScroll = false) {
      try {
        const res = await fetch("/api/state");
        if (!res.ok) {
          setConnectionStatus(false);
          return;
        }
        const data = await res.json();
        setConnectionStatus(true);
        const fp = JSON.stringify({
          a: (data.absences || []).map(x => [x.ticket_code, x.status, x.assigned_candidate_name]),
          t: (data.outreach_threads || []).map(x => [x.thread_id, x.status, (x.messages || []).length])
        });
        if (fp !== lastFingerprint || forceScroll) {
          const isFirst = lastFingerprint === "";
          lastFingerprint = fp;
          cachedState = data;
          renderAll(forceScroll || isFirst);
        }
      } catch (_) {
        setConnectionStatus(false);
      }
    }

    setQuickRepliesDisabled(true);
    fetchState(true);
    setInterval(() => fetchState(false), 2000);
  </script>
</body>
</html>
"""


def build_whatsapp_html() -> str:
    return WHATSAPP_HTML