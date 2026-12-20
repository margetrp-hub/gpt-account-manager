(() => {
  const base = window.GAM?.base;
  const scheduler = window.GAM?.scheduler;
  const STORAGE_KEYS = {
    workspaceId: "ctgptm.workspaceId",
  };

  let lastDashboardData = null;
  let dashboardRequestId = 0;

  const els = {
    days: document.querySelector("#dashboardDays"),
    reload: document.querySelector("#reloadDashboard"),
    meta: document.querySelector("#dashboardMeta"),
    riskCard: document.querySelector("#riskCard"),
    riskLevel: document.querySelector("#riskLevel"),
    riskReason: document.querySelector("#riskReason"),
    banToday: document.querySelector("#banToday"),
    banWeek: document.querySelector("#banWeek"),
    banTotal: document.querySelector("#banTotal"),
    banRecipients: document.querySelector("#banRecipients"),
    banRangeText: document.querySelector("#banRangeText"),
    banDailyBars: document.querySelector("#banDailyBars"),
    messageDailyBars: document.querySelector("#messageDailyBars"),
    banDomainRank: document.querySelector("#banDomainRank"),
    banMessageRows: document.querySelector("#banMessageRows"),
    mailboxTotal: document.querySelector("#mailboxTotal"),
    mailboxMicrosoft: document.querySelector("#mailboxMicrosoft"),
    mailboxTemp: document.querySelector("#mailboxTemp"),
    mailboxGeneric: document.querySelector("#mailboxGeneric"),
    mailboxError: document.querySelector("#mailboxError"),
    messageTotal: document.querySelector("#messageTotal"),
    messageToday: document.querySelector("#messageToday"),
    messageWeek: document.querySelector("#messageWeek"),
    latestMessageAt: document.querySelector("#latestMessageAt"),
    refreshTotal: document.querySelector("#refreshTotal"),
    refreshToday: document.querySelector("#refreshToday"),
    refreshWeek: document.querySelector("#refreshWeek"),
    planRank: document.querySelector("#planRank"),
    mailboxStatusRank: document.querySelector("#mailboxStatusRank"),
    mailboxErrorRank: document.querySelector("#mailboxErrorRank"),
    messageTypeRank: document.querySelector("#messageTypeRank"),
    messageSourceRank: document.querySelector("#messageSourceRank"),
  };

  const workspaceId = base?.resolveWorkspaceId?.(STORAGE_KEYS.workspaceId)
    || base?.getWorkspaceId?.(STORAGE_KEYS.workspaceId)
    || localStorage.getItem(STORAGE_KEYS.workspaceId)
    || `ws_${crypto.randomUUID().replace(/-/g, "")}`;

  function apiHeaders() {
    return base?.apiHeaders?.({ workspaceId }) || {
      "Content-Type": "application/json",
      "X-Workspace-Id": workspaceId,
    };
  }

  async function readJsonResponse(response, label) {
    if (base?.readJsonResponse) return base.readJsonResponse(response, label, { snippetLimit: 180 });
    const text = await response.text();
    try {
      return text ? JSON.parse(text) : {};
    } catch {
      throw new Error(`${label} 返回了非 JSON：${text.replace(/\s+/g, " ").slice(0, 180)}`);
    }
  }

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      "\"": "&quot;",
      "'": "&#039;",
    }[char]));
  }

  function numberText(value) {
    const number = Number(value || 0);
    return Number.isFinite(number) ? number.toLocaleString("zh-CN") : "0";
  }

  function safeClassName(value) {
    return String(value || "other").toLowerCase().replace(/[^a-z0-9_-]+/g, "-").replace(/^-+|-+$/g, "") || "other";
  }

  function compactDate(value) {
    if (!value) return "-";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value).slice(0, 16);
    return date.toLocaleString("zh-CN", {
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    });
  }

  function compactTime(value) {
    if (!value) return "-";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value).slice(0, 10) || "-";
    return date.toLocaleString("zh-CN", {
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    });
  }

  function setText(element, value) {
    if (element) element.textContent = String(value);
  }

  function currentLanguage() {
    return window.GptAccountManagerI18n?.getLanguage?.() === "en" ? "en" : "zh";
  }

  function text(zh, en) {
    return currentLanguage() === "en" ? en : zh;
  }

  function rankLabel(row, key) {
    const value = row?.[key] || "unknown";
    if (key === "plan_type") return String(value).toUpperCase();
    if (key === "type") {
      return ({
        verification: text("验证码", "Verification"),
        banned: text("封禁", "Banned"),
        security: text("安全提醒", "Security"),
        invite: text("邀请", "Invite"),
        normal: text("普通邮件", "Normal"),
        unknown: text("未知", "Unknown"),
      })[String(value).toLowerCase()] || value;
    }
    if (key === "status") {
      return ({
        ok: text("正常", "OK"),
        success: text("正常", "OK"),
        error: text("错误", "Error"),
        failed: text("失败", "Failed"),
        idle: text("未检查", "Unchecked"),
        unknown: text("未知", "Unknown"),
      })[String(value).toLowerCase()] || value;
    }
    return value;
  }

  function resolveRankTone(row, key, fallbackTone) {
    if (fallbackTone === "danger" || fallbackTone === "warning") return fallbackTone;
    const raw = String(row?.[key] || "").toLowerCase();
    if (key === "type") {
      if (raw === "banned") return "danger";
      if (raw === "security") return "warning";
      return "accent";
    }
    if (key === "status") {
      if (raw === "error" || raw === "failed") return "danger";
      if (raw === "idle" || raw === "unknown") return "warning";
      return "accent";
    }
    return fallbackTone || "accent";
  }

  function renderRank(element, rows, key, emptyText, options = {}) {
    if (!element) return;
    const list = Array.isArray(rows) ? rows.filter((row) => Number(row?.count || 0) > 0) : [];
    if (!list.length) {
      element.classList.add("empty");
      element.textContent = emptyText;
      return;
    }
    const max = Math.max(...list.map((row) => Number(row.count || 0)), 1);
    const defaultTone = options.tone || "accent";
    element.classList.remove("empty");
    element.innerHTML = list.slice(0, 8).map((row) => {
      const count = Number(row.count || 0);
      const width = Math.max(4, Math.round((count / max) * 100));
      const tone = resolveRankTone(row, key, defaultTone);
      return `
        <div class="dashboard-rank-row" data-tone="${tone}">
          <div class="dashboard-rank-head">
            <strong>${escapeHtml(rankLabel(row, key))}</strong>
            <span>${numberText(count)}</span>
          </div>
          <div class="dashboard-rank-track"><i style="width:${width}%"></i></div>
        </div>
      `;
    }).join("");
  }

  function buildMonotoneSplinePath(points, plotTop, plotBottom) {
    if (!points.length) return "";
    if (points.length === 1) {
      return `M ${points[0].x.toFixed(2)} ${points[0].y.toFixed(2)}`;
    }
    const n = points.length;
    const dx = new Array(n - 1);
    const dy = new Array(n - 1);
    const secant = new Array(n - 1);
    for (let i = 0; i < n - 1; i += 1) {
      dx[i] = points[i + 1].x - points[i].x;
      dy[i] = points[i + 1].y - points[i].y;
      secant[i] = dx[i] > 0 ? dy[i] / dx[i] : 0;
    }
    const tangent = new Array(n);
    tangent[0] = secant[0];
    tangent[n - 1] = secant[n - 2];
    for (let i = 1; i < n - 1; i += 1) {
      if (secant[i - 1] * secant[i] <= 0) {
        tangent[i] = 0;
      } else {
        const w1 = 2 * dx[i] + dx[i - 1];
        const w2 = dx[i] + 2 * dx[i - 1];
        tangent[i] = (w1 + w2) / (w1 / secant[i - 1] + w2 / secant[i]);
      }
    }
    for (let i = 0; i < n - 1; i += 1) {
      if (secant[i] === 0) {
        tangent[i] = 0;
        tangent[i + 1] = 0;
      } else {
        const a = tangent[i] / secant[i];
        const b = tangent[i + 1] / secant[i];
        const norm = Math.hypot(a, b);
        if (norm > 3) {
          const tau = 3 / norm;
          tangent[i] = tau * a * secant[i];
          tangent[i + 1] = tau * b * secant[i];
        }
      }
    }
    const clampY = (y) => Math.min(plotBottom, Math.max(plotTop, y));
    const segments = [`M ${points[0].x.toFixed(2)} ${points[0].y.toFixed(2)}`];
    for (let i = 0; i < n - 1; i += 1) {
      const step = dx[i] / 3;
      const cp1x = points[i].x + step;
      const cp1y = clampY(points[i].y + tangent[i] * step);
      const cp2x = points[i + 1].x - step;
      const cp2y = clampY(points[i + 1].y - tangent[i + 1] * step);
      segments.push(
        `C ${cp1x.toFixed(2)} ${cp1y.toFixed(2)}, ${cp2x.toFixed(2)} ${cp2y.toFixed(2)}, ${points[i + 1].x.toFixed(2)} ${points[i + 1].y.toFixed(2)}`
      );
    }
    return segments.join(" ");
  }

  function renderBars(element, rows, emptyText, options = {}) {
    const list = Array.isArray(rows) ? rows : [];
    if (!element) return;
    if (!list.length) {
      element.classList.add("empty");
      element.textContent = emptyText;
      return;
    }

    const compact = Boolean(options.compact ?? element.classList.contains("compact"));
    const tone = options.tone || element.dataset.tone || (compact ? "accent" : "danger");
    const gradId = `splineGrad-${safeClassName(options.id || element.id || tone)}`;
    const width = 640;
    const height = compact ? 156 : 184;
    const padLeft = 38;
    const padRight = 14;
    const padTop = 14;
    const padBottom = 26;
    const plotW = width - padLeft - padRight;
    const plotH = height - padTop - padBottom;
    const plotBottom = padTop + plotH;

    const counts = list.map((row) => Math.max(0, Number(row?.count || 0) || 0));
    const total = counts.reduce((sum, n) => sum + n, 0);
    const rawMax = Math.max(...counts, 0);
    const yMax = rawMax > 0 ? rawMax : 1;

    const points = list.map((row, index) => {
      const count = counts[index];
      const x = list.length === 1
        ? padLeft + plotW / 2
        : padLeft + (index / (list.length - 1)) * plotW;
      const y = rawMax > 0
        ? plotBottom - (count / yMax) * plotH
        : plotBottom;
      const date = String(row?.date || "");
      return {
        index,
        date,
        shortDate: date.length >= 10 ? date.slice(5) : date,
        count,
        x,
        y,
      };
    });

    const gridRows = rawMax >= 2
      ? [
          { y: padTop, label: numberText(rawMax) },
          { y: padTop + plotH / 2, label: numberText(Math.round(rawMax / 2)) },
          { y: plotBottom, label: "0" },
        ]
      : rawMax === 1
        ? [
            { y: padTop, label: "1" },
            { y: padTop + plotH / 2, label: "" },
            { y: plotBottom, label: "0" },
          ]
        : [
            { y: padTop, label: "" },
            { y: padTop + plotH / 2, label: "" },
            { y: plotBottom, label: "0" },
          ];

    const tickIndices = [];
    if (points.length <= 7) {
      for (let i = 0; i < points.length; i += 1) tickIndices.push(i);
    } else {
      const targetTicks = 6;
      for (let k = 0; k < targetTicks; k += 1) {
        const idx = Math.round((k * (points.length - 1)) / (targetTicks - 1));
        if (!tickIndices.includes(idx)) tickIndices.push(idx);
      }
    }

    let linePath = "";
    let areaPath = "";
    if (points.length >= 2) {
      linePath = buildMonotoneSplinePath(points, padTop, plotBottom);
      areaPath = `${linePath} L ${points[points.length - 1].x.toFixed(2)} ${plotBottom.toFixed(2)} L ${points[0].x.toFixed(2)} ${plotBottom.toFixed(2)} Z`;
    } else {
      const x1 = Math.max(padLeft, points[0].x - 28);
      const x2 = Math.min(padLeft + plotW, points[0].x + 28);
      linePath = `M ${x1.toFixed(2)} ${points[0].y.toFixed(2)} L ${x2.toFixed(2)} ${points[0].y.toFixed(2)}`;
      areaPath = `${linePath} L ${x2.toFixed(2)} ${plotBottom.toFixed(2)} L ${x1.toFixed(2)} ${plotBottom.toFixed(2)} Z`;
    }

    const gridMarkup = gridRows.map((row, idx) => {
      const isBaseline = idx === gridRows.length - 1;
      const y = row.y.toFixed(1);
      return `
        <line class="dashboard-spline-grid${isBaseline ? " is-base" : ""}" x1="${padLeft}" y1="${y}" x2="${width - padRight}" y2="${y}"></line>
        ${row.label ? `<text class="dashboard-spline-axis" x="${padLeft - 8}" y="${(row.y + 3.5).toFixed(1)}" text-anchor="end">${escapeHtml(row.label)}</text>` : ""}
      `;
    }).join("");

    const xAxisMarkup = tickIndices.map((idx) => {
      const pt = points[idx];
      const anchor = points.length === 1
        ? "middle"
        : idx === 0
          ? "start"
          : idx === points.length - 1
            ? "end"
            : "middle";
      return `<text class="dashboard-spline-axis" x="${pt.x.toFixed(1)}" y="${(height - 6).toFixed(1)}" text-anchor="${anchor}">${escapeHtml(pt.shortDate || pt.date)}</text>`;
    }).join("");

    const markerMarkup = points.length <= 14
      ? points.map((pt) => `<circle class="dashboard-spline-node" cx="${pt.x.toFixed(2)}" cy="${pt.y.toFixed(2)}" r="2.3"></circle>`).join("")
      : `<circle class="dashboard-spline-node is-latest" cx="${points[points.length - 1].x.toFixed(2)}" cy="${points[points.length - 1].y.toFixed(2)}" r="2.6"></circle>`;

    const latestPoint = points[points.length - 1];
    const idleReadout = latestPoint
      ? `${latestPoint.shortDate || latestPoint.date} · ${numberText(latestPoint.count)}`
      : "-";

    element.classList.remove("empty");
    element.dataset.tone = tone;
    element.innerHTML = `
      <div class="dashboard-spline" data-tone="${tone}">
        <div class="dashboard-spline-meta">
          <div class="dashboard-spline-stats">
            <span>${escapeHtml(text("合计", "Total"))} <strong>${numberText(total)}</strong></span>
            <span>${escapeHtml(text("峰值", "Peak"))} <strong>${numberText(rawMax)}</strong></span>
          </div>
          <span class="dashboard-spline-readout">${escapeHtml(idleReadout)}</span>
        </div>
        <div class="dashboard-spline-stage">
          <svg class="dashboard-spline-svg" viewBox="0 0 ${width} ${height}" role="img" aria-label="${escapeHtml(element.getAttribute("aria-label") || "")}">
            <defs>
              <linearGradient id="${gradId}" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" class="dashboard-spline-stop-top"></stop>
                <stop offset="100%" class="dashboard-spline-stop-bot"></stop>
              </linearGradient>
            </defs>
            ${gridMarkup}
            <path class="dashboard-spline-area" d="${areaPath}" fill="url(#${gradId})"></path>
            <path class="dashboard-spline-line" d="${linePath}"></path>
            ${markerMarkup}
            ${xAxisMarkup}
            <g class="dashboard-spline-hover">
              <line class="dashboard-spline-guide" x1="${latestPoint.x.toFixed(2)}" y1="${padTop}" x2="${latestPoint.x.toFixed(2)}" y2="${plotBottom}"></line>
              <circle class="dashboard-spline-dot" cx="${latestPoint.x.toFixed(2)}" cy="${latestPoint.y.toFixed(2)}" r="4"></circle>
            </g>
          </svg>
          <div class="dashboard-spline-badge" hidden></div>
        </div>
      </div>
    `;

    const stage = element.querySelector(".dashboard-spline-stage");
    const svg = element.querySelector(".dashboard-spline-svg");
    const hoverGroup = element.querySelector(".dashboard-spline-hover");
    const guide = element.querySelector(".dashboard-spline-guide");
    const activeDot = element.querySelector(".dashboard-spline-dot");
    const badge = element.querySelector(".dashboard-spline-badge");
    const readout = element.querySelector(".dashboard-spline-readout");
    if (!stage || !svg || !hoverGroup || !guide || !activeDot || !badge) return;

    const updateAtClientX = (clientX) => {
      const rect = svg.getBoundingClientRect();
      if (!rect.width) return;
      const relX = ((clientX - rect.left) / rect.width) * width;
      let nearest = points[0];
      let bestDist = Infinity;
      for (let i = 0; i < points.length; i += 1) {
        const dist = Math.abs(points[i].x - relX);
        if (dist < bestDist) {
          bestDist = dist;
          nearest = points[i];
        }
      }
      const px = nearest.x.toFixed(2);
      const py = nearest.y.toFixed(2);
      guide.setAttribute("x1", px);
      guide.setAttribute("x2", px);
      activeDot.setAttribute("cx", px);
      activeDot.setAttribute("cy", py);
      hoverGroup.setAttribute("data-active", "true");
      const pctX = (nearest.x / width) * 100;
      const pctY = (nearest.y / height) * 100;
      badge.hidden = false;
      badge.style.left = `${pctX.toFixed(2)}%`;
      badge.style.top = `${Math.max(10, Math.min(76, pctY)).toFixed(2)}%`;
      badge.dataset.align = pctX < 18 ? "left" : pctX > 82 ? "right" : "center";
      badge.innerHTML = `<em>${escapeHtml(nearest.date || nearest.shortDate)}</em><strong>${numberText(nearest.count)}</strong>`;
      if (readout) {
        readout.textContent = `${nearest.date || nearest.shortDate} · ${numberText(nearest.count)}`;
        readout.dataset.hot = "true";
      }
    };

    const clearHover = () => {
      hoverGroup.removeAttribute("data-active");
      badge.hidden = true;
      if (readout) {
        readout.textContent = idleReadout;
        readout.removeAttribute("data-hot");
      }
    };

    stage.addEventListener("pointermove", (event) => updateAtClientX(event.clientX));
    stage.addEventListener("pointerdown", (event) => updateAtClientX(event.clientX));
    stage.addEventListener("pointerleave", clearHover);
  }

  function riskText(level, reason) {
    const levelMap = {
      high: text("高风险", "High Risk"),
      warning: text("需要关注", "Watch"),
      attention: text("邮箱异常", "Mailbox Issues"),
      unknown: text("数据不足", "Not Enough Data"),
      normal: text("正常", "Normal"),
    };
    const reasonMap = {
      today_banned_mail: text("今天已收到封禁/停用邮件，建议优先查看最近封禁邮件和涉及邮箱。", "Banned or deactivated mail arrived today. Review affected recipients first."),
      recent_banned_mail: text("近 7 天出现过封禁/停用邮件，建议观察是否集中在某个邮箱域。", "Banned mail appeared in the last 7 days. Check whether it clusters by domain."),
      mailbox_errors: text("当前邮箱池存在异常取信记录，建议先处理错误邮箱再执行批量刷新。", "Some mailboxes have fetch errors. Clean those up before bulk refresh."),
      no_cached_mail: text("当前工作区还没有缓存邮件，仪表盘只能显示资产和刷新结果。", "No cached mail yet in this workspace. The dashboard can only show assets and refresh results."),
      no_recent_risk: text("当前周期内未发现封禁邮件，邮箱缓存仍在正常统计。", "No banned mail found in this range. Cached mail is still being tracked."),
    };
    return {
      level: levelMap[level] || levelMap.unknown,
      reason: reasonMap[reason] || reasonMap.no_cached_mail,
    };
  }

  function renderRisk(risk) {
    const level = String(risk?.level || "unknown").toLowerCase();
    const copy = riskText(level, String(risk?.reason || ""));
    if (els.riskCard) {
      els.riskCard.className = `dashboard-risk-card ${safeClassName(level)}`;
    }
    setText(els.riskLevel, copy.level);
    setText(els.riskReason, copy.reason);
  }

  function renderMessages(rows) {
    const list = Array.isArray(rows) ? rows : [];
    if (!els.banMessageRows) return;
    if (!list.length) {
      els.banMessageRows.innerHTML = `<tr><td colspan="4" class="empty-cell">${escapeHtml(text("暂无封禁邮件", "No banned mail"))}</td></tr>`;
      return;
    }
    els.banMessageRows.innerHTML = list.slice(0, 80).map((row) => `
      <tr>
        <td>${escapeHtml(compactDate(row.received_at))}</td>
        <td><strong>${escapeHtml(row.recipient || "-")}</strong><em>${escapeHtml(row.sender || "")}</em></td>
        <td><strong>${escapeHtml(row.subject || text("无主题", "No subject"))}</strong><em>${escapeHtml(row.preview || "")}</em></td>
        <td><span class="source-badge ${safeClassName(row.source)}">${escapeHtml(row.source || "unknown")}</span></td>
      </tr>
    `).join("");
  }

  function applyI18n() {
    window.GptAccountManagerI18n?.apply?.();
  }

  function render(data) {
    lastDashboardData = data;
    const banned = data.banned_mail || {};
    const mailboxes = data.mailboxes || {};
    const refresh = data.refresh || {};
    const messages = data.messages || {};
    const days = Number(data.days || els.days?.value || 30);

    renderRisk(data.risk);
    setText(els.banToday, numberText(banned.today));
    setText(els.banWeek, numberText(banned.last_7_days));
    setText(els.banTotal, numberText(banned.total));
    setText(els.banRecipients, numberText(banned.unique_recipients));
    setText(els.banRangeText, text(`近 ${days} 天`, `Last ${days} days`));

    setText(els.mailboxTotal, numberText(mailboxes.total));
    setText(els.mailboxMicrosoft, numberText(mailboxes.microsoft));
    setText(els.mailboxTemp, numberText(mailboxes.temp));
    setText(els.mailboxGeneric, numberText(mailboxes.generic));
    setText(els.mailboxError, numberText(mailboxes.error));
    setText(els.messageTotal, numberText(messages.cached_total));
    setText(els.messageToday, numberText(messages.today));
    setText(els.messageWeek, numberText(messages.last_7_days));
    setText(els.latestMessageAt, compactTime(messages.latest_at));

    setText(els.refreshTotal, numberText(refresh.saved_total));
    setText(els.refreshToday, numberText(refresh.today));
    setText(els.refreshWeek, numberText(refresh.last_7_days));

    renderBars(els.banDailyBars, banned.daily, text("暂无趋势数据", "No trend data"), { tone: "danger", compact: false, id: "ban-daily" });
    renderBars(els.messageDailyBars, messages.daily, text("暂无缓存趋势数据", "No cached mail trend"), { tone: "accent", compact: true, id: "msg-daily" });
    renderRank(els.banDomainRank, banned.domains, "domain", text("暂无封禁域名统计", "No banned domain stats"), { tone: "danger" });
    renderRank(els.planRank, refresh.plans, "plan_type", text("暂无账号类型统计", "No plan stats"), { tone: "accent" });
    renderRank(els.mailboxStatusRank, mailboxes.status, "status", text("暂无邮箱状态统计", "No mailbox status stats"), { tone: "accent" });
    renderRank(els.mailboxErrorRank, mailboxes.errors, "error_code", text("暂无邮箱错误统计", "No mailbox error stats"), { tone: "warning" });
    renderRank(els.messageTypeRank, messages.types, "type", text("暂无邮件分类统计", "No mail type stats"), { tone: "accent" });
    renderRank(els.messageSourceRank, messages.sources, "source", text("暂无取信来源统计", "No mail source stats"), { tone: "accent" });
    renderMessages(banned.messages);

    const generated = compactDate(data.generated_at);
    setText(
      els.meta,
      text(
        `工作区 ${data.workspace_id || workspaceId} · ${generated} 更新 · 版本 ${data.version || "-"}`,
        `Workspace ${data.workspace_id || workspaceId} · updated ${generated} · version ${data.version || "-"}`
      )
    );
    applyI18n();
  }

  const latestDashboardRequest = scheduler?.createLatestOnlyRequest?.(async ({ payload, signal }) => {
    const response = await fetch(`/client-api/dashboard-stats?${payload.params}`, {
      headers: apiHeaders(),
      cache: "no-store",
      signal,
    });
    const data = await readJsonResponse(response, text("仪表盘数据", "Dashboard data"));
    return { response, data };
  });

  async function loadDashboard() {
    const requestId = dashboardRequestId + 1;
    dashboardRequestId = requestId;
    const days = Number(els.days?.value || 30);
    const tzOffset = -new Date().getTimezoneOffset();
    els.reload.disabled = true;
    setText(els.meta, text("正在读取当前工作区缓存数据。", "Reading cached data for the current workspace."));
    try {
      const params = new URLSearchParams({
        days: String(days),
        limit: "500",
        tz_offset: String(tzOffset),
      });
      let response;
      let data;
      if (latestDashboardRequest) {
        const outcome = await latestDashboardRequest({ params: params.toString() });
        if (outcome?.ignored) {
          if (requestId === dashboardRequestId) {
            els.reload.disabled = false;
            applyI18n();
          }
          return;
        }
        ({ response, data } = outcome.result || {});
      } else {
        response = await fetch(`/client-api/dashboard-stats?${params.toString()}`, {
          headers: apiHeaders(),
          cache: "no-store",
        });
        data = await readJsonResponse(response, text("仪表盘数据", "Dashboard data"));
      }
      if (requestId !== dashboardRequestId) return;
      if (!response.ok || !data.success) throw new Error(data.error || text("仪表盘数据读取失败", "Failed to load dashboard data"));
      render(data);
    } catch (error) {
      if (requestId !== dashboardRequestId) return;
      setText(els.meta, error.message || text("仪表盘数据读取失败", "Failed to load dashboard data"));
    } finally {
      if (requestId !== dashboardRequestId) return;
      els.reload.disabled = false;
      applyI18n();
    }
  }

  els.reload.addEventListener("click", loadDashboard);
  els.days.addEventListener("change", loadDashboard);
  document.addEventListener("click", (event) => {
    if (!event.target?.closest?.(".language-switch") || !lastDashboardData) return;
    window.setTimeout(() => render(lastDashboardData), 80);
  });
  loadDashboard();
})();
