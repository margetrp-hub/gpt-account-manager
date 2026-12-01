import {
  MAIL_TYPE_LABELS,
  WorkerEngineError,
  coerceText,
  extractCodesFromStructured,
  firstText,
  normalizeBaseUrl,
  normalizeMessage,
  parseRawEmail,
  safeFetchText,
  stripHtml,
  validatePublicUrl,
} from "./normalize.mjs";

const GRAPH_FOLDERS = ["inbox", "junkemail"];

function normalizeGenericMode(value) {
  const text = coerceText(value || "auto").toLowerCase().replace(/_/g, "-");
  const aliases = {
    pop: "pop3",
    "mail-pop": "pop3",
    "mail-pop3": "pop3",
    "mail-imap": "imap",
    "cloud-mail": "cloudmail",
    skymail: "cloudmail",
    "luck-mail": "luckmail",
    "luckmail-api": "luckmail",
    luckyous: "luckmail",
    icloud: "icloud-api",
    "icloud-code": "icloud-api",
    icloudapi: "icloud-api",
    external: "external-api",
    custom: "external-api",
    "custom-api": "external-api",
    http: "external-api",
    rest: "external-api",
    url: "external-api",
  };
  return aliases[text] || text;
}

function classifyMailError(raw, source = "") {
  const msg = coerceText(raw);
  const lower = msg.toLowerCase();
  if (lower.includes("requires_local_engine") || lower.includes("本机便携引擎")) {
    return {
      error_code: "requires_local_engine",
      error_label: "需本机便携引擎",
      error_hint: msg || "该邮箱通道需切换到本机便携引擎执行。",
      retryable: false,
      error_detail: msg.slice(0, 500),
    };
  }
  if (lower.includes("invalid address credential") || (source === "temp" && lower.includes("401"))) {
    return {
      error_code: "temp_invalid_credential",
      error_label: "临时邮箱 JWT 无效",
      error_hint: "导入的 JWT 不是该临时邮箱的地址凭证或已过期，请重新提取。",
      retryable: false,
      error_detail: msg.slice(0, 500),
    };
  }
  if (lower.includes("invalid_grant") || lower.includes("expired") || lower.includes("revoked")) {
    return {
      error_code: "outlook_refresh_expired",
      error_label: "Outlook 收信授权失效",
      error_hint: "当前 refresh_token 已过期或被撤销，请重新授权或更换凭证。",
      retryable: false,
      error_detail: msg.slice(0, 500),
    };
  }
  if (source === "microsoft" && (lower.includes("insufficient_scope") || lower.includes("mail.read") || lower.includes("scope") || lower.includes("403"))) {
    return {
      error_code: "requires_local_engine",
      error_label: "Graph 权限不足，可切本机走 IMAP",
      error_hint: "该 Outlook 凭证缺少 Graph Mail.Read 权限；请点击右上角切换并启动本机便携版走 IMAP 收信。",
      retryable: false,
      error_detail: msg.slice(0, 500),
    };
  }
  if (source === "generic" && lower.includes("icloud")) {
    return {
      error_code: "icloud_api_failed",
      error_label: "iCloud API 取信失败",
      error_hint: "请检查 iCloud 分享链接或 API 地址、apikey 是否有效。",
      retryable: true,
      error_detail: msg.slice(0, 500),
    };
  }
  return {
    error_code: "mail_fetch_failed",
    error_label: "收信失败",
    error_hint: "请检查邮箱凭证、接口地址与网络后重试。",
    retryable: true,
    error_detail: msg.slice(0, 500),
  };
}

async function getMicrosoftGraphToken(account) {
  const attempts = [
    {
      url: "https://login.microsoftonline.com/consumers/oauth2/v2.0/token",
      scope: "https://graph.microsoft.com/Mail.Read offline_access",
    },
    {
      url: "https://login.microsoftonline.com/common/oauth2/v2.0/token",
      scope: "https://graph.microsoft.com/Mail.Read offline_access",
    },
  ];
  let lastError = "";
  for (const attempt of attempts) {
    const body = new URLSearchParams({
      client_id: account.client_id,
      grant_type: "refresh_token",
      refresh_token: account.refresh_token,
      scope: attempt.scope,
    });
    const res = await safeFetchText(attempt.url, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded", Accept: "application/json" },
      body: body.toString(),
      timeoutMs: 20000,
      maxBytes: 262144,
    });
    let payload = {};
    try {
      payload = JSON.parse(res.text || "{}");
    } catch {
      payload = {};
    }
    if (res.ok && payload.access_token) {
      return {
        accessToken: String(payload.access_token),
        rotatedRefreshToken: payload.refresh_token && payload.refresh_token !== account.refresh_token
          ? String(payload.refresh_token)
          : "",
      };
    }
    lastError = coerceText(payload.error_description || payload.error || res.text || `HTTP ${res.status}`);
  }
  throw new Error(`Graph token failed: ${lastError}`);
}

export async function fetchMicrosoftGraph(account, { limit = 20, senderFilter = "" } = {}) {
  const { accessToken, rotatedRefreshToken } = await getMicrosoftGraphToken(account);
  const messages = [];
  for (const folder of GRAPH_FOLDERS) {
    const params = new URLSearchParams({
      $select: "id,subject,body,bodyPreview,from,receivedDateTime,webLink",
      $orderby: "receivedDateTime desc",
      $top: String(Math.max(limit, 1)),
    });
    const url = `https://graph.microsoft.com/v1.0/me/mailFolders/${folder}/messages?${params}`;
    const res = await safeFetchText(url, {
      headers: {
        Authorization: `Bearer ${accessToken}`,
        Accept: "application/json",
        Prefer: 'outlook.body-content-type="html"',
      },
      timeoutMs: 25000,
      maxBytes: 1048576,
    });
    if (res.status === 404 && folder === "junkemail") continue;
    if (!res.ok) {
      throw new Error(`Graph fetch failed: ${res.status} ${res.text.slice(0, 220)}`);
    }
    const payload = JSON.parse(res.text || "{}");
    for (const item of Array.isArray(payload.value) ? payload.value : []) {
      const sender = coerceText(item?.from?.emailAddress?.address);
      const subject = coerceText(item?.subject);
      const bodyObj = item?.body || {};
      const content = coerceText(bodyObj.content);
      const preview = coerceText(item?.bodyPreview);
      const isHtml = coerceText(bodyObj.contentType).toLowerCase() === "html" || /<\s*[a-z][^>]*>/i.test(content);
      const htmlBody = isHtml ? content : "";
      const plainBody = isHtml ? (preview || stripHtml(content)) : (content || preview);
      if (senderFilter && !`${sender} ${subject} ${plainBody} ${stripHtml(htmlBody)}`.toLowerCase().includes(senderFilter.toLowerCase())) {
        continue;
      }
      messages.push(normalizeMessage({
        source: "microsoft",
        account: account.email,
        provider: "graph",
        folder,
        mid: coerceText(item?.id),
        sender,
        subject,
        body: plainBody,
        html_body: htmlBody,
        received_at: coerceText(item?.receivedDateTime),
        web_link: coerceText(item?.webLink),
      }));
    }
  }
  return {
    messages: messages.slice(0, limit),
    rotatedRefreshToken,
  };
}

export async function fetchTempMessages(address, { limit = 20, senderFilter = "", defaultWorkerUrl = "" } = {}) {
  const baseUrl = normalizeBaseUrl(address.base_url || defaultWorkerUrl);
  if (!baseUrl || !address.jwt) {
    throw new Error("Temp address requires base_url and jwt");
  }
  const params = new URLSearchParams({
    limit: String(Math.max(limit, 1)),
    offset: "0",
  });
  const headers = {
    Accept: "application/json",
    Authorization: `Bearer ${address.jwt}`,
    ...(address.site_password ? { "x-custom-auth": address.site_password } : {}),
  };

  let res = await safeFetchText(`${baseUrl}/api/parsed_mails?${params}`, { headers, maxBytes: 1048576 });
  if (res.status === 404) {
    res = await safeFetchText(`${baseUrl}/api/mails?${params}`, { headers, maxBytes: 1048576 });
  }
  if (!res.ok) {
    if ((res.status === 401 || res.status === 403) && res.text.includes("Invalid address credential")) {
      throw new Error("临时邮箱 JWT/地址凭证无效：Invalid address credential");
    }
    throw new Error(`临时邮箱 API 返回 HTTP ${res.status}：${res.text.slice(0, 220)}`);
  }
  const payload = JSON.parse(res.text || "{}");
  const rows = Array.isArray(payload?.results) ? payload.results : (Array.isArray(payload?.data?.results) ? payload.data.results : []);
  const messages = [];
  for (const item of rows) {
    const raw = coerceText(item?.raw || item?.raw_blob);
    const parsed = raw ? parseRawEmail(raw) : { subject: "", sender: "", body: "", html: "", date: "" };
    const subject = firstText(parsed.subject, item?.subject);
    const sender = firstText(parsed.sender, item?.source, item?.from);
    const htmlBody = firstText(parsed.html, item?.html);
    const body = firstText(parsed.body, item?.text, item?.body, item?.content, htmlBody) || JSON.stringify(item);
    if (senderFilter && !`${sender} ${subject} ${body}`.toLowerCase().includes(senderFilter.toLowerCase())) {
      continue;
    }
    messages.push(normalizeMessage({
      source: "temp",
      account: address.email,
      provider: "cf-temp",
      folder: "inbox",
      mid: coerceText(item?.id),
      sender,
      subject,
      body,
      html_body: htmlBody,
      received_at: firstText(item?.created_at, item?.date, parsed.date),
      web_link: `${baseUrl}/?jwt=${encodeURIComponent(address.jwt)}`,
    }));
  }
  return messages.slice(0, limit);
}

function normalizeExternalRows(rawText, defaultSender = "", defaultSubject = "") {
  let data;
  try {
    data = rawText.trim() ? JSON.parse(rawText) : {};
  } catch {
    return [{ text: rawText, sender: defaultSender, subject: defaultSubject }];
  }
  if (data && typeof data === "object" && !Array.isArray(data) && !("data" in data)) {
    const hasBody = ["messages", "mails", "mail", "items", "results", "content", "text", "textBody", "html", "htmlBody", "body", "subject", "from", "from_address", "sender"].some((k) => Boolean(data[k]));
    if (!hasBody) {
      const codeVal = data.verificationCode !== undefined && data.verificationCode !== "" && data.verificationCode !== 0
        ? data.verificationCode
        : data.code;
      if (codeVal === undefined || codeVal === null || codeVal === "" || codeVal === 0 || String(codeVal).trim() === "0") {
        return [];
      }
      const cleaned = String(codeVal).trim();
      return [{ code: cleaned, subject: defaultSubject || `验证码 ${cleaned}`, text: `验证码: ${cleaned}`, sender: defaultSender }];
    }
  }
  let body = data && typeof data === "object" && "data" in data ? data.data : data;
  if (body && typeof body === "object" && !Array.isArray(body)) {
    for (const key of ["messages", "mails", "mail", "items", "results", "content"]) {
      if (Array.isArray(body[key])) {
        body = body[key];
        break;
      }
    }
  }
  if (!body) return [];
  if (Array.isArray(body)) {
    return body.filter((item) => item && (typeof item === "object" || typeof item === "string"))
      .map((item) => (typeof item === "object" ? { ...item } : { text: String(item) }));
  }
  if (typeof body === "object") return [{ ...body }];
  return [];
}

function icloudBaseAndQuery(rawUrl) {
  const clean = normalizeBaseUrl(rawUrl);
  const parsed = new URL(clean);
  let path = parsed.pathname.replace(/\/+$/, "");
  for (const endpoint of ["/api/user/email", "/api/user/mail"]) {
    if (path.toLowerCase().endsWith(endpoint)) {
      path = path.slice(0, -endpoint.length).replace(/\/+$/, "");
      break;
    }
  }
  return {
    root: `${parsed.protocol}//${parsed.host}${path}`.replace(/\/+$/, ""),
    query: Object.fromEntries(parsed.searchParams.entries()),
  };
}

export async function fetchIcloudApiMessages(account, { limit = 20, senderFilter = "" } = {}) {
  const rawUrl = normalizeBaseUrl(account.imap_host || account.pop3_host || account.host);
  if (!rawUrl) {
    throw new Error("iCloud API 取信需要配置接口地址或独立分享链接");
  }
  const parsedPath = new URL(rawUrl).pathname.toLowerCase();
  const isShareUrl = parsedPath.includes("/s/") || parsedPath.includes("/api/share/") || parsedPath.includes("/m/");
  let rows = [];
  let webLink = rawUrl;

  if (isShareUrl) {
    const res = await safeFetchText(rawUrl, {
      headers: { Accept: "application/json, text/plain, text/html", "Cache-Control": "no-cache, no-store", Pragma: "no-cache" },
      maxBytes: 262144,
    });
    if (!res.ok) throw new Error(`iCloud Mail fetch failed (HTTP ${res.status})`);
    rows = normalizeExternalRows(res.text, "icloud-api", "iCloud 分享收信");
  } else {
    const { root, query } = icloudBaseAndQuery(rawUrl);
    const apiKey = coerceText(account.password || query.apikey);
    if (!apiKey || !coerceText(account.email).includes("@")) {
      throw new Error("iCloud API 取信需要邮箱地址和 API 密钥，或独立取信链接");
    }
    const qs = new URLSearchParams({ email: account.email, apikey: apiKey });
    const res = await safeFetchText(`${root}/api/user/mail?${qs}`, {
      headers: { Accept: "application/json", "Cache-Control": "no-cache, no-store" },
      maxBytes: 262144,
    });
    if (!res.ok) throw new Error(`iCloud Mail fetch failed (HTTP ${res.status})`);
    let parsedJson = {};
    try {
      parsedJson = res.text.trim() ? JSON.parse(res.text) : {};
    } catch {
      parsedJson = {};
    }
    rows = (parsedJson && typeof parsedJson === "object" && parsedJson.code === 0 && !("data" in parsedJson))
      ? []
      : normalizeExternalRows(res.text, "icloud-api", "iCloud API 收信");
    webLink = root;
  }

  const messages = [];
  for (let i = 0; i < Math.min(rows.length, limit); i += 1) {
    const item = rows[i];
    const subject = firstText(item.subject, item.title, "iCloud 邮件");
    const sender = firstText(item.from, item.from_address, item.sender, "icloud-api");
    const htmlBody = firstText(item.htmlBody, item.html);
    let body = firstText(item.textBody, item.text, item.body, item.content);
    if (!body && item.code) body = `验证码: ${item.code}`;
    if (!body && !htmlBody) body = JSON.stringify(item);
    if (senderFilter && !`${sender} ${subject} ${body}`.toLowerCase().includes(senderFilter.toLowerCase())) continue;

    const structuredCodes = extractCodesFromStructured(item);
    const normalized = normalizeMessage({
      source: "generic",
      account: account.email,
      provider: "icloud-api",
      folder: "inbox",
      mid: firstText(item.id, item.messageId, `icloud-${i}`),
      sender,
      subject,
      body,
      html_body: htmlBody,
      received_at: firstText(item.created_at, item.date, item.received_at, new Date().toISOString()),
      web_link: webLink,
    });
    if (structuredCodes.length) {
      normalized.codes = Array.from(new Set([...structuredCodes, ...(normalized.codes || [])])).slice(0, 10);
    }
    messages.push(normalized);
  }
  return messages.slice(0, limit);
}

export async function fetchExternalApiMessages(account, { limit = 20, senderFilter = "" } = {}) {
  const rawUrl = normalizeBaseUrl(account.imap_host || account.pop3_host || account.host);
  if (!rawUrl) throw new Error("外部 API 取码需要配置 API URL");
  let filledUrl = rawUrl
    .replace(/\{email\}/g, encodeURIComponent(account.email || ""))
    .replace(/\{token\}/g, encodeURIComponent(account.password || ""))
    .replace(/\{username\}/g, encodeURIComponent(account.username || account.email || ""));

  const headers = { Accept: "application/json, text/plain, text/html", "Cache-Control": "no-cache, no-store" };
  const secret = coerceText(account.password);
  if (secret && !rawUrl.includes("{token}")) {
    headers.Authorization = `Bearer ${secret}`;
    headers["X-API-Key"] = secret;
  }
  const res = await safeFetchText(filledUrl, { headers, maxBytes: 262144 });
  if (!res.ok) throw new Error(`外部 API 返回 HTTP ${res.status}`);

  let rows = normalizeExternalRows(res.text, "external-api", "外部 API 取码");
  if (!rows.length && res.text.trim()) {
    const directCodes = extractCodesFromStructured(res.text);
    if (directCodes.length) {
      rows = [{ code: directCodes[0], text: res.text.slice(0, 4000), subject: `外部取码 ${directCodes[0]}` }];
    }
  }
  const messages = [];
  for (let i = 0; i < Math.min(rows.length, limit); i += 1) {
    const item = rows[i];
    const subject = firstText(item.subject, item.title, "外部 API 邮件");
    const sender = firstText(item.from, item.from_address, item.sender, "external-api");
    const htmlBody = firstText(item.htmlBody, item.html);
    let body = firstText(item.textBody, item.text, item.body, item.content);
    if (!body && item.code) body = `验证码: ${item.code}`;
    if (!body && !htmlBody) body = JSON.stringify(item);
    if (senderFilter && !`${sender} ${subject} ${body}`.toLowerCase().includes(senderFilter.toLowerCase())) continue;

    const structuredCodes = extractCodesFromStructured(item);
    const normalized = normalizeMessage({
      source: "generic",
      account: account.email,
      provider: "external-api",
      folder: "inbox",
      mid: firstText(item.id, item.messageId, `ext-${i}`),
      sender,
      subject,
      body,
      html_body: htmlBody,
      received_at: firstText(item.created_at, item.date, item.received_at, new Date().toISOString()),
      web_link: filledUrl.split("?")[0],
    });
    if (structuredCodes.length) {
      normalized.codes = Array.from(new Set([...structuredCodes, ...(normalized.codes || [])])).slice(0, 10);
    }
    messages.push(normalized);
  }
  return messages.slice(0, limit);
}

async function fetchGenericHttpMode(account, mode, { limit = 20, senderFilter = "" } = {}) {
  if (mode === "icloud-api") return { messages: await fetchIcloudApiMessages(account, { limit, senderFilter }), provider: "icloud-api" };
  if (mode === "external-api") return { messages: await fetchExternalApiMessages(account, { limit, senderFilter }), provider: "external-api" };

  if (mode === "cloudmail") {
    const baseUrl = normalizeBaseUrl(account.imap_host);
    if (!baseUrl) throw new Error("CloudMail requires base_url");
    const loginRes = await safeFetchText(`${baseUrl}/api/public/genToken`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: account.email, password: account.password }),
    });
    if (!loginRes.ok) throw new Error(`CloudMail auth failed: HTTP ${loginRes.status}`);
    const tokenPayload = JSON.parse(loginRes.text || "{}");
    const token = coerceText(tokenPayload?.data?.token || tokenPayload?.token);
    if (!token) throw new Error("CloudMail token missing");
    const listRes = await safeFetchText(`${baseUrl}/api/public/emailList`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: token },
      body: JSON.stringify({ toEmail: account.email, num: 1, size: Math.min(Math.max(limit, 1), 50) }),
    });
    if (!listRes.ok) throw new Error(`CloudMail emailList failed: HTTP ${listRes.status}`);
    const listPayload = JSON.parse(listRes.text || "{}");
    const rows = Array.isArray(listPayload?.data) ? listPayload.data : (Array.isArray(listPayload?.data?.list) ? listPayload.data.list : []);
    const messages = rows.slice(0, limit).map((item, idx) => normalizeMessage({
      source: "generic",
      account: account.email,
      provider: "cloudmail",
      folder: "inbox",
      mid: firstText(item.emailId, item.id, `cm-${idx}`),
      sender: firstText(item.sendEmail, item.from, item.sender),
      subject: coerceText(item.subject),
      body: firstText(item.text, item.content),
      html_body: coerceText(item.content),
      received_at: firstText(item.createTime, item.createdAt, item.date),
      web_link: baseUrl,
    })).filter((m) => !senderFilter || `${m.sender} ${m.subject} ${m.body}`.toLowerCase().includes(senderFilter.toLowerCase()));
    return { messages, provider: "cloudmail" };
  }

  throw new WorkerEngineError(
    `requires_local_engine: ${mode.toUpperCase()}（如 Gmail / QQ / 163 / Outlook IMAP）需要本机便携引擎支持`,
    "requires_local_engine",
    "Cloudflare 云端免费引擎无法稳定直连 IMAP/POP3；请点击右上角切换或下载免安装本机便携版。",
    false,
  );
}

export async function provisionMailbox(payload = {}, env = {}) {
  const provider = coerceText(payload.provider || "icloud").toLowerCase();
  if (provider === "icloud" || provider === "icloud-api") {
    const rawBase = normalizeBaseUrl(payload.base_url || payload.api_url || payload.imap_host);
    if (!rawBase) {
      throw new WorkerEngineError("请先填写 iCloud API 接口地址", "bad_request");
    }
    validatePublicUrl(rawBase, "iCloud API 地址");
    const { root, query } = icloudBaseAndQuery(rawBase);
    const apiKey = coerceText(payload.api_key || payload.apikey || payload.password || query.apikey);
    if (!apiKey) {
      throw new WorkerEngineError("请先填写 iCloud API Key", "bad_request");
    }
    const mailTypeRaw = coerceText(payload.mail_type || query.type || "icloud-code").toLowerCase();
    const mailType = mailTypeRaw === "icloud" ? "icloud" : "icloud-code";
    const service = coerceText(payload.service || query.service || "openai").toLowerCase() || "openai";
    const qs = new URLSearchParams({
      type: mailType,
      apikey: apiKey,
      share: "1",
      ...(mailType === "icloud-code" ? { service } : {}),
    });
    const res = await safeFetchText(`${root}/api/user/email?${qs}`, {
      headers: { Accept: "application/json", "Cache-Control": "no-cache, no-store" },
      maxBytes: 262144,
    });
    if (!res.ok) {
      throw new WorkerEngineError(`iCloud 建址失败（HTTP ${res.status}）`, "icloud_api_failed");
    }
    let data = {};
    try {
      data = res.text ? JSON.parse(res.text) : {};
    } catch {
      throw new WorkerEngineError("iCloud 建址返回非 JSON", "icloud_api_failed");
    }
    const body = data?.data && typeof data.data === "object" ? data.data : data;
    const emailAddr = firstText(body?.email, body?.address, data?.email, data?.address).toLowerCase();
    if (!emailAddr.includes("@")) {
      throw new WorkerEngineError("iCloud 建址未返回有效邮箱地址", "icloud_api_failed");
    }
    const shareToken = firstText(body?.share_token, body?.shareToken, data?.share_token, data?.shareToken);
    let shareUrl = firstText(body?.share_url, body?.shareUrl, body?.share_link, body?.shareLink, data?.share_url, data?.shareUrl);
    if (shareToken) {
      shareUrl = `${root}/api/share/${encodeURIComponent(shareToken)}`;
    } else if (shareUrl.startsWith("/")) {
      shareUrl = `${root}${shareUrl}`;
    }
    const finalHost = shareUrl || root;
    const category = coerceText(payload.category);
    return {
      success: true,
      provider: "icloud-api",
      account: {
        source: "generic",
        mode: "icloud-api",
        email: emailAddr,
        password: shareUrl ? "" : apiKey,
        imap_host: finalHost,
        category,
        line: shareUrl
          ? `${emailAddr}----${finalHost}----icloud-api${category ? `----${category}` : ""}`
          : `${emailAddr}----${apiKey}----${root}----icloud-api${category ? `----${category}` : ""}`,
      },
    };
  }

  if (provider === "cfmail" || provider === "temp") {
    const baseUrl = normalizeBaseUrl(payload.base_url || env.TEMP_WORKER_URL);
    if (!baseUrl) {
      throw new WorkerEngineError("请先填写 CFMail Worker 地址", "bad_request");
    }
    validatePublicUrl(baseUrl, "CFMail Worker 地址");
    const adminPassword = coerceText(payload.admin_password);
    const sitePassword = coerceText(payload.site_password);
    const headers = {
      "Content-Type": "application/json",
      Accept: "application/json",
      ...(sitePassword ? { "x-custom-auth": sitePassword } : {}),
      ...(adminPassword ? { "x-admin-auth": adminPassword } : {}),
    };
    const reqBody = {};
    if (coerceText(payload.name)) reqBody.name = coerceText(payload.name);
    if (coerceText(payload.domain)) reqBody.domain = coerceText(payload.domain);
    const endpoint = adminPassword ? `${baseUrl}/admin/new_address` : `${baseUrl}/api/new_address`;
    const res = await safeFetchText(endpoint, {
      method: "POST",
      headers,
      body: JSON.stringify(reqBody),
      maxBytes: 262144,
    });
    if (!res.ok) {
      throw new WorkerEngineError(`CFMail 建址失败（HTTP ${res.status}）`, "temp_api_http_error");
    }
    let data = {};
    try {
      data = res.text ? JSON.parse(res.text) : {};
    } catch {
      throw new WorkerEngineError("CFMail 建址返回非 JSON", "temp_api_http_error");
    }
    const emailAddr = firstText(data?.address, data?.email, data?.data?.address, data?.data?.email).toLowerCase();
    const jwt = firstText(data?.jwt, data?.token, data?.data?.jwt, data?.data?.token);
    if (!emailAddr.includes("@") || !jwt) {
      throw new WorkerEngineError("CFMail 建址未返回完整邮箱或 JWT", "temp_api_http_error");
    }
    const category = coerceText(payload.category);
    return {
      success: true,
      provider: "cfmail",
      account: {
        source: "temp",
        email: emailAddr,
        jwt,
        base_url: baseUrl,
        site_password: sitePassword,
        category,
        line: `${emailAddr}----${jwt}----${baseUrl}${sitePassword ? `----${sitePassword}` : ""}${category ? `----${category}` : ""}`,
      },
    };
  }

  throw new WorkerEngineError(`暂不支持的一键建址服务：${provider}`, "bad_request");
}

export async function syncTempJwts(payload = {}) {
  const baseUrl = normalizeBaseUrl(payload.base_url);
  if (!baseUrl) throw new WorkerEngineError("base_url is required", "bad_request");
  validatePublicUrl(baseUrl, "Temp Worker URL");
  const adminPassword = coerceText(payload.admin_password);
  const sitePassword = coerceText(payload.site_password);
  const lines = String(payload.emails || "").split(/\r?\n/).map((v) => v.trim()).filter(Boolean);
  const extra = Array.isArray(payload.email_list) ? payload.email_list.map((v) => coerceText(v)).filter(Boolean) : [];
  const uniqueEmails = Array.from(new Set([...lines, ...extra].map((v) => v.toLowerCase())));
  const headers = {
    Accept: "application/json",
    ...(adminPassword ? { "x-admin-auth": adminPassword } : {}),
    ...(sitePassword ? { "x-custom-auth": sitePassword } : {}),
  };
  const results = [];
  for (const emailAddr of uniqueEmails) {
    try {
      const qs = new URLSearchParams({ limit: "20", offset: "0", query: emailAddr });
      const res = await safeFetchText(`${baseUrl}/admin/address?${qs}`, { headers });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = JSON.parse(res.text || "{}");
      const rows = Array.isArray(data.results) ? data.results : (Array.isArray(data.data) ? data.data : []);
      const matched = rows.find((r) => coerceText(r.name || r.address || r.email).toLowerCase() === emailAddr) || rows[0];
      if (!matched) throw new Error("未在临时邮箱后台找到该地址");
      const addressId = coerceText(matched.id);
      const tokenRes = await safeFetchText(`${baseUrl}/admin/address/${encodeURIComponent(addressId)}`, { headers });
      const tokenData = JSON.parse(tokenRes.text || "{}");
      const jwt = coerceText(tokenData.jwt || tokenData.token || matched.jwt);
      results.push({ email: emailAddr, address: emailAddr, id: addressId, jwt, ok: Boolean(jwt), error: jwt ? "" : "缺少 JWT" });
    } catch (err) {
      results.push({ email: emailAddr, address: "", id: "", jwt: "", ok: false, error: err?.message || "提取失败" });
    }
  }
  return { success: true, results, count: results.length, addresses: results.filter((r) => r.ok) };
}

async function runPool(items, concurrency, fn) {
  const results = new Array(items.length);
  let cursor = 0;
  async function worker() {
    while (cursor < items.length) {
      const index = cursor;
      cursor += 1;
      results[index] = await fn(items[index], index);
    }
  }
  await Promise.all(Array.from({ length: Math.min(concurrency, items.length) }, () => worker()));
  return results;
}

export async function handleFetch(payload = {}, env = {}) {
  const source = coerceText(payload.source || "all").toLowerCase();
  const provider = coerceText(payload.provider || "auto").toLowerCase();
  const senderFilter = coerceText(payload.sender_filter);
  const limit = Math.max(1, Math.min(Number(payload.limit || 20) || 20, 50));
  const selected = new Set((Array.isArray(payload.emails) ? payload.emails : []).map((e) => coerceText(e).toLowerCase()).filter((e) => e.includes("@")));

  const jobs = [];
  if (source === "all" || source === "microsoft") {
    for (const acc of Array.isArray(payload.accounts) ? payload.accounts : []) {
      const email = coerceText(acc?.email).toLowerCase();
      if (!email.includes("@") || (selected.size && !selected.has(email))) continue;
      jobs.push({ kind: "microsoft", target: { ...acc, email } });
    }
  }
  if (source === "all" || source === "temp") {
    for (const addr of Array.isArray(payload.temp_addresses) ? payload.temp_addresses : []) {
      const email = coerceText(addr?.email).toLowerCase();
      if (!email.includes("@") || (selected.size && !selected.has(email))) continue;
      jobs.push({ kind: "temp", target: { ...addr, email } });
    }
  }
  if (source === "all" || source === "generic") {
    for (const acc of Array.isArray(payload.generic_accounts) ? payload.generic_accounts : []) {
      const email = coerceText(acc?.email).toLowerCase();
      if (!email.includes("@") || (selected.size && !selected.has(email))) continue;
      jobs.push({ kind: "generic", target: { ...acc, email } });
    }
  }

  const results = await runPool(jobs, 5, async (job) => {
    const started = Date.now();
    const checkedAt = new Date().toISOString();
    try {
      if (job.kind === "microsoft") {
        if (provider === "imap" || provider === "outlook") {
          throw new WorkerEngineError(
            "requires_local_engine: 微软 IMAP/兼容通道需要本机便携引擎",
            "requires_local_engine",
          );
        }
        const { messages, rotatedRefreshToken } = await fetchMicrosoftGraph(job.target, { limit, senderFilter });
        const codes = messages.flatMap((m) => m.codes || []);
        return {
          source: "microsoft",
          provider: "graph",
          email: job.target.email,
          ok: true,
          checked_at: checkedAt,
          elapsed_ms: Date.now() - started,
          message_count: messages.length,
          messages,
          errors: [],
          codes,
          first_code: codes[0] || "",
          has_verification_code: codes.length > 0,
          ...(rotatedRefreshToken ? { rotated_refresh_token: rotatedRefreshToken } : {}),
        };
      }
      if (job.kind === "temp") {
        const messages = await fetchTempMessages(job.target, {
          limit,
          senderFilter,
          defaultWorkerUrl: coerceText(env.TEMP_WORKER_URL),
        });
        const codes = messages.flatMap((m) => m.codes || []);
        return {
          source: "temp",
          provider: "temp",
          email: job.target.email,
          ok: true,
          checked_at: checkedAt,
          elapsed_ms: Date.now() - started,
          message_count: messages.length,
          messages,
          errors: [],
          codes,
          first_code: codes[0] || "",
          has_verification_code: codes.length > 0,
        };
      }
      const mode = normalizeGenericMode(provider !== "auto" && provider ? provider : job.target.mode);
      const { messages, provider: usedProvider } = await fetchGenericHttpMode(job.target, mode, { limit, senderFilter });
      const codes = messages.flatMap((m) => m.codes || []);
      return {
        source: "generic",
        provider: usedProvider,
        email: job.target.email,
        ok: true,
        checked_at: checkedAt,
        elapsed_ms: Date.now() - started,
        message_count: messages.length,
        messages,
        errors: [],
        codes,
        first_code: codes[0] || "",
        has_verification_code: codes.length > 0,
      };
    } catch (err) {
      const detail = classifyMailError(err?.message || "收信失败", job.kind);
      return {
        source: job.kind,
        provider: provider || "auto",
        email: job.target.email,
        ok: false,
        checked_at: checkedAt,
        elapsed_ms: Date.now() - started,
        message_count: 0,
        messages: [],
        errors: [detail.error_detail],
        error: detail.error_detail,
        error_code: detail.error_code,
        error_label: detail.error_label,
        error_hint: detail.error_hint,
        retryable: detail.retryable,
      };
    }
  });

  const allMessages = results.flatMap((r) => r.messages || []);
  const failed = results.filter((r) => !r.ok);
  return {
    results,
    messages: allMessages,
    errors: [],
    summary: {
      total: results.length,
      ok: results.length - failed.length,
      failed: failed.length,
      messages: allMessages.length,
    },
    types: MAIL_TYPE_LABELS,
  };
}
