export const MAIL_TYPE_LABELS = {
  verification: "verification",
  invite: "invite",
  security: "security",
  promotion: "promotion",
  banned: "banned",
  other: "other",
};

export const MAIL_SERVICE_LABELS = {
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

export function coerceText(value) {
  return value === null || value === undefined ? "" : String(value).trim();
}

export function firstText(...values) {
  for (const val of values) {
    const text = coerceText(val);
    if (text) return text;
  }
  return "";
}

export function normalizeBaseUrl(value) {
  let clean = coerceText(value).replace(/\/+$/, "");
  if (clean && !/^https?:\/\//i.test(clean)) {
    clean = `https://${clean}`;
  }
  return clean;
}

export class WorkerEngineError extends Error {
  constructor(message, code = "bad_request", hint = "", retryable = false) {
    super(message);
    this.code = code;
    this.hint = hint;
    this.retryable = retryable;
  }
}

export function isPrivateHostname(hostname) {
  const host = coerceText(hostname).toLowerCase().replace(/^\[|\]$/g, "");
  if (!host) return true;
  if (
    host === "localhost"
    || host.endsWith(".localhost")
    || host.endsWith(".local")
    || host.endsWith(".internal")
  ) {
    return true;
  }
  if (host === "::1" || host === "::" || host.startsWith("fe80:") || host.startsWith("fc") || host.startsWith("fd")) {
    return true;
  }
  const ipv4 = host.match(/^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/);
  if (ipv4) {
    const [a, b] = [Number(ipv4[1]), Number(ipv4[2])];
    if (a === 127 || a === 10 || a === 0) return true;
    if (a === 169 && b === 254) return true;
    if (a === 172 && b >= 16 && b <= 31) return true;
    if (a === 192 && b === 168) return true;
    if (a === 100 && b >= 64 && b <= 127) return true;
  }
  return false;
}

export function validatePublicUrl(rawUrl, label = "目标地址") {
  const clean = coerceText(rawUrl);
  let parsed;
  try {
    parsed = new URL(clean);
  } catch {
    throw new WorkerEngineError(`${label} 格式无效`, "invalid_url", "请确认地址以 http:// 或 https:// 开头。");
  }
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    throw new WorkerEngineError(`${label} 必须使用 http 或 https`, "invalid_url");
  }
  if (parsed.username || parsed.password) {
    throw new WorkerEngineError(`${label} 不允许在 URL 中内嵌凭据`, "invalid_url");
  }
  if (isPrivateHostname(parsed.hostname)) {
    throw new WorkerEngineError(
      `${label} 为本机或私网地址（${parsed.hostname}），Cloudflare 云端无法访问`,
      "requires_local_engine",
      "请下载并在本机双击运行便携版，然后点击右上角切换到「本机便携引擎」。",
      false,
    );
  }
  return parsed;
}

export async function safeFetchText(
  url,
  {
    method = "GET",
    headers = {},
    body = undefined,
    timeoutMs = 20000,
    maxBytes = 262144,
    allowRedirects = false,
  } = {},
) {
  validatePublicUrl(url);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(url, {
      method,
      headers,
      body,
      redirect: allowRedirects ? "follow" : "error",
      signal: controller.signal,
    });
    if (!response.body) {
      return { status: response.status, ok: response.ok, text: "" };
    }
    const reader = response.body.getReader();
    const chunks = [];
    let total = 0;
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      if (value) {
        total += value.byteLength;
        if (total > maxBytes) {
          await reader.cancel();
          throw new WorkerEngineError(`上游响应体积超过 ${Math.round(maxBytes / 1024)}KB 上限`, "response_too_large");
        }
        chunks.push(value);
      }
    }
    const merged = new Uint8Array(total);
    let offset = 0;
    for (const chunk of chunks) {
      merged.set(chunk, offset);
      offset += chunk.byteLength;
    }
    return {
      status: response.status,
      ok: response.ok,
      text: new TextDecoder("utf-8", { fatal: false }).decode(merged),
    };
  } finally {
    clearTimeout(timer);
  }
}

export function stripHtml(raw) {
  const text = String(raw || "");
  if (!text) return "";
  return text
    .replace(/<\s*(script|style)\b[^>]*>[\s\S]*?<\/\s*\1\s*>/gi, " ")
    .replace(/<[^>]+>/g, " ")
    .replace(/&nbsp;/gi, " ")
    .replace(/&amp;/gi, "&")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/&quot;/gi, '"')
    .replace(/&#39;/gi, "'")
    .replace(/\s+/g, " ")
    .trim();
}

export function sanitizeEmailHtml(value) {
  let text = String(value || "");
  if (!text) return "";
  text = text.replace(/<\s*(script|iframe|object|embed|form|input|button|select|textarea)\b[\s\S]*?<\/\s*\1\s*>/gi, "");
  text = text.replace(/<\s*(script|iframe|object|embed|form|input|button|select|textarea|meta)\b[^>]*>/gi, "");
  text = text.replace(/\s+on[a-z]+\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)/gi, "");
  text = text.replace(/\s+(href|src)\s*=\s*(['"])\s*javascript:[^'"]*\2/gi, "");
  text = text.replace(/\s+(href|src)\s*=\s*javascript:[^\s>]+/gi, "");
  return text;
}

export function extractLinks(text) {
  const matches = String(text || "").match(/https?:\/\/[^\s<>'")]+/g) || [];
  const clean = [];
  const seen = new Set();
  for (const raw of matches) {
    const link = raw.replace(/[.,;\]]+$/, "");
    if (link && !seen.has(link)) {
      seen.add(link);
      clean.push(link);
    }
  }
  return clean.slice(0, 12);
}

export function extractCodes(text) {
  const raw = String(text || "");
  const clean = raw.includes("<") ? stripHtml(raw) : raw;
  const found = [];
  const seen = new Set();
  const patterns = [
    /(?<!\d)(\d{6,8})(?!\d)/g,
    /\b([A-Z0-9]{2,4}-[A-Z0-9]{2,4})\b/gi,
    /(?<![A-Za-z0-9])([A-Z0-9]{6,8})(?![A-Za-z0-9])/gi,
  ];
  for (const regex of patterns) {
    for (const match of clean.matchAll(regex)) {
      const code = match[1];
      const lower = code.toLowerCase();
      if (lower === "ffffff" || lower === "000000") continue;
      if (code.includes("-")) {
        if (!(/[A-Za-z]/.test(code) && /\d/.test(code))) continue;
      } else if (!/^\d+$/.test(code) && !(/[A-Za-z]/.test(code) && /\d/.test(code))) {
        continue;
      }
      if (!seen.has(code)) {
        seen.add(code);
        found.push(code);
      }
    }
  }
  return found.slice(0, 10);
}

export function extractCodesFromStructured(rawOrObj) {
  const preferred = [];
  const textValues = [];

  function visit(value, depth = 0) {
    if (depth > 8 || value === null || value === undefined) return;
    if (Array.isArray(value)) {
      for (let i = 0; i < Math.min(value.length, 100); i += 1) {
        visit(value[i], depth + 1);
      }
      return;
    }
    if (typeof value === "object") {
      for (const [k, child] of Object.entries(value)) {
        const lower = k.trim().toLowerCase();
        if (lower === "code" || lower === "otp" || lower === "verification_code" || lower === "verificationcode") {
          if (typeof child === "string" || typeof child === "number") {
            const cleaned = String(child).trim();
            if (cleaned && cleaned !== "0" && /^[A-Za-z0-9-]{4,12}$/.test(cleaned)) {
              preferred.push(cleaned);
              continue;
            }
          }
        }
        if (["text", "html", "body", "subject", "content", "message", "textbody", "htmlbody", "preview"].includes(lower)) {
          if (typeof child === "string" && child.trim()) {
            textValues.push(child);
          }
        }
        visit(child, depth + 1);
      }
      return;
    }
    if (typeof value === "string" && value.trim()) {
      textValues.push(value);
    }
  }

  let decoded = rawOrObj;
  if (typeof rawOrObj === "string") {
    try {
      decoded = JSON.parse(rawOrObj);
    } catch {
      decoded = rawOrObj;
    }
  }
  visit(decoded, 0);

  const seen = new Set();
  const codes = [];
  for (const item of preferred) {
    if (!seen.has(item)) {
      seen.add(item);
      codes.push(item);
    }
  }
  for (const snippet of textValues) {
    for (const c of extractCodes(snippet)) {
      if (!seen.has(c)) {
        seen.add(c);
        codes.push(c);
      }
    }
  }
  return codes.slice(0, 10);
}

export function classifyMailType(text = "") {
  const haystack = String(text || "").toLowerCase();
  if (["access deactivated", "account deactivated", "deleted or deactivated", "deactivated", "disabled", "banned", "suspended", "封禁", "停用", "禁用"].some((w) => haystack.includes(w))) {
    return "banned";
  }
  if (["verify", "verification", "otp", "confirm", "验证码", "安全代码", "認証コード", "one-time", "passcode", "code"].some((w) => haystack.includes(w))) {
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
  return "other";
}

export function classifyMailService(text = "") {
  const haystack = String(text || "").toLowerCase();
  const rules = [
    ["openai", ["openai.com", "chatgpt.com", "chatgpt", "openai"]],
    ["microsoft", ["microsoft.com", "accountprotection.microsoft.com", "outlook.com", "office365", "microsoft"]],
    ["google", ["google.com", "gmail.com", "google"]],
    ["apple", ["apple.com", "icloud.com", "apple id", "icloud"]],
    ["github", ["github.com", "github"]],
    ["cloudflare", ["cloudflare.com", "cloudflare"]],
    ["amazon", ["amazon.com", "amazonaws.com", "aws.amazon.com", "amazon web services"]],
    ["discord", ["discord.com", "discord"]],
  ];
  for (const [service, needles] of rules) {
    if (needles.some((needle) => haystack.includes(needle))) return service;
  }
  return "other";
}

export function normalizeMessage(kwargs = {}) {
  const subject = coerceText(kwargs.subject);
  const rawBody = coerceText(kwargs.body);
  const htmlBody = sanitizeEmailHtml(coerceText(kwargs.html_body));
  const htmlText = stripHtml(htmlBody);
  let bodyText = rawBody.includes("<") ? stripHtml(rawBody) : rawBody;
  if (!bodyText && htmlText) bodyText = htmlText;
  const fullText = `${subject}\n${bodyText}\n${htmlText}`;
  const links = extractLinks(`${bodyText}\n${htmlBody}`);
  const codes = extractCodes(fullText);
  const classificationText = `${kwargs.sender || ""} ${subject} ${fullText}`;
  const mailType = classifyMailType(classificationText);
  const mailService = classifyMailService(classificationText);

  return {
    ...kwargs,
    source: kwargs.source || "microsoft",
    mail_type: mailType,
    mail_type_label: MAIL_TYPE_LABELS[mailType] || "other",
    mail_service: mailService,
    mail_service_label: MAIL_SERVICE_LABELS[mailService] || "其他",
    body: bodyText.slice(0, 6000),
    html_body: htmlBody.slice(0, 200000),
    preview: (bodyText || subject).replace(/\s+/g, " ").trim().slice(0, 260),
    codes,
    links,
  };
}

function decodeQuotedPrintable(input) {
  return String(input || "")
    .replace(/=\r?\n/g, "")
    .replace(/=([0-9A-F]{2})/gi, (_, hex) => {
      try {
        return String.fromCharCode(parseInt(hex, 16));
      } catch {
        return _;
      }
    });
}

function decodeMimeWord(header) {
  return String(header || "").replace(/=\?([^?]+)\?([BQ])\?([^?]*)\?=/gi, (_, _charset, enc, data) => {
    try {
      if (enc.toUpperCase() === "B") {
        const binary = atob(data);
        const bytes = Uint8Array.from(binary, (ch) => ch.charCodeAt(0));
        return new TextDecoder("utf-8", { fatal: false }).decode(bytes);
      }
      const qp = decodeQuotedPrintable(data.replace(/_/g, " "));
      const bytes = Uint8Array.from(qp, (ch) => ch.charCodeAt(0));
      return new TextDecoder("utf-8", { fatal: false }).decode(bytes);
    } catch {
      return data;
    }
  });
}

export function parseRawEmail(rawText) {
  const raw = String(rawText || "").replace(/\r\n/g, "\n");
  if (!raw.trim()) return { subject: "", sender: "", body: "", html: "", date: "" };
  const splitIdx = raw.indexOf("\n\n");
  const headBlock = splitIdx >= 0 ? raw.slice(0, splitIdx) : raw;
  const bodyBlock = splitIdx >= 0 ? raw.slice(splitIdx + 2) : "";

  const unfoldedHeaders = headBlock.replace(/\n[ \t]+/g, " ");
  const headers = {};
  for (const line of unfoldedHeaders.split("\n")) {
    const colon = line.indexOf(":");
    if (colon > 0) {
      const k = line.slice(0, colon).trim().toLowerCase();
      const v = decodeMimeWord(line.slice(colon + 1).trim());
      headers[k] = v;
    }
  }

  let plain = "";
  let html = "";
  const contentType = String(headers["content-type"] || "");
  const boundaryMatch = contentType.match(/boundary=["']?([^"';\s]+)["']?/i);
  if (boundaryMatch && bodyBlock) {
    const boundary = `--${boundaryMatch[1]}`;
    const parts = bodyBlock.split(boundary);
    for (const part of parts) {
      const idx = part.indexOf("\n\n");
      if (idx < 0) continue;
      const partHead = part.slice(0, idx).toLowerCase();
      let partBody = part.slice(idx + 2).replace(/\n--$/, "").trim();
      if (partHead.includes("content-transfer-encoding: base64")) {
        try {
          const bin = atob(partBody.replace(/\s+/g, ""));
          partBody = new TextDecoder("utf-8", { fatal: false }).decode(Uint8Array.from(bin, (c) => c.charCodeAt(0)));
        } catch {
          // keep raw
        }
      } else if (partHead.includes("content-transfer-encoding: quoted-printable")) {
        partBody = decodeQuotedPrintable(partBody);
      }
      if (partHead.includes("text/html") && !html) html = partBody;
      else if (partHead.includes("text/plain") && !plain) plain = partBody;
    }
  } else {
    let decoded = bodyBlock;
    const cte = String(headers["content-transfer-encoding"] || "").toLowerCase();
    if (cte.includes("base64")) {
      try {
        const bin = atob(decoded.replace(/\s+/g, ""));
        decoded = new TextDecoder("utf-8", { fatal: false }).decode(Uint8Array.from(bin, (c) => c.charCodeAt(0)));
      } catch {
        // keep raw
      }
    } else if (cte.includes("quoted-printable")) {
      decoded = decodeQuotedPrintable(decoded);
    }
    if (contentType.toLowerCase().includes("text/html")) html = decoded;
    else plain = decoded;
  }

  return {
    subject: headers.subject || "",
    sender: headers.from || "",
    date: headers.date || "",
    body: plain || stripHtml(html),
    html,
  };
}
