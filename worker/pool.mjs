import {
  WorkerEngineError,
  coerceText,
  firstText,
  normalizeBaseUrl,
  safeFetchText,
  validatePublicUrl,
} from "./normalize.mjs";

function formatAccountLine(item = {}) {
  const email = coerceText(item.email);
  const source = coerceText(item.source || "generic").toLowerCase();
  if (source === "microsoft") {
    return [
      email,
      coerceText(item.password),
      coerceText(item.client_id),
      coerceText(item.refresh_token),
      coerceText(item.category),
    ].filter((val, idx, arr) => idx < 4 || Boolean(val)).join("----");
  }
  if (source === "temp") {
    return [
      email,
      coerceText(item.jwt),
      coerceText(item.base_url),
      coerceText(item.site_password),
      coerceText(item.category),
    ].filter((val, idx, arr) => idx < 2 || Boolean(val)).join("----");
  }
  return [
    email,
    coerceText(item.password),
    coerceText(item.imap_host || item.pop3_host),
    coerceText(item.mode || "auto"),
    coerceText(item.category),
  ].filter((val, idx) => idx < 3 || Boolean(val)).join("----");
}

function authFileName(item = {}, index = 0) {
  const raw = firstText(item.name, item.file_name, item.email, item.id, `account-${index + 1}`);
  const clean = raw.replace(/[^A-Za-z0-9._@-]+/g, "_");
  return clean.toLowerCase().endsWith(".json") ? clean : `${clean}.json`;
}

function authPayloadForItem(item = {}) {
  if (item.auth_file && typeof item.auth_file === "object") return item.auth_file;
  if (item.auth_json && typeof item.auth_json === "object") return item.auth_json;
  return item;
}

function buildAuthHeaders(payload = {}) {
  const headers = {};
  const token = coerceText(payload.token || payload.management_key || payload.api_key);
  if (!token) return headers;
  const headerName = coerceText(payload.header_name || payload.headerName) || "Authorization";
  const prefix = coerceText(payload.header_prefix ?? payload.headerPrefix ?? "Bearer");
  headers[headerName] = prefix ? `${prefix} ${token}` : token;
  if (headerName.toLowerCase() === "authorization" && coerceText(payload.target_type).toLowerCase() === "cpa") {
    headers["X-Management-Key"] = token;
  }
  return headers;
}

function buildSub2ApiDataAccount(item = {}, index = 0) {
  if (item && typeof item === "object" && coerceText(item.platform) && coerceText(item.type) && item.credentials && typeof item.credentials === "object") {
    return {
      name: firstText(item.name, item.email, `account-${index + 1}`),
      platform: coerceText(item.platform).toLowerCase(),
      type: coerceText(item.type).toLowerCase(),
      credentials: { ...item.credentials },
      concurrency: Number(item.concurrency || 10),
      priority: Number(item.priority || 1),
      ...(item.extra && typeof item.extra === "object" ? { extra: item.extra } : {}),
      ...(item.expires_at !== undefined ? { expires_at: item.expires_at } : {}),
      ...(item.auto_pause_on_expired !== undefined ? { auto_pause_on_expired: Boolean(item.auto_pause_on_expired) } : {}),
    };
  }
  const auth = authPayloadForItem(item);
  const tokens = auth.tokens && typeof auth.tokens === "object" ? auth.tokens : {};
  const accessToken = firstText(auth.access_token, auth.accessToken, tokens.access_token, item.access_token);
  const refreshToken = firstText(auth.refresh_token, auth.refreshToken, tokens.refresh_token, item.refresh_token);
  const idToken = firstText(auth.id_token, auth.idToken, tokens.id_token, item.id_token);
  const accountId = firstText(auth.chatgpt_account_id, auth.account_id, tokens.account_id, item.account_id);
  const email = firstText(auth.email, item.email);
  const planType = firstText(auth.plan_type, item.plan_type);
  const credentials = {};
  if (accessToken) credentials.access_token = accessToken;
  if (refreshToken) credentials.refresh_token = refreshToken;
  if (idToken) credentials.id_token = idToken;
  if (accountId) credentials.chatgpt_account_id = accountId;
  if (email) credentials.email = email;
  if (planType) credentials.plan_type = planType;
  return {
    name: firstText(item.name, auth.name, email, `account-${index + 1}`),
    platform: "openai",
    type: "oauth",
    credentials: Object.keys(credentials).length ? credentials : { ...auth },
    concurrency: 10,
    priority: 1,
  };
}

export async function handlePoolPush(payload = {}) {
  const targetType = coerceText(payload.target_type || payload.targetType || "webhook").toLowerCase();
  const payloadFormat = coerceText(payload.payload_format || payload.payloadFormat || targetType).toLowerCase();
  const rawEndpoint = normalizeBaseUrl(payload.endpoint || payload.base_url || payload.url);
  if (!rawEndpoint) {
    throw new WorkerEngineError("请填写目标推送地址", "bad_request");
  }
  validatePublicUrl(rawEndpoint, "推池目标地址");

  const items = Array.isArray(payload.items) ? payload.items : [];
  if (!items.length) {
    throw new WorkerEngineError("没有可推送的账号或凭证条目", "bad_request");
  }
  if (items.length > 200) {
    throw new WorkerEngineError("单次一键推池最多支持 200 条", "bad_request");
  }

  const authHeaders = buildAuthHeaders({ ...payload, target_type: targetType });
  if (targetType === "cpa") {
    if (!coerceText(payload.token || payload.management_key || payload.api_key)) {
      throw new WorkerEngineError("推送到 CPA 需要管理密钥", "bad_request");
    }
    const base = rawEndpoint
      .replace(/\/v0\/management.*$/i, "")
      .replace(/\/management\.html.*$/i, "");
    const results = [];
    let pushed = 0;
    let failed = 0;
    for (let i = 0; i < items.length; i += 1) {
      const item = items[i];
      const name = authFileName(item, i);
      const bodyObj = authPayloadForItem(item);
      try {
        const res = await safeFetchText(`${base}/v0/management/auth-files?name=${encodeURIComponent(name)}`, {
          method: "POST",
          headers: {
            ...authHeaders,
            "Content-Type": "application/json",
            Accept: "application/json",
          },
          body: JSON.stringify(bodyObj),
          timeoutMs: 25000,
          maxBytes: 262144,
        });
        if (!res.ok) {
          failed += 1;
          results.push({ name, ok: false, status: res.status, error: `HTTP ${res.status}` });
        } else {
          pushed += 1;
          results.push({ name, ok: true, status: res.status });
        }
      } catch (err) {
        failed += 1;
        results.push({ name, ok: false, status: 0, error: String(err?.message || "推送失败").slice(0, 160) });
      }
    }
    return {
      success: pushed > 0 || failed === 0,
      target_type: targetType,
      payload_format: payloadFormat,
      total: items.length,
      pushed,
      failed,
      results,
      message: `已推送 ${pushed}/${items.length} 条至 CPA`,
    };
  }

  if (targetType === "sub2api") {
    if (!coerceText(payload.token || payload.management_key || payload.api_key)) {
      throw new WorkerEngineError("推送到 Sub2API 需要管理员 Token / API Key", "bad_request");
    }
    const targetUrl = rawEndpoint.toLowerCase().includes("/api/v1/admin/accounts/data")
      ? rawEndpoint
      : `${rawEndpoint.replace(/\/api\/v1\/admin.*$/i, "").replace(/\/+$/, "")}/api/v1/admin/accounts/data`;
    const groupIds = Array.isArray(payload.group_ids) ? payload.group_ids : [];
    const sub2Req = {
      data: {
        type: "sub2api-data",
        version: 1,
        exported_at: new Date().toISOString().replace(/\.\d{3}Z$/, "Z"),
        proxies: [],
        accounts: items.map((item, idx) => buildSub2ApiDataAccount(item, idx)),
      },
      skip_default_group_bind: false,
      group_ids: groupIds,
    };
    const res = await safeFetchText(targetUrl, {
      method: "POST",
      headers: {
        ...authHeaders,
        "Content-Type": "application/json; charset=utf-8",
        Accept: "application/json",
      },
      body: JSON.stringify(sub2Req),
      timeoutMs: 25000,
      maxBytes: 262144,
    });
    let parsed = {};
    try {
      parsed = res.text ? JSON.parse(res.text) : {};
    } catch {
      parsed = {};
    }
    if (!res.ok || (parsed && typeof parsed.code !== "undefined" && Number(parsed.code) !== 0)) {
      throw new WorkerEngineError(
        firstText(parsed?.message, parsed?.error, `Sub2API 返回 HTTP ${res.status}`),
        "pool_push_failed",
      );
    }
    const dataObj = parsed?.data && typeof parsed.data === "object" ? parsed.data : parsed;
    const created = Number(dataObj?.account_created ?? items.length);
    const failed = Number(dataObj?.account_failed ?? 0);
    return {
      success: created > 0 || failed === 0,
      target_type: targetType,
      payload_format: "sub2api",
      total: items.length,
      pushed: created,
      failed,
      http_status: res.status,
      results: Array.isArray(dataObj?.errors) ? dataObj.errors : [{ name: targetUrl, ok: true, status: res.status }],
      message: `Sub2API 导入完成：成功 ${created}，失败 ${failed}`,
    };
  }

  let contentType = "application/json; charset=utf-8";
  let bodyText = "";
  if (payloadFormat === "txt-lines") {
    contentType = "text/plain; charset=utf-8";
    bodyText = items.map((item) => (typeof item === "string" ? item : formatAccountLine(item))).filter(Boolean).join("\n");
  } else if (payloadFormat === "sub2api") {
    bodyText = JSON.stringify({
      data: {
        type: "sub2api-data",
        version: 1,
        exported_at: new Date().toISOString().replace(/\.\d{3}Z$/, "Z"),
        proxies: [],
        accounts: items.map((item, idx) => buildSub2ApiDataAccount(item, idx)),
      },
      skip_default_group_bind: false,
      group_ids: [],
    });
  } else {
    bodyText = JSON.stringify({
      format: payloadFormat || "json-items",
      count: items.length,
      items,
    });
  }

  const res = await safeFetchText(rawEndpoint, {
    method: "POST",
    headers: {
      ...authHeaders,
      "Content-Type": contentType,
      Accept: "application/json, text/plain",
    },
    body: bodyText,
    timeoutMs: 25000,
    maxBytes: 262144,
  });
  if (!res.ok) {
    throw new WorkerEngineError(`推池目标返回 HTTP ${res.status}`, "pool_push_failed");
  }
  return {
    success: true,
    target_type: targetType,
    payload_format: payloadFormat,
    total: items.length,
    pushed: items.length,
    failed: 0,
    http_status: res.status,
    results: [{ name: rawEndpoint, ok: true, status: res.status }],
    message: `已批量推送 ${items.length} 条到目标池`,
  };
}
