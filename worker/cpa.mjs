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

function extractAccessTokenFromItem(item = {}) {
  const authFile = item?.auth_file && typeof item.auth_file === "object"
    ? item.auth_file
    : (item?.authFile && typeof item.authFile === "object" ? item.authFile : {});
  return firstText(
    item.access_token,
    item.accessToken,
    item.at,
    item.AT,
    authFile.access_token,
    authFile.accessToken,
    authFile?.tokens?.access_token,
    authFile?.tokens?.accessToken,
    item?.tokens?.access_token,
    item?.tokens?.accessToken,
    item?.credentials?.access_token,
  );
}

function normalizePlan(rawPlan) {
  const val = coerceText(rawPlan).toLowerCase();
  if (!val) return "";
  if (val.includes("enterprise")) return "enterprise";
  if (val.includes("business")) return "business";
  if (val.includes("team")) return "team";
  if (val.includes("pro") && !val.includes("plus")) return "pro";
  if (val.includes("plus")) return "plus";
  if (val.includes("go") && val.length <= 12) return "go";
  if (val.includes("free")) return "free";
  return val.slice(0, 40);
}

function extractEntitlementsFromPayload(data = {}) {
  const accountsRaw = data?.accounts;
  const list = Array.isArray(accountsRaw)
    ? accountsRaw
    : (accountsRaw && typeof accountsRaw === "object" ? Object.values(accountsRaw) : []);
  let plan = "";
  let hasActive = false;
  let expiresAt = "";
  let billingPeriod = "";
  let willRenew = null;
  let hasHadSubscription = false;
  const featureSet = new Set();
  const workspaces = [];

  for (const entry of list) {
    if (!entry || typeof entry !== "object") continue;
    const account = entry.account && typeof entry.account === "object" ? entry.account : entry;
    const entitlement = entry.entitlement && typeof entry.entitlement === "object" ? entry.entitlement : {};
    const entActive = Boolean(entitlement.has_active_subscription);
    if (entActive) hasActive = true;
    const entryPlan = firstText(
      normalizePlan(entitlement.subscription_plan),
      normalizePlan(entitlement.plan_type),
      normalizePlan(account.plan_type),
      normalizePlan(account.planType),
    );
    if (!plan && entryPlan) plan = entryPlan;
    if (!expiresAt) expiresAt = firstText(entitlement.expires_at, entitlement.renews_at);
    if (!billingPeriod) billingPeriod = coerceText(entitlement.billing_period);
    if (willRenew === null && typeof entitlement.will_renew === "boolean") willRenew = entitlement.will_renew;
    if (entitlement.has_had_subscription || entitlement.last_active_subscription) hasHadSubscription = true;
    if (Array.isArray(entry.features)) entry.features.forEach((f) => coerceText(f) && featureSet.add(coerceText(f)));
    if (Array.isArray(account.features)) account.features.forEach((f) => coerceText(f) && featureSet.add(coerceText(f)));
    const wsId = firstText(account.account_id, account.id);
    if (wsId || entryPlan) {
      workspaces.push({
        id: wsId,
        name: firstText(account.name, account.structure),
        plan_type: entryPlan || "free",
        has_active_subscription: entActive,
      });
    }
  }
  if (hasActive && (!plan || plan === "free")) plan = "plus";
  return {
    plan_type: plan || "unknown",
    has_active_subscription: hasActive,
    expires_at: expiresAt,
    billing_period: billingPeriod,
    will_renew: willRenew,
    has_had_subscription: hasHadSubscription,
    workspace_count: workspaces.length,
    workspaces,
    features: [...featureSet].slice(0, 12),
  };
}

export async function handleProbeTokens(payload = {}) {
  const items = Array.isArray(payload.items) ? payload.items.slice(0, 40) : [];
  if (!items.length) {
    return {
      success: true,
      results: [],
      summary: { total: 0, alive: 0, unauthorized_401: 0, banned: 0, limited: 0, failed: 0 },
    };
  }
  const results = await Promise.all(items.map(async (item) => {
    const email = inferEmail(item);
    const id = firstText(item.id, item.name, email);
    const token = extractAccessTokenFromItem(item);
    if (!token) {
      return {
        id,
        email,
        alive: false,
        http_status: null,
        status: "needs_login",
        status_label: "缺少凭证",
        plan_type: "",
        message: "缺少 access_token，无法测活",
      };
    }
    const started = Date.now();
    try {
      const res = await safeFetchText("https://chatgpt.com/backend-api/accounts/check/v4-2023-04-27?timezone_offset_min=-480", {
        method: "GET",
        headers: {
          Authorization: `Bearer ${token}`,
          Accept: "application/json",
          Referer: "https://chatgpt.com/",
        },
        timeoutMs: 20000,
        maxBytes: 524288,
      });
      const latencyMs = Date.now() - started;
      let data = {};
      try { data = res.text ? JSON.parse(res.text) : {}; } catch { data = {}; }
      if (res.status === 200) {
        const ent = extractEntitlementsFromPayload(data);
        return {
          id,
          email,
          alive: true,
          http_status: 200,
          status: "active",
          status_label: "测活存活",
          plan_type: ent.plan_type,
          has_active_subscription: ent.has_active_subscription,
          entitlements: ent,
          latency_ms: latencyMs,
          message: `200 存活（${ent.plan_type.toUpperCase()}）`,
        };
      }
      if (res.status === 401) {
        return {
          id,
          email,
          alive: false,
          http_status: 401,
          status: "session_expired",
          status_label: "401 失效",
          plan_type: "",
          latency_ms: latencyMs,
          message: "测活返回 401，access_token 已失效",
        };
      }
      if (res.status === 403) {
        const lower = (res.text || "").toLowerCase();
        const banned = lower.includes("deactivated") || lower.includes("banned") || lower.includes("suspended");
        return {
          id,
          email,
          alive: false,
          http_status: 403,
          status: banned ? "banned" : "risk_blocked",
          status_label: banned ? "封禁/停用" : "风控受限",
          plan_type: "",
          latency_ms: latencyMs,
          message: banned ? "账号已停用或封禁 (403)" : "触发风控或 Cloudflare 拦截 (403)",
        };
      }
      if (res.status === 429) {
        return {
          id,
          email,
          alive: true,
          http_status: 429,
          status: "usage_limit_reached",
          status_label: "额度耗尽",
          plan_type: "",
          latency_ms: latencyMs,
          message: "凭证有效，但触发 429 限额",
        };
      }
      return {
        id,
        email,
        alive: false,
        http_status: res.status,
        status: "probe_failed",
        status_label: "探测异常",
        plan_type: "",
        latency_ms: latencyMs,
        message: `HTTP ${res.status}`,
      };
    } catch (err) {
      return {
        id,
        email,
        alive: false,
        http_status: null,
        status: "probe_failed",
        status_label: "请求失败",
        plan_type: "",
        latency_ms: Date.now() - started,
        message: err?.message || "测活请求异常",
      };
    }
  }));

  return {
    success: true,
    results,
    summary: {
      total: results.length,
      alive: results.filter((r) => r.alive).length,
      unauthorized_401: results.filter((r) => r.http_status === 401 || r.status === "session_expired").length,
      banned: results.filter((r) => r.status === "banned").length,
      limited: results.filter((r) => r.status === "usage_limit_reached").length,
      failed: results.filter((r) => !r.alive).length,
    },
  };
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
    let probe = null;
    if (payload.verify_after_upload !== false) {
      try {
        const listData = await cpaJson(`${baseUrl}/v0/management/auth-files`, { headers });
        const files = Array.isArray(listData?.files) ? listData.files : (Array.isArray(listData) ? listData : []);
        const matched = files.find((item) => coerceText(item?.name || item?.id).toLowerCase() === name.toLowerCase())
          || (authFile?.email ? files.find((item) => inferEmail(item).toLowerCase() === coerceText(authFile.email).toLowerCase()) : null);
        if (matched?.auth_index) {
          const callRes = await cpaJson(`${baseUrl}/v0/management/api-call`, {
            method: "POST",
            headers,
            jsonData: {
              authIndex: matched.auth_index,
              method: "GET",
              url: "https://chatgpt.com/backend-api/wham/usage",
              header: {
                Authorization: "Bearer $TOKEN$",
                "Content-Type": "application/json",
              },
            },
          });
          const statusCode = Number(callRes?.status_code || 0) || null;
          probe = {
            status_code: statusCode,
            ok: statusCode === 200,
            action: statusCode === 200 ? "ready" : (statusCode === 401 ? "401" : "probe_failed"),
            message: statusCode === 200 ? "上传后测活 200 存活" : `上传后测活 HTTP ${statusCode || "未知"}`,
          };
        }
      } catch (err) {
        probe = { status_code: null, ok: false, action: "probe_failed", message: err?.message || "测活异常" };
      }
    }
    return {
      success: true,
      uploaded: true,
      name,
      result: {
        name,
        email: coerceText(authFile?.email),
        action: probe ? (probe.ok ? "replaced_verified" : "replaced_probe_failed") : "replaced",
        ok: probe ? probe.ok : true,
        probe: probe || {},
        upload_raw: result,
      },
    };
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
