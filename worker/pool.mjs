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

  let contentType = "application/json; charset=utf-8";
  let bodyText = "";
  if (payloadFormat === "txt-lines") {
    contentType = "text/plain; charset=utf-8";
    bodyText = items.map((item) => (typeof item === "string" ? item : formatAccountLine(item))).filter(Boolean).join("\n");
  } else if (payloadFormat === "reg-pool") {
    bodyText = JSON.stringify({
      source: coerceText(payload.pool_source || "gpt-account-manager"),
      accounts: items.map((item) => ({
        email: coerceText(item.email),
        source: coerceText(item.source || "generic"),
        mode: coerceText(item.mode || ""),
        password: coerceText(item.password),
        client_id: coerceText(item.client_id),
        refresh_token: coerceText(item.refresh_token),
        jwt: coerceText(item.jwt),
        base_url: coerceText(item.base_url),
        imap_host: coerceText(item.imap_host),
        category: coerceText(item.category),
        line: formatAccountLine(item),
      })),
    });
  } else if (payloadFormat === "sub2api") {
    bodyText = JSON.stringify({
      format: "sub2api",
      accounts: items.map((item) => authPayloadForItem(item)),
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
