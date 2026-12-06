import { WorkerEngineError, coerceText, firstText, safeFetchText } from "./normalize.mjs";

const CF_API_BASE = "https://api.cloudflare.com/client/v4";
const ID_RE = /^[A-Za-z0-9_-]{8,64}$/;
const SCRIPT_RE = /^[A-Za-z0-9._-]{1,128}$/;

function assertCfId(value, label = "ID") {
  const clean = coerceText(value);
  if (!ID_RE.test(clean)) {
    throw new WorkerEngineError(`${label} 格式无效`, "bad_request");
  }
  return clean;
}

function assertScriptName(value) {
  const clean = coerceText(value);
  if (!SCRIPT_RE.test(clean) || clean.includes("..")) {
    throw new WorkerEngineError("Worker 脚本名称格式无效", "bad_request");
  }
  return clean;
}

function cfApiErrorMessage(data = {}, fallback = "Cloudflare API 请求失败") {
  const errors = Array.isArray(data?.errors) ? data.errors : [];
  if (errors.length) {
    return errors
      .map((err) => firstText(err?.message, err?.code ? `Error ${err.code}` : ""))
      .filter(Boolean)
      .join("；") || fallback;
  }
  return firstText(data?.error, data?.message, fallback);
}

async function cfRequest(apiToken, path, { method = "GET", jsonBody = undefined, formBody = undefined, allowStatus = [] } = {}) {
  const cleanPath = String(path || "");
  if (!cleanPath.startsWith("/") || cleanPath.includes("..")) {
    throw new WorkerEngineError("非法 Cloudflare API 路径", "bad_request");
  }
  const url = `${CF_API_BASE}${cleanPath}`;
  const headers = {
    Authorization: `Bearer ${apiToken}`,
    Accept: "application/json",
  };
  let body;
  if (formBody !== undefined) {
    body = formBody;
  } else if (jsonBody !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(jsonBody);
  }
  const res = await safeFetchText(url, {
    method,
    headers,
    body,
    timeoutMs: 25000,
    maxBytes: 1048576,
  });
  let data = {};
  try {
    data = res.text ? JSON.parse(res.text) : {};
  } catch {
    throw new WorkerEngineError(`Cloudflare 返回非 JSON（HTTP ${res.status}）`, "cf_invalid_response");
  }
  if (!res.ok || data?.success === false) {
    if (allowStatus.includes(res.status)) {
      return { ok: false, status: res.status, data };
    }
    throw new WorkerEngineError(
      cfApiErrorMessage(data, `Cloudflare API HTTP ${res.status}`),
      res.status === 401 || res.status === 403 ? "cf_auth_error" : "cf_api_error",
    );
  }
  return { ok: true, status: res.status, data };
}

async function resolveAccountId(apiToken, rawAccountId) {
  const provided = coerceText(rawAccountId);
  if (provided) {
    return { accountId: assertCfId(provided, "Account ID"), accounts: [] };
  }
  const res = await cfRequest(apiToken, "/accounts?per_page=20");
  const accounts = Array.isArray(res.data?.result) ? res.data.result : [];
  if (!accounts.length || !accounts[0]?.id) {
    throw new WorkerEngineError("该 API Token 下未查到 Cloudflare Account ID，请检查权限或手动填写 Account ID", "cf_account_missing");
  }
  return {
    accountId: assertCfId(accounts[0].id, "Account ID"),
    accounts: accounts.map((item) => ({
      id: coerceText(item?.id),
      name: coerceText(item?.name),
      type: coerceText(item?.type),
    })),
  };
}

function summarizeBindings(bindings = []) {
  return (Array.isArray(bindings) ? bindings : []).map((binding) => {
    const type = coerceText(binding?.type);
    const name = coerceText(binding?.name);
    if (type === "plain_text") {
      return { name, type, text: String(binding?.text ?? ""), masked: false };
    }
    if (type === "json") {
      return { name, type, text: JSON.stringify(binding?.json ?? null), masked: false };
    }
    return { name, type, text: "", masked: true };
  });
}

export async function handleCfAction(payload = {}) {
  const action = coerceText(payload.action).toLowerCase();
  const apiToken = coerceText(payload.api_token || payload.apiToken);
  if (!apiToken) {
    throw new WorkerEngineError("缺少 Cloudflare API Token", "bad_request");
  }

  if (action === "verify") {
    const [verifyRes, accountsRes] = await Promise.all([
      cfRequest(apiToken, "/user/tokens/verify", { allowStatus: [400, 401, 403] }),
      cfRequest(apiToken, "/accounts?per_page=20", { allowStatus: [401, 403] }),
    ]);
    const accounts = Array.isArray(accountsRes.data?.result)
      ? accountsRes.data.result.map((item) => ({
          id: coerceText(item?.id),
          name: coerceText(item?.name),
          type: coerceText(item?.type),
        }))
      : [];
    const tokenStatus = coerceText(verifyRes.data?.result?.status)
      || (accounts.length ? "active" : (verifyRes.ok ? "active" : "invalid"));
    if (!verifyRes.ok && !accounts.length) {
      throw new WorkerEngineError(cfApiErrorMessage(verifyRes.data, "API Token 无效或缺少权限"), "cf_auth_error");
    }
    return {
      success: true,
      action,
      token_status: tokenStatus,
      expires_on: coerceText(verifyRes.data?.result?.expires_on),
      accounts,
      default_account_id: accounts[0]?.id || coerceText(payload.account_id || payload.accountId),
    };
  }

  if (action === "overview") {
    const { accountId, accounts } = await resolveAccountId(apiToken, payload.account_id || payload.accountId);
    const [scriptsRes, subdomainRes, domainsRes, zonesRes] = await Promise.all([
      cfRequest(apiToken, `/accounts/${accountId}/workers/scripts`, { allowStatus: [403, 404] }),
      cfRequest(apiToken, `/accounts/${accountId}/workers/subdomain`, { allowStatus: [403, 404] }),
      cfRequest(apiToken, `/accounts/${accountId}/workers/domains`, { allowStatus: [403, 404] }),
      cfRequest(apiToken, `/zones?account.id=${encodeURIComponent(accountId)}&per_page=50`, { allowStatus: [403, 404] }),
    ]);
    if (!scriptsRes.ok && !zonesRes.ok) {
      throw new WorkerEngineError(
        cfApiErrorMessage(scriptsRes.data || zonesRes.data, "读取账号 Workers 与域名失败，请确认 Token 权限"),
        "cf_auth_error",
      );
    }
    const workersRaw = Array.isArray(scriptsRes.data?.result) ? scriptsRes.data.result : [];
    const domainsRaw = Array.isArray(domainsRes.data?.result) ? domainsRes.data.result : [];
    const zonesRaw = Array.isArray(zonesRes.data?.result) ? zonesRes.data.result : [];
    const subdomain = coerceText(subdomainRes.data?.result?.subdomain);

    const workers = workersRaw.map((item) => {
      const id = coerceText(item?.id || item?.script);
      return {
        id,
        created_on: coerceText(item?.created_on),
        modified_on: coerceText(item?.modified_on),
        usage_model: coerceText(item?.usage_model || "bundled"),
        etag: coerceText(item?.etag),
        workers_dev_url: subdomain && id ? `https://${id}.${subdomain}.workers.dev` : "",
      };
    });
    const domains = domainsRaw.map((item) => ({
      id: coerceText(item?.id),
      hostname: coerceText(item?.hostname),
      service: coerceText(item?.service),
      environment: coerceText(item?.environment || "production"),
      zone_id: coerceText(item?.zone_id),
      zone_name: coerceText(item?.zone_name),
    }));
    const zones = zonesRaw.map((item) => ({
      id: coerceText(item?.id),
      name: coerceText(item?.name),
      status: coerceText(item?.status),
      paused: Boolean(item?.paused),
      plan: coerceText(item?.plan?.name),
      name_servers: Array.isArray(item?.name_servers) ? item.name_servers : [],
    }));
    return {
      success: true,
      action,
      account_id: accountId,
      accounts,
      subdomain,
      workers,
      domains,
      zones,
      summary: {
        workers_count: workers.length,
        domains_count: domains.length,
        zones_count: zones.length,
      },
    };
  }

  if (action === "list-dns") {
    const zoneId = assertCfId(payload.zone_id || payload.zoneId, "Zone ID");
    const res = await cfRequest(apiToken, `/zones/${zoneId}/dns_records?per_page=100`);
    const records = (Array.isArray(res.data?.result) ? res.data.result : []).map((rec) => ({
      id: coerceText(rec?.id),
      type: coerceText(rec?.type),
      name: coerceText(rec?.name),
      content: coerceText(rec?.content),
      proxied: Boolean(rec?.proxied),
      proxiable: Boolean(rec?.proxiable),
      ttl: Number(rec?.ttl || 1),
      comment: coerceText(rec?.comment),
      modified_on: coerceText(rec?.modified_on),
    }));
    return { success: true, action, zone_id: zoneId, records };
  }

  if (action === "upsert-dns") {
    const zoneId = assertCfId(payload.zone_id || payload.zoneId, "Zone ID");
    const rec = payload.record && typeof payload.record === "object" ? payload.record : payload;
    const recordId = coerceText(rec?.id || rec?.record_id || rec?.recordId);
    const type = coerceText(rec?.type || "A").toUpperCase();
    const name = coerceText(rec?.name);
    const content = coerceText(rec?.content);
    if (!name || !content) {
      throw new WorkerEngineError("DNS 记录名称与内容不能为空", "bad_request");
    }
    const body = {
      type,
      name,
      content,
      ttl: Number(rec?.ttl || 1) || 1,
      proxied: Boolean(rec?.proxied),
      ...(coerceText(rec?.comment) ? { comment: coerceText(rec?.comment) } : {}),
    };
    const path = recordId
      ? `/zones/${zoneId}/dns_records/${assertCfId(recordId, "Record ID")}`
      : `/zones/${zoneId}/dns_records`;
    const res = await cfRequest(apiToken, path, {
      method: recordId ? "PUT" : "POST",
      jsonBody: body,
    });
    return { success: true, action, zone_id: zoneId, record: res.data?.result || body };
  }

  if (action === "delete-dns") {
    const zoneId = assertCfId(payload.zone_id || payload.zoneId, "Zone ID");
    const recordId = assertCfId(payload.record_id || payload.recordId, "Record ID");
    await cfRequest(apiToken, `/zones/${zoneId}/dns_records/${recordId}`, { method: "DELETE" });
    return { success: true, action, zone_id: zoneId, record_id: recordId, deleted: true };
  }

  if (action === "worker-settings") {
    const { accountId } = await resolveAccountId(apiToken, payload.account_id || payload.accountId);
    const scriptName = assertScriptName(payload.script_name || payload.scriptName);
    const res = await cfRequest(apiToken, `/accounts/${accountId}/workers/scripts/${encodeURIComponent(scriptName)}/settings`);
    const bindings = summarizeBindings(res.data?.result?.bindings || []);
    return {
      success: true,
      action,
      account_id: accountId,
      script_name: scriptName,
      bindings,
      compatibility_date: coerceText(res.data?.result?.compatibility_date),
    };
  }

  if (action === "update-worker-vars") {
    const { accountId } = await resolveAccountId(apiToken, payload.account_id || payload.accountId);
    const scriptName = assertScriptName(payload.script_name || payload.scriptName);
    const currentRes = await cfRequest(
      apiToken,
      `/accounts/${accountId}/workers/scripts/${encodeURIComponent(scriptName)}/settings`,
      { allowStatus: [404] },
    );
    const existingBindings = Array.isArray(currentRes.data?.result?.bindings)
      ? currentRes.data.result.bindings
      : [];
    const preserved = existingBindings
      .filter((b) => coerceText(b?.type) !== "plain_text")
      .map((b) => (coerceText(b?.type) === "secret_text" && coerceText(b?.name)
        ? { name: coerceText(b.name), type: "secret_text" }
        : b));

    const rawVars = payload.vars;
    const nextPlain = [];
    if (Array.isArray(rawVars)) {
      for (const item of rawVars) {
        const name = coerceText(item?.name);
        if (name) {
          nextPlain.push({ name, type: "plain_text", text: String(item?.text ?? "") });
        }
      }
    } else if (rawVars && typeof rawVars === "object") {
      for (const [k, v] of Object.entries(rawVars)) {
        const name = coerceText(k);
        if (name) {
          nextPlain.push({ name, type: "plain_text", text: String(v ?? "") });
        }
      }
    } else {
      throw new WorkerEngineError("缺少 vars 环境变量对象", "bad_request");
    }

    const nextSettings = {
      bindings: [...preserved, ...nextPlain],
    };
    const form = new FormData();
    form.set("settings", JSON.stringify(nextSettings));
    const patchRes = await cfRequest(
      apiToken,
      `/accounts/${accountId}/workers/scripts/${encodeURIComponent(scriptName)}/settings`,
      { method: "PATCH", formBody: form },
    );
    return {
      success: true,
      action,
      account_id: accountId,
      script_name: scriptName,
      bindings: summarizeBindings(patchRes.data?.result?.bindings || nextSettings.bindings),
    };
  }

  throw new WorkerEngineError(`不支持的 Cloudflare 操作：${action || "(空)"}`, "bad_request");
}
