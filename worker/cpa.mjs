import { WorkerEngineError, coerceText, firstText, normalizeBaseUrl, safeFetchText, validatePublicUrl } from "./normalize.mjs";

function cpaConfig(payload = {}) {
  const baseUrl = normalizeBaseUrl(coerceText(payload.base_url || payload.baseUrl) || "http://localhost:8317")
    .replace(/\/v0\/management.*$/i, "")
    .replace(/\/management\.html.*$/i, "");
  const managementKey = coerceText(payload.management_key || payload.managementKey);
  if (!managementKey) {
    throw new WorkerEngineError("缺少 CPA 管理密钥", "bad_request");
  }
  validatePublicUrl(baseUrl, "CPA 管理地址");
  return {
    baseUrl,
    headers: {
      Authorization: `Bearer ${managementKey}`,
      "X-Management-Key": managementKey,
      Accept: "application/json",
    },
  };
}

async function cpaJson(url, { method = "GET", headers = {}, jsonData = undefined } = {}) {
  const res = await safeFetchText(url, {
    method,
    headers: {
      ...headers,
      ...(jsonData !== undefined ? { "Content-Type": "application/json" } : {}),
    },
    body: jsonData !== undefined ? JSON.stringify(jsonData) : undefined,
    timeoutMs: 30000,
    maxBytes: 1048576,
  });
  let data = {};
  try {
    data = res.text ? JSON.parse(res.text) : {};
  } catch {
    throw new WorkerEngineError("CPA 接口返回非 JSON", "cpa_invalid_response");
  }
  if (!res.ok) {
    throw new WorkerEngineError(firstText(data?.error, data?.message, `CPA HTTP ${res.status}`), "cpa_http_error");
  }
  return data;
}

function inferEmail(item = {}) {
  return firstText(item.email, item.account, item.label, item.name, item.id);
}

export async function handleCpaRoute(path, payload = {}) {
  if (path === "/client-api/cpa/scan-401") {
    const { baseUrl, headers } = cpaConfig(payload);
    const listData = await cpaJson(`${baseUrl}/v0/management/auth-files`, { headers });
    const files = Array.isArray(listData?.files) ? listData.files : (Array.isArray(listData) ? listData : []);
    const maxItems = Math.max(1, Math.min(Number(payload.max_items || 120) || 120, 500));
    const candidates = files.slice(0, maxItems);
    const diagnosed = [];
    for (const item of candidates) {
      const statusMsg = firstText(item.status_message, item.message, item.error);
      const statusCode = Number(item.status_code || item.http_status || (statusMsg.includes("401") ? 401 : 200));
      const lower = statusMsg.toLowerCase();
      let status = "active";
      let refreshable = false;
      if (lower.includes("deactivated") || lower.includes("banned")) status = "banned";
      else if (statusCode === 401 || lower.includes("401") || lower.includes("unauthorized") || lower.includes("invalid_grant")) {
        status = "rt_invalid";
        refreshable = true;
      } else if (statusCode === 429 || lower.includes("limit")) {
        status = "usage_limit_reached";
      }
      if (status !== "active" || payload.include_active) {
        diagnosed.push({
          ...item,
          email: inferEmail(item),
          status,
          status_code: statusCode,
          refreshable,
          message: statusMsg || status,
        });
      }
    }
    const refreshableCount = diagnosed.filter((d) => d.refreshable).length;
    return {
      success: true,
      total: candidates.length,
      available_total: files.length,
      max_items: maxItems,
      candidates: diagnosed,
      results: diagnosed,
      diagnostics: diagnosed,
      summary: {
        total: candidates.length,
        available_total: files.length,
        candidates: diagnosed.length,
        error_accounts: diagnosed.filter((d) => d.status !== "active").length,
        diagnosed: diagnosed.length,
        credential_ok: candidates.length - diagnosed.filter((d) => d.status !== "active").length,
        needs_login: refreshableCount,
        refreshable: refreshableCount,
        unscanned: Math.max(0, files.length - candidates.length),
        banned: diagnosed.filter((d) => d.status === "banned").length,
        risk: diagnosed.filter((d) => d.status === "risk_blocked").length,
        limited: diagnosed.filter((d) => d.status === "usage_limit_reached").length,
      },
    };
  }

  if (path === "/client-api/cpa/delete" || path === "/client-api/cpa/delete-selected" || path === "/client-api/cpa/repair-401") {
    const { baseUrl, headers } = cpaConfig(payload);
    const items = Array.isArray(payload.items) ? payload.items : [];
    let deleted = 0;
    const errors = [];
    for (const item of items) {
      const name = firstText(item?.name, item?.id, typeof item === "string" ? item : "");
      if (!name) continue;
      try {
        await cpaJson(`${baseUrl}/v0/management/auth-files?name=${encodeURIComponent(name)}`, {
          method: "DELETE",
          headers,
        });
        deleted += 1;
      } catch (err) {
        errors.push(`${name}: ${err?.message || "删除失败"}`);
      }
    }
    return { success: true, deleted, errors };
  }

  if (path === "/client-api/cpa/replace-auth") {
    const { baseUrl, headers } = cpaConfig(payload);
    const name = firstText(payload.name, payload.file_name, payload.email ? `${payload.email}.json` : "");
    const authFile = payload.auth_file || payload.authFile || payload;
    if (!name || !authFile) throw new WorkerEngineError("缺少 auth_file 或文件名", "bad_request");
    const result = await cpaJson(`${baseUrl}/v0/management/auth-files?name=${encodeURIComponent(name)}`, {
      method: "POST",
      headers,
      jsonData: authFile,
    });
    return { success: true, uploaded: true, name, result };
  }

  if (path === "/client-api/cpa/direct-oauth-start") {
    const { baseUrl, headers } = cpaConfig(payload);
    const result = await cpaJson(`${baseUrl}/v0/management/codex-auth-url`, { headers });
    const authorizeUrl = firstText(result.url, result.auth_url, result.authUrl, result?.data?.url, result?.data?.auth_url);
    const state = firstText(result.state, result.auth_state, result?.data?.state);
    return { success: true, authorize_url: authorizeUrl, oauth_url: authorizeUrl, state, cpa_management_origin: baseUrl };
  }

  if (path === "/client-api/cpa/direct-oauth-callback") {
    const { baseUrl, headers } = cpaConfig(payload);
    const callbackUrl = firstText(payload.callback_url, payload.callbackUrl, payload.redirect_url, payload.redirectUrl);
    if (!callbackUrl) throw new WorkerEngineError("缺少 OAuth 回调地址", "bad_request");
    const result = await cpaJson(`${baseUrl}/v0/management/oauth-callback`, {
      method: "POST",
      headers,
      jsonData: { provider: "codex", redirect_url: callbackUrl },
    });
    return { success: true, cpa_update: true, result };
  }

  throw new WorkerEngineError(
    "requires_local_engine: 该 CPA / OAuth 刷新操作需要本机便携引擎（协议登录与代理出口）",
    "requires_local_engine",
    "请下载并在本机运行便携版后切换到「本机便携引擎」。",
  );
}
