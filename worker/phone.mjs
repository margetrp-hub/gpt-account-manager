import { WorkerEngineError, coerceText, firstText, normalizeBaseUrl, safeFetchText, validatePublicUrl } from "./normalize.mjs";

const DEFAULT_ENDPOINTS = {
  herosms: "https://hero-sms.com/stubs/handler_api.php",
  smsbower: "https://smsbower.online/stubs/handler_api.php",
};

function normalizePhoneProvider(value) {
  const raw = coerceText(value).toLowerCase().replace(/[\s_-]+/g, "");
  if (raw === "herosms") return "herosms";
  if (raw === "smsbower") return "smsbower";
  return "custom";
}

function parseProviderPayload(text) {
  const trimmed = coerceText(text);
  try {
    return JSON.parse(trimmed);
  } catch {
    return trimmed;
  }
}

function assertProviderOk(rawPayload, rawText) {
  const lower = coerceText(rawText).toLowerCase();
  if (lower.includes("no access") || lower.includes("bad_key")) {
    throw new WorkerEngineError("接码平台密钥无效", "phone_provider_auth_failed");
  }
  if (lower.includes("error_sql") || lower.includes("bad_action")) {
    throw new WorkerEngineError(`接码平台错误：${rawText.slice(0, 120)}`, "phone_provider_error");
  }
  if (rawPayload && typeof rawPayload === "object" && !Array.isArray(rawPayload)) {
    const status = coerceText(rawPayload.status || rawPayload.result).toLowerCase();
    if (status === "error" || rawPayload.error) {
      throw new WorkerEngineError(firstText(rawPayload.message, rawPayload.error, rawText.slice(0, 120)), "phone_provider_error");
    }
  }
}

async function callStandardProvider(provider, { endpoint, apiKey, action, extraParams = {} }) {
  if (!apiKey) throw new WorkerEngineError("缺少接码平台 API Key", "phone_provider_key_missing");
  const base = normalizeBaseUrl(endpoint || DEFAULT_ENDPOINTS[provider] || "");
  validatePublicUrl(base, "接码平台地址");
  const qs = new URLSearchParams({ api_key: apiKey, action, ...extraParams });
  const res = await safeFetchText(`${base}?${qs}`, { maxBytes: 262144 });
  if (!res.ok) throw new WorkerEngineError(`接码平台 HTTP ${res.status}`, "phone_provider_http_error");
  const parsed = parseProviderPayload(res.text);
  assertProviderOk(parsed, res.text);
  return { status: res.status, text: res.text, parsed };
}

export async function handlePhoneRoute(path, payload = {}) {
  const provider = normalizePhoneProvider(payload.provider || payload.phone_provider);
  const apiKey = coerceText(payload.api_key || payload.apiKey || payload.phone_api_key);
  const endpoint = coerceText(payload.endpoint || payload.provider_endpoint || payload.phone_provider_endpoint);

  if (path === "/client-api/phone-provider/balance") {
    if (provider === "custom") throw new WorkerEngineError("自定义 API 不支持平台余额校验", "phone_provider_operation_unsupported");
    const res = await callStandardProvider(provider, { endpoint, apiKey, action: "getBalance" });
    let balance = "";
    if (typeof res.parsed === "string" && res.parsed.startsWith("ACCESS_BALANCE:")) {
      balance = res.parsed.split(":")[1] || "";
    } else if (res.parsed && typeof res.parsed === "object") {
      balance = firstText(res.parsed.balance, res.parsed.data?.balance, res.parsed.result);
    }
    return { success: true, provider, balance, http_status: res.status, checked_at: new Date().toISOString() };
  }

  if (path === "/client-api/phone-provider/active-activations") {
    if (provider === "custom") throw new WorkerEngineError("自定义 API 不支持订单同步", "phone_provider_operation_unsupported");
    const res = await callStandardProvider(provider, { endpoint, apiKey, action: "getActiveActivations" });
    const rawList = Array.isArray(res.parsed?.activeActivations)
      ? res.parsed.activeActivations
      : (Array.isArray(res.parsed?.data) ? res.parsed.data : (Array.isArray(res.parsed) ? res.parsed : []));
    const items = rawList.map((item) => ({
      activation_id: firstText(item.activationId, item.activation_id, item.id),
      phone: firstText(item.phoneNumber, item.phone, item.number),
      status: firstText(item.activationStatus, item.status),
      service: firstText(item.serviceCode, item.service),
      country: firstText(item.countryName, item.country, item.countryCode),
      operator: firstText(item.activationOperator, item.operatorName, item.operator),
      cost: firstText(item.activationCost, item.cost, item.price),
      currency: firstText(item.currency, item.currencyCode),
      expires_at: firstText(item.expiresAt, item.expires_at, item.expirationDate),
      can_receive_more: String(item.canGetAnotherSms ?? item.can_receive_more ?? ""),
      code: firstText(item.smsCode, item.sms_code, item.code, item.otp),
      message: firstText(item.smsText, item.sms_text, item.fullSms, item.message, item.text),
      created_at: firstText(item.createdAt, item.created_at),
    })).filter((row) => row.activation_id && row.phone);
    return { success: true, provider, items, pages: 1, http_status: res.status, checked_at: new Date().toISOString() };
  }

  if (path === "/client-api/phone-provider/activation-action") {
    if (provider === "custom") throw new WorkerEngineError("自定义 API 不支持订单操作", "phone_provider_operation_unsupported");
    const action = coerceText(payload.action).toLowerCase();
    const map = { resend: ["3", "已请求下一条短信", false], complete: ["6", "订单已完成", true], cancel: ["8", "订单已取消", true] };
    if (!map[action]) throw new WorkerEngineError("不支持的订单操作", "phone_provider_operation_unsupported");
    const activationId = coerceText(payload.activation_id || payload.activationId);
    if (!activationId) throw new WorkerEngineError("缺少接码订单 ID", "phone_activation_missing");
    const [statusCode, msg, terminal] = map[action];
    const res = await callStandardProvider(provider, { endpoint, apiKey, action: "setStatus", extraParams: { id: activationId, status: statusCode } });
    return {
      success: true,
      provider,
      activation_id: activationId,
      action,
      message: msg,
      provider_response: res.text.slice(0, 500),
      terminal,
      http_status: res.status,
      checked_at: new Date().toISOString(),
    };
  }

  if (path === "/client-api/phone-code/poll") {
    const phone = firstText(payload.phone, payload.phone_number, payload.phoneNumber);
    if (!phone) throw new WorkerEngineError("手机号不能为空", "bad_request");
    if (provider === "custom") {
      const apiUrl = coerceText(payload.api_url || payload.apiUrl)
        .replace(/\{phone\}/g, encodeURIComponent(phone))
        .replace(/\{email\}/g, encodeURIComponent(coerceText(payload.account_email || payload.email)));
      validatePublicUrl(apiUrl, "自定义接码地址");
      const res = await safeFetchText(apiUrl, { maxBytes: 131072 });
      const match = res.text.match(/\b(\d{4,8})\b/);
      return {
        success: true,
        found: Boolean(match),
        code: match ? match[1] : "",
        message: match ? "已收到验证码" : "等待验证码",
        status: match ? "found" : "pending",
      };
    }
    const activationId = firstText(payload.activation_id, payload.activationId, payload.phone_activation_id);
    const res = await callStandardProvider(provider, { endpoint, apiKey, action: "getStatus", extraParams: { id: activationId } });
    let code = "";
    if (typeof res.parsed === "string" && res.parsed.startsWith("STATUS_OK:")) {
      code = res.parsed.split(":")[1] || "";
    } else if (res.parsed && typeof res.parsed === "object") {
      code = firstText(res.parsed.smsCode, res.parsed.code, res.parsed.otp);
    }
    return {
      success: true,
      found: Boolean(code),
      code,
      message: code ? "已收到验证码" : "等待验证码",
      status: code ? "found" : "pending",
    };
  }

  throw new WorkerEngineError("未知接码接口", "not_found");
}
