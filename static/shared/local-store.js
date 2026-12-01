(function initLocalStore(rootScope) {
  const MAIL_TYPE_LABELS = {
    verification: "verification",
    invite: "invite",
    security: "security",
    promotion: "promotion",
    banned: "banned",
    other: "other",
  };

  const MAIL_SERVICE_LABELS = {
    openai: "OpenAI",
    microsoft: "Microsoft",
    google: "Google",
    apple: "Apple",
    github: "GitHub",
    cloudflare: "Cloudflare",
    amazon: "Amazon / AWS",
    discord: "Discord",
    other: "其他",
  };

  const DB_NAME = "gam_local_mail_v1";
  const DB_VERSION = 1;
  const STORE_MESSAGES = "messages";
  const STORE_IGNORED = "ignored";
  const MEMORY_FALLBACK = new Map();

  function coerceText(value) {
    return value === null || value === undefined ? "" : String(value).trim();
  }

  function firstText(...values) {
    for (const value of values) {
      const text = coerceText(value);
      if (text) return text;
    }
    return "";
  }

  function messageKey(message) {
    if (!message || typeof message !== "object") return "";
    return [
      String(message.source || "").trim().toLowerCase(),
      String(message.account || "").trim().toLowerCase(),
      String(message.folder || "").trim().toLowerCase(),
      String(message.mid || ""),
      String(message.subject || ""),
      String(message.received_at || ""),
    ].join("|");
  }

  function parseTimestamp(value) {
    const text = coerceText(value);
    if (!text) return 0;
    const ms = Date.parse(text);
    return Number.isNaN(ms) ? 0 : ms;
  }

  function messageSortValue(message) {
    const ts = parseTimestamp(message?.received_at || message?.cached_at);
    return ts;
  }

  function normalizeMailType(value, text = "") {
    const raw = coerceText(value).toLowerCase();
    const haystack = `${raw} ${coerceText(text)}`.toLowerCase();
    if (["access deactivated", "account deactivated", "deleted or deactivated", "deactivated", "disabled", "banned", "suspended", "封禁", "停用", "禁用"].some((w) => haystack.includes(w))) {
      return "banned";
    }
    if (["verify", "verification", "otp", "confirm", "验证码", "安全代码", "認証コード", "one-time", "passcode"].some((w) => haystack.includes(w))) {
      return "verification";
    }
    if (["invite", "invitation", "workspace", "team", "加入团队", "邀请"].some((w) => haystack.includes(w))) {
      return "invite";
    }
    if (["password", "security", "sign-in", "login", "2fa", "mfa", "alert", "安全", "登录", "密码"].some((w) => haystack.includes(w))) {
      return "security";
    }
    if (["unsubscribe", "newsletter", "promo", "offer", "discount", "billing", "invoice", "优惠", "账单", "订阅"].some((w) => haystack.includes(w))) {
      return "promotion";
    }
    return ["verification", "invite", "security", "promotion", "banned", "other"].includes(raw) ? raw : "other";
  }

  function normalizeMailService(value, text = "") {
    const raw = coerceText(value).toLowerCase();
    const haystack = `${raw} ${coerceText(text)}`.toLowerCase();
    const patterns = [
      ["openai", ["openai.com", "chatgpt.com", "chatgpt", "openai"]],
      ["microsoft", ["microsoft.com", "accountprotection.microsoft.com", "outlook.com", "office365", "microsoft"]],
      ["google", ["google.com", "gmail.com", "google"]],
      ["apple", ["apple.com", "icloud.com", "apple id", "icloud"]],
      ["github", ["github.com", "github"]],
      ["cloudflare", ["cloudflare.com", "cloudflare"]],
      ["amazon", ["amazon.com", "amazonaws.com", "aws.amazon.com", "amazon web services"]],
      ["discord", ["discord.com", "discord"]],
    ];
    for (const [service, needles] of patterns) {
      if (needles.some((needle) => haystack.includes(needle))) return service;
    }
    return MAIL_SERVICE_LABELS[raw] ? raw : "other";
  }

  function upsertMessages(existing, incoming, ignoredSet = new Set()) {
    const map = new Map();
    const nowIso = new Date().toISOString();
    const list = Array.isArray(existing) ? existing : [];
    list.forEach((msg) => {
      if (!msg || typeof msg !== "object") return;
      const key = messageKey(msg);
      if (!key || ignoredSet.has(key)) return;
      map.set(key, msg);
    });
    (Array.isArray(incoming) ? incoming : []).forEach((msg) => {
      if (!msg || typeof msg !== "object") return;
      const key = messageKey(msg);
      if (!key || ignoredSet.has(key)) return;
      const prev = map.get(key) || {};
      map.set(key, {
        ...prev,
        ...msg,
        cached_at: msg.cached_at || prev.cached_at || nowIso,
      });
    });
    return Array.from(map.values()).sort((a, b) => messageSortValue(b) - messageSortValue(a));
  }

  function filterMessages(messages, payload = {}) {
    const query = coerceText(payload.query).toLowerCase();
    const sender = coerceText(payload.sender).toLowerCase();
    const source = coerceText(payload.source || "all").toLowerCase();
    const mailType = coerceText(payload.mail_type || "all").toLowerCase();
    const service = coerceText(payload.service || "all").toLowerCase();
    const category = coerceText(payload.category || "all").toLowerCase();
    const account = coerceText(payload.account).toLowerCase();
    const accountsFilter = new Set(
      (Array.isArray(payload.accounts) ? payload.accounts : [])
        .map((item) => coerceText(item).toLowerCase())
        .filter((item) => item.includes("@")),
    );

    const out = [];
    for (const rawMsg of Array.isArray(messages) ? messages : []) {
      const msg = { ...rawMsg };
      const haystack = [
        msg.account,
        msg.sender,
        msg.subject,
        msg.preview,
        msg.body,
        msg.folder,
        msg.provider,
        msg.mail_type_label,
        msg.mail_service_label,
      ].map((v) => String(v || "")).join(" ").toLowerCase();

      if (query && !haystack.includes(query)) continue;
      if (sender && !String(msg.sender || "").toLowerCase().includes(sender)) continue;
      if (source !== "all" && source !== String(msg.source || "").toLowerCase()) continue;

      const classificationText = [msg.sender, msg.subject, msg.preview, msg.body, msg.html_body, msg.mail_type_label].map((v) => String(v || "")).join(" ");
      const normalizedType = normalizeMailType(msg.mail_type, classificationText);
      if (mailType !== "all" && mailType !== normalizedType) continue;

      const normalizedService = normalizeMailService(msg.mail_service, [msg.sender, msg.subject, msg.preview, msg.body, msg.html_body, msg.mail_service_label].map((v) => String(v || "")).join(" "));
      msg.mail_type = normalizedType;
      msg.mail_service = normalizedService;
      msg.mail_service_label = MAIL_SERVICE_LABELS[normalizedService] || "其他";
      if (service !== "all" && service !== normalizedService) continue;

      if (category !== "all" && category !== String(msg.category || "").toLowerCase()) continue;
      const msgAccount = coerceText(msg.account).toLowerCase();
      if (accountsFilter.size && !accountsFilter.has(msgAccount)) continue;
      if (account && !msgAccount.includes(account)) continue;
      out.push(msg);
    }
    return out.sort((a, b) => messageSortValue(b) - messageSortValue(a));
  }

  function buildAccountActivity(messages) {
    const activity = {};
    const latestKeys = new Map();
    for (const msg of Array.isArray(messages) ? messages : []) {
      const account = coerceText(msg?.account).toLowerCase();
      if (!account) continue;
      if (!activity[account]) activity[account] = { count: 0, last_received_at: "" };
      activity[account].count += 1;
      const receivedAt = coerceText(msg?.received_at || msg?.cached_at);
      const ts = parseTimestamp(receivedAt);
      if (receivedAt && (!latestKeys.has(account) || ts > latestKeys.get(account))) {
        latestKeys.set(account, ts);
        activity[account].last_received_at = receivedAt;
      }
    }
    return activity;
  }

  function queryMessages(allMessages, params = {}) {
    const rawLimit = Number(params.limit || 80);
    const limit = Number.isFinite(rawLimit) ? Math.max(1, Math.min(Math.trunc(rawLimit), 500)) : 80;
    const rawOffset = Number(params.offset || 0);
    const offset = Number.isFinite(rawOffset) ? Math.max(0, Math.trunc(rawOffset)) : 0;
    const filtered = filterMessages(allMessages, params);
    return {
      success: true,
      messages: filtered.slice(offset, offset + limit),
      count: filtered.length,
      offset,
      limit,
      types: MAIL_TYPE_LABELS,
      account_activity: buildAccountActivity(allMessages),
    };
  }

  function deleteMessages(allMessages, ignoredSet, payload = {}) {
    const existing = Array.isArray(allMessages) ? allMessages : [];
    const nextIgnored = new Set(ignoredSet instanceof Set ? ignoredSet : Array.from(ignoredSet || []));
    const rawMessages = Array.isArray(payload.messages) && payload.messages.length ? payload.messages : null;
    const targets = rawMessages || filterMessages(existing, payload.filter || {});
    const targetKeys = new Set(targets.map((item) => messageKey(item)).filter(Boolean));
    if (!targetKeys.size) {
      return {
        messages: existing,
        ignored: nextIgnored,
        response: {
          success: true,
          deleted: 0,
          cache_removed: 0,
          ignored_added: 0,
          message: "没有匹配到需要清理的缓存邮件",
        },
      };
    }
    const kept = [];
    let removed = 0;
    for (const item of existing) {
      const key = messageKey(item);
      if (targetKeys.has(key)) {
        removed += 1;
        nextIgnored.add(key);
      } else {
        kept.push(item);
      }
    }
    targetKeys.forEach((key) => nextIgnored.add(key));
    return {
      messages: kept,
      ignored: nextIgnored,
      response: {
        success: true,
        deleted: removed,
        cache_removed: removed,
        ignored_added: targetKeys.size,
        message: "已从当前浏览器缓存清理，不会删除远端真实邮箱邮件",
      },
    };
  }

  function extractMessageCodes(message) {
    const out = [];
    const seen = new Set();
    const push = (code) => {
      const clean = coerceText(code);
      if (!clean || seen.has(clean)) return;
      seen.add(clean);
      out.push(clean);
    };
    (Array.isArray(message?.codes) ? message.codes : []).forEach(push);
    const text = [message?.subject, message?.preview, message?.body].map((v) => String(v || "")).join(" ");
    const matches = text.match(/\b[A-Z0-9]{2,4}-[A-Z0-9]{2,4}\b|\b\d{6,8}\b/gi) || [];
    matches.forEach((candidate) => {
      if (/\d/.test(candidate) && candidate !== "000000") push(candidate);
    });
    return out;
  }

  function extractMailCode(allMessages, payload = {}, workspaceId = "public") {
    const email = firstText(payload.email, payload.account).toLowerCase();
    if (!email.includes("@")) {
      throw new Error("缺少有效邮箱地址");
    }
    const filtered = filterMessages(allMessages, {
      query: payload.query || "",
      sender: payload.sender || payload.sender_filter || "",
      source: payload.source || "all",
      mail_type: "verification",
      category: payload.category || "all",
      account: email,
      accounts: [email],
    });
    const codes = [];
    const seen = new Set();
    for (const msg of filtered) {
      for (const code of extractMessageCodes(msg)) {
        if (!seen.has(code)) {
          seen.add(code);
          codes.push(code);
        }
      }
    }
    const latest = filtered[0] || null;
    const latestCode = codes[0] || "";
    return {
      success: true,
      workspace_id: workspaceId,
      email,
      found: Boolean(latestCode),
      code: latestCode,
      codes: codes.slice(0, 10),
      message_count: filtered.length,
      latest_message: latest
        ? {
            account: latest.account || email,
            sender: latest.sender || "",
            subject: latest.subject || "",
            received_at: latest.received_at || latest.cached_at || "",
            provider: latest.provider || latest.source || "",
            mail_type: latest.mail_type || "verification",
            codes: extractMessageCodes(latest),
            preview: latest.preview || "",
          }
        : {},
      source_mode: payload.live ? "live" : "cache",
    };
  }

  function countByValue(rows, getter) {
    const counts = {};
    for (const row of rows) {
      const key = coerceText(getter(row)).toLowerCase() || "unknown";
      counts[key] = (counts[key] || 0) + 1;
    }
    return counts;
  }

  function sortedCountRows(counts, keyName, limit = 12) {
    return Object.entries(counts)
      .sort((a, b) => (b[1] - a[1]) || a[0].localeCompare(b[0]))
      .slice(0, limit)
      .map(([key, count]) => ({ [keyName]: key, count }));
  }

  function localDayKey(isoOrDateStr, tzOffsetMinutes = 480) {
    const ts = parseTimestamp(isoOrDateStr);
    if (!ts) return "";
    const shifted = new Date(ts + tzOffsetMinutes * 60000);
    return shifted.toISOString().slice(0, 10);
  }

  function buildDashboardStats(options = {}) {
    const days = Math.max(1, Math.min(Number(options.days || 30) || 30, 365));
    const limit = Math.max(1, Math.min(Number(options.limit || 300) || 300, 1000));
    const tzOffsetMinutes = Math.max(-720, Math.min(Number(options.tzOffsetMinutes ?? 480), 840));
    const appVersion = options.appVersion || "2.1.0";
    const workspaceId = options.workspaceId || "public";

    const accounts = Array.isArray(options.accounts) ? options.accounts : [];
    const tempAddresses = Array.isArray(options.tempAddresses) ? options.tempAddresses : [];
    const genericAccounts = Array.isArray(options.genericAccounts) ? options.genericAccounts : [];
    const refreshResults = Array.isArray(options.refreshResults) ? options.refreshResults : [];
    const messages = Array.isArray(options.messages) ? options.messages : [];

    const nowShifted = new Date(Date.now() + tzOffsetMinutes * 60000);
    const todayKey = nowShifted.toISOString().slice(0, 10);
    const startShifted = new Date(nowShifted.getTime() - (days - 1) * 86400000);
    const startKey = startShifted.toISOString().slice(0, 10);
    const sevenShifted = new Date(nowShifted.getTime() - 6 * 86400000);
    const sevenKey = sevenShifted.toISOString().slice(0, 10);

    const allMailboxes = [
      ...accounts.map((item) => ({ source: "microsoft", email: item.email, status: item.last_status, error_code: item.last_error_code })),
      ...tempAddresses.map((item) => ({ source: "temp", email: item.email, status: item.last_status, error_code: item.last_error_code })),
      ...genericAccounts.map((item) => ({ source: "generic", email: item.email, status: item.last_status, error_code: item.last_error_code })),
    ];

    const mailboxErrorCount = allMailboxes.filter(
      (row) => ["error", "failed"].includes(coerceText(row.status).toLowerCase()) || Boolean(coerceText(row.error_code)),
    ).length;

    let refreshedToday = 0;
    let refreshedWeek = 0;
    for (const row of refreshResults) {
      const dk = localDayKey(row?.refreshed_at, tzOffsetMinutes);
      if (!dk) continue;
      if (dk === todayKey) refreshedToday += 1;
      if (dk >= sevenKey) refreshedWeek += 1;
    }

    const messageDaily = {};
    let messageToday = 0;
    let messageWeek = 0;
    let latestMessageAt = "";
    let latestMessageTs = 0;

    const bannedDaily = {};
    const bannedDomains = {};
    const bannedRecipients = {};
    const bannedMessages = [];
    let unknownDayCount = 0;

    for (const message of messages) {
      const rawDate = message.received_at || message.cached_at;
      const ts = parseTimestamp(rawDate);
      const dk = localDayKey(rawDate, tzOffsetMinutes);
      if (dk) {
        if (dk >= startKey) messageDaily[dk] = (messageDaily[dk] || 0) + 1;
        if (dk === todayKey) messageToday += 1;
        if (dk >= sevenKey) messageWeek += 1;
      }
      if (ts > latestMessageTs) {
        latestMessageTs = ts;
        latestMessageAt = new Date(ts).toISOString();
      }

      const hay = [message.sender, message.subject, message.preview, message.body, message.html_body, message.mail_type_label].map((v) => String(v || "")).join(" ");
      if (normalizeMailType(message.mail_type, hay) === "banned") {
        if (!dk) {
          unknownDayCount += 1;
        } else if (dk >= startKey) {
          bannedDaily[dk] = (bannedDaily[dk] || 0) + 1;
        } else {
          continue;
        }
        const recipient = firstText(message.account, message.recipient, message.to, message.email).toLowerCase();
        const domain = recipient.includes("@") ? recipient.split("@")[1] : "";
        if (recipient) bannedRecipients[recipient] = (bannedRecipients[recipient] || 0) + 1;
        if (domain) bannedDomains[domain] = (bannedDomains[domain] || 0) + 1;
        bannedMessages.push({
          recipient,
          subject: coerceText(message.subject),
          sender: coerceText(message.sender),
          received_at: coerceText(rawDate),
          local_day: dk || "unknown",
          source: coerceText(message.source || message.provider),
          preview: coerceText(message.preview).slice(0, 180),
        });
      }
    }

    bannedMessages.sort((a, b) => parseTimestamp(b.received_at) - parseTimestamp(a.received_at));

    const dailyRows = [];
    const messageDailyRows = [];
    for (let i = 0; i < days; i += 1) {
      const dayStr = new Date(startShifted.getTime() + i * 86400000).toISOString().slice(0, 10);
      dailyRows.push({ date: dayStr, count: bannedDaily[dayStr] || 0 });
      messageDailyRows.push({ date: dayStr, count: messageDaily[dayStr] || 0 });
    }

    const bannedTotal = dailyRows.reduce((sum, item) => sum + item.count, 0) + unknownDayCount;
    const last7Banned = dailyRows.filter((row) => row.date >= sevenKey).reduce((sum, row) => sum + row.count, 0);

    let riskLevel = "normal";
    let riskReason = "no_recent_risk";
    if ((bannedDaily[todayKey] || 0) > 0) {
      riskLevel = "high";
      riskReason = "today_banned_mail";
    } else if (last7Banned > 0) {
      riskLevel = "warning";
      riskReason = "recent_banned_mail";
    } else if (mailboxErrorCount > 0) {
      riskLevel = "attention";
      riskReason = "mailbox_errors";
    } else if (!messages.length) {
      riskLevel = "unknown";
      riskReason = "no_cached_mail";
    }

    return {
      success: true,
      version: appVersion,
      generated_at: new Date().toISOString(),
      workspace_id: workspaceId,
      timezone_offset_minutes: tzOffsetMinutes,
      days,
      mailboxes: {
        total: allMailboxes.length,
        microsoft: accounts.length,
        temp: tempAddresses.length,
        generic: genericAccounts.length,
        error: mailboxErrorCount,
        status: sortedCountRows(countByValue(allMailboxes, (row) => row.status || "idle"), "status"),
        sources: sortedCountRows(countByValue(allMailboxes, (row) => row.source || "unknown"), "source"),
        errors: sortedCountRows(countByValue(allMailboxes.filter((row) => coerceText(row.error_code)), (row) => row.error_code), "error_code"),
      },
      refresh: {
        saved_total: refreshResults.length,
        today: refreshedToday,
        last_7_days: refreshedWeek,
        plans: sortedCountRows(countByValue(refreshResults, (row) => row?.plan_type || row?.auth_file?.plan_type || row?.auth_file?.chatgpt_plan_type || "unknown"), "plan_type"),
      },
      messages: {
        cached_total: messages.length,
        today: messageToday,
        last_7_days: messageWeek,
        latest_at: latestMessageAt,
        daily: messageDailyRows,
        types: sortedCountRows(countByValue(messages, (row) => normalizeMailType(row.mail_type, `${row.sender || ""} ${row.subject || ""} ${row.preview || ""} ${row.body || ""}`)), "type"),
        sources: sortedCountRows(countByValue(messages, (row) => row.source || row.provider || "unknown"), "source"),
      },
      risk: {
        level: riskLevel,
        reason: riskReason,
      },
      banned_mail: {
        total: bannedTotal,
        today: bannedDaily[todayKey] || 0,
        last_7_days: last7Banned,
        unique_recipients: Object.keys(bannedRecipients).length,
        unknown_day_count: unknownDayCount,
        daily: dailyRows,
        domains: sortedCountRows(bannedDomains, "domain", 20),
        recipients: sortedCountRows(bannedRecipients, "recipient", 50),
        messages: bannedMessages.slice(0, limit),
      },
    };
  }

  function openDatabase() {
    if (typeof indexedDB === "undefined") {
      return Promise.resolve(null);
    }
    return new Promise((resolve) => {
      try {
        const req = indexedDB.open(DB_NAME, DB_VERSION);
        req.onupgradeneeded = () => {
          const db = req.result;
          if (!db.objectStoreNames.contains(STORE_MESSAGES)) {
            db.createObjectStore(STORE_MESSAGES, { keyPath: "workspace_id" });
          }
          if (!db.objectStoreNames.contains(STORE_IGNORED)) {
            db.createObjectStore(STORE_IGNORED, { keyPath: "workspace_id" });
          }
        };
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => resolve(null);
      } catch {
        resolve(null);
      }
    });
  }

  async function idbGet(storeName, workspaceId) {
    const db = await openDatabase();
    if (!db) {
      return MEMORY_FALLBACK.get(`${storeName}:${workspaceId}`) || null;
    }
    return new Promise((resolve) => {
      try {
        const tx = db.transaction(storeName, "readonly");
        const req = tx.objectStore(storeName).get(workspaceId);
        req.onsuccess = () => resolve(req.result || null);
        req.onerror = () => resolve(null);
      } catch {
        resolve(null);
      }
    });
  }

  async function idbPut(storeName, value) {
    const db = await openDatabase();
    if (!db) {
      MEMORY_FALLBACK.set(`${storeName}:${value.workspace_id}`, value);
      return true;
    }
    return new Promise((resolve) => {
      try {
        const tx = db.transaction(storeName, "readwrite");
        tx.objectStore(storeName).put(value);
        tx.oncomplete = () => resolve(true);
        tx.onerror = () => resolve(false);
      } catch {
        resolve(false);
      }
    });
  }

  async function loadMessages(workspaceId = "public") {
    const record = await idbGet(STORE_MESSAGES, workspaceId);
    return Array.isArray(record?.messages) ? record.messages : [];
  }

  async function saveMessages(workspaceId = "public", messages = []) {
    await idbPut(STORE_MESSAGES, { workspace_id: workspaceId, messages, updated_at: new Date().toISOString() });
  }

  async function loadIgnored(workspaceId = "public") {
    const record = await idbGet(STORE_IGNORED, workspaceId);
    return new Set(Array.isArray(record?.keys) ? record.keys : []);
  }

  async function saveIgnored(workspaceId = "public", ignoredSet = new Set()) {
    await idbPut(STORE_IGNORED, { workspace_id: workspaceId, keys: Array.from(ignoredSet), updated_at: new Date().toISOString() });
  }

  async function mergeIncomingMessages(workspaceId = "public", incoming = []) {
    const [existing, ignored] = await Promise.all([loadMessages(workspaceId), loadIgnored(workspaceId)]);
    const merged = upsertMessages(existing, incoming, ignored);
    await saveMessages(workspaceId, merged);
    return merged;
  }

  async function exportFullBackup(workspaceId = "public") {
    const [messages, ignored] = await Promise.all([loadMessages(workspaceId), loadIgnored(workspaceId)]);
    const localEntries = {};
    if (typeof localStorage !== "undefined") {
      for (let i = 0; i < localStorage.length; i += 1) {
        const key = localStorage.key(i);
        if (key && key.includes("ctgptm.")) {
          localEntries[key] = localStorage.getItem(key);
        }
      }
    }
    return {
      format: "gpt-account-manager-backup-v2",
      exported_at: new Date().toISOString(),
      workspace_id: workspaceId,
      local_storage: localEntries,
      messages,
      ignored_keys: Array.from(ignored),
    };
  }

  function uint8ToBase64(bytes) {
    if (typeof Buffer !== "undefined") {
      return Buffer.from(bytes).toString("base64");
    }
    let bin = "";
    for (let i = 0; i < bytes.length; i += 1) {
      bin += String.fromCharCode(bytes[i]);
    }
    return btoa(bin);
  }

  function base64ToUint8(b64) {
    if (typeof Buffer !== "undefined") {
      return new Uint8Array(Buffer.from(b64, "base64"));
    }
    const bin = atob(b64);
    const out = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i += 1) {
      out[i] = bin.charCodeAt(i);
    }
    return out;
  }

  async function deriveAesKey(passphrase, saltBytes, usage) {
    const cryptoObj = typeof globalThis !== "undefined" ? globalThis.crypto : null;
    if (!cryptoObj?.subtle) {
      throw new Error("当前运行环境不支持 WebCrypto 加密");
    }
    const secret = String(passphrase || "");
    if (!secret) {
      throw new Error("请输入加密口令");
    }
    const baseKey = await cryptoObj.subtle.importKey(
      "raw",
      new TextEncoder().encode(secret),
      "PBKDF2",
      false,
      ["deriveKey"],
    );
    return cryptoObj.subtle.deriveKey(
      {
        name: "PBKDF2",
        salt: saltBytes,
        iterations: 150000,
        hash: "SHA-256",
      },
      baseKey,
      { name: "AES-GCM", length: 256 },
      false,
      usage,
    );
  }

  async function encryptBackupPayload(bundle, passphrase) {
    const cryptoObj = typeof globalThis !== "undefined" ? globalThis.crypto : null;
    if (!cryptoObj?.subtle) {
      throw new Error("当前运行环境不支持 WebCrypto 加密");
    }
    const salt = cryptoObj.getRandomValues(new Uint8Array(16));
    const iv = cryptoObj.getRandomValues(new Uint8Array(12));
    const key = await deriveAesKey(passphrase, salt, ["encrypt"]);
    const plaintext = new TextEncoder().encode(JSON.stringify(bundle));
    const cipherBuf = await cryptoObj.subtle.encrypt({ name: "AES-GCM", iv }, key, plaintext);
    return {
      format: "gam-encrypted-backup-v1",
      kdf: "PBKDF2-SHA256",
      iterations: 150000,
      cipher: "AES-GCM",
      exported_at: new Date().toISOString(),
      salt: uint8ToBase64(salt),
      iv: uint8ToBase64(iv),
      ciphertext: uint8ToBase64(new Uint8Array(cipherBuf)),
    };
  }

  async function decryptBackupPayload(envelope, passphrase) {
    const cryptoObj = typeof globalThis !== "undefined" ? globalThis.crypto : null;
    if (!cryptoObj?.subtle) {
      throw new Error("当前运行环境不支持 WebCrypto 解密");
    }
    if (!envelope || envelope.format !== "gam-encrypted-backup-v1" || !envelope.salt || !envelope.iv || !envelope.ciphertext) {
      throw new Error("无效的加密备份格式");
    }
    const salt = base64ToUint8(envelope.salt);
    const iv = base64ToUint8(envelope.iv);
    const cipherBytes = base64ToUint8(envelope.ciphertext);
    const key = await deriveAesKey(passphrase, salt, ["decrypt"]);
    let plainBuf = null;
    try {
      plainBuf = await cryptoObj.subtle.decrypt({ name: "AES-GCM", iv }, key, cipherBytes);
    } catch {
      throw new Error("加密口令错误或备份文件已损坏");
    }
    return JSON.parse(new TextDecoder().decode(plainBuf));
  }

  async function importFullBackup(workspaceId = "public", bundle = {}, passphrase = "") {
    if (!bundle || typeof bundle !== "object") throw new Error("无效备份文件");
    let resolved = bundle;
    if (bundle.format === "gam-encrypted-backup-v1") {
      resolved = await decryptBackupPayload(bundle, passphrase);
    }
    if (!resolved || typeof resolved !== "object") throw new Error("无效备份内容");
    if (resolved.local_storage && typeof resolved.local_storage === "object" && typeof localStorage !== "undefined") {
      Object.entries(resolved.local_storage).forEach(([key, value]) => {
        if ((key.includes("ctgptm.") || key.startsWith("gam.")) && typeof value === "string") {
          localStorage.setItem(key, value);
        }
      });
    }
    if (Array.isArray(resolved.ignored_keys)) {
      const currentIgnored = await loadIgnored(workspaceId);
      resolved.ignored_keys.forEach((k) => currentIgnored.add(String(k)));
      await saveIgnored(workspaceId, currentIgnored);
    }
    if (Array.isArray(resolved.messages)) {
      await mergeIncomingMessages(workspaceId, resolved.messages);
    }
    return true;
  }

  const api = {
    MAIL_TYPE_LABELS,
    MAIL_SERVICE_LABELS,
    messageKey,
    normalizeMailType,
    normalizeMailService,
    upsertMessages,
    filterMessages,
    queryMessages,
    deleteMessages,
    extractMailCode,
    buildDashboardStats,
    loadMessages,
    saveMessages,
    loadIgnored,
    saveIgnored,
    mergeIncomingMessages,
    exportFullBackup,
    importFullBackup,
    encryptBackupPayload,
    decryptBackupPayload,
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (rootScope) {
    rootScope.GAM = rootScope.GAM || {};
    rootScope.GAM.localStore = api;
  }
}(typeof window !== "undefined" ? window : globalThis));
