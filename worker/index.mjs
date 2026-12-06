import { handleCfAction } from "./cf.mjs";
import { handleCpaRoute, handleProbeTokens } from "./cpa.mjs";
import { handleFetch, provisionMailbox, syncTempJwts } from "./mail.mjs";
import { WorkerEngineError, coerceText, normalizeBaseUrl } from "./normalize.mjs";
import { handlePhoneRoute } from "./phone.mjs";
import { handlePoolPush } from "./pool.mjs";

const REMOVED_EXACT = new Set([
  "/admin",
  "/admin.html",
  "/login",
  "/login.html",
  "/health",
  "/health.html",
  "/network-health",
  "/recover",
  "/recover.html",
  "/cdk",
  "/cdk.html",
  "/api.html",
  "/api-docs",
  "/plugins.html",
  "/public-pool",
  "/nav-links.js",
  "/client-api/public-stats",
  "/client-api/workspaces/recover",
  "/client-api/workspaces/recovery-password",
  "/client-api/workspaces/recover-by-password",
]);

const REMOVED_PREFIXES = ["/admin-api/", "/api/", "/auth/", "/login-debug/", "/public-pool/"];

const HTML_ALIASES = {
  "/": "/index.html",
  "/inbox": "/index.html",
  "/mailboxes": "/mailboxes.html",
  "/accounts": "/accounts.html",
  "/warehouse": "/warehouse.html",
  "/refresh": "/refresh.html",
  "/converter": "/converter.html",
  "/dashboard": "/dashboard.html",
  "/cf": "/cf.html",
  "/settings": "/settings.html",
};

const CLOUD_CAPABILITIES = [
  "graph",
  "temp",
  "icloud-api",
  "external-api",
  "cloudmail",
  "cpa-remote",
  "phone",
  "converter",
  "pool-push",
  "mail-provision",
  "cf-fleet",
  "token-probe",
];

function jsonResponse(payload, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
    },
  });
}

function buildTopLinks(env = {}) {
  const candidates = [
    [coerceText(env.GROUP_LABEL) || "交流群", env.GROUP_URL],
    [coerceText(env.DOCS_LABEL) || "使用教程", env.DOCS_URL],
    [coerceText(env.RELAY_LABEL) || "中转站", env.RELAY_URL],
    [coerceText(env.STORE_LABEL) || "商城", env.STORE_URL],
    [coerceText(env.PUBLIC_POOL_LABEL) || "公益站", env.PUBLIC_POOL_URL],
  ];
  const links = [];
  for (const [label, rawUrl] of candidates) {
    const url = normalizeBaseUrl(rawUrl);
    if (url && /^https?:\/\//i.test(url)) {
      links.push({ label, url });
    }
  }
  return links;
}

function publicConfigPayload(env = {}) {
  return {
    title: coerceText(env.APP_TITLE) || "GPT账号管理助手",
    version: coerceText(env.APP_VERSION) || "2.4.0",
    mode: "personal",
    engine: "cloudflare",
    capabilities: [...CLOUD_CAPABILITIES],
    announcement: coerceText(env.ANNOUNCEMENT),
    top_links: buildTopLinks(env),
    portable_download_url: coerceText(env.PORTABLE_DOWNLOAD_URL)
      || "https://github.com/margetrp-hub/gpt-account-manager/releases/latest",
  };
}

async function readJsonBody(request) {
  const text = await request.text();
  if (!text.trim()) return {};
  return JSON.parse(text);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = url.pathname;
    const normalized = path.toLowerCase().replace(/\/+$/, "") || "/";
    const version = coerceText(env?.APP_VERSION) || "2.4.0";

    if (REMOVED_EXACT.has(normalized) || REMOVED_PREFIXES.some((prefix) => normalized.startsWith(prefix))) {
      return new Response("Not Found", { status: 404 });
    }

    if (request.method === "GET" && path === "/healthz") {
      return jsonResponse({
        ok: true,
        app: "gpt-account-manager",
        version,
        mode: "personal",
        engine: "cloudflare",
        capabilities: [...CLOUD_CAPABILITIES],
      });
    }

    if (request.method === "GET" && path === "/public-config") {
      return jsonResponse(publicConfigPayload(env));
    }

    if (path.startsWith("/client-api/")) {
      try {
        if (
          path === "/client-api/proxy/check"
          || path === "/client-api/accounts/check-subscription"
          || path.startsWith("/client-api/cpa/login-")
        ) {
          throw new WorkerEngineError(
            "requires_local_engine: 代理检测、协议登录刷新与在线订阅核验需本机便携引擎",
            "requires_local_engine",
            "请下载并启动 Windows 便携版，点击右上角切换到「本机便携引擎」。",
          );
        }
        if (request.method === "POST" && path === "/client-api/fetch") {
          return jsonResponse(await handleFetch(await readJsonBody(request), env));
        }
        if (request.method === "POST" && path === "/client-api/temp-addresses/sync-jwts") {
          return jsonResponse(await syncTempJwts(await readJsonBody(request)));
        }
        if (request.method === "POST" && path === "/client-api/mail/provision") {
          return jsonResponse(await provisionMailbox(await readJsonBody(request), env));
        }
        if (request.method === "POST" && path === "/client-api/pool/push") {
          return jsonResponse(await handlePoolPush(await readJsonBody(request)));
        }
        if (request.method === "POST" && path === "/client-api/cf/action") {
          return jsonResponse(await handleCfAction(await readJsonBody(request)));
        }
        if (request.method === "POST" && path === "/client-api/accounts/probe-tokens") {
          return jsonResponse(await handleProbeTokens(await readJsonBody(request)));
        }
        if (request.method === "POST" && path.startsWith("/client-api/cpa/")) {
          return jsonResponse(await handleCpaRoute(path, await readJsonBody(request)));
        }
        if (request.method === "POST" && path === "/client-api/accounts/lifecycle-refresh") {
          return jsonResponse(await handleCpaRoute(path, await readJsonBody(request)));
        }
        if (request.method === "POST" && (path.startsWith("/client-api/phone-provider/") || path === "/client-api/phone-code/poll")) {
          return jsonResponse(await handlePhoneRoute(path, await readJsonBody(request)));
        }
        return jsonResponse({ success: false, error: "Not Found" }, 404);
      } catch (err) {
        const isTyped = err instanceof WorkerEngineError;
        return jsonResponse(
          {
            success: false,
            error: String(err?.message || "请求失败").slice(0, 500),
            error_code: isTyped ? err.code : "bad_request",
            error_hint: isTyped ? err.hint : "",
            retryable: isTyped ? err.retryable : false,
          },
          400,
        );
      }
    }

    if (!env?.ASSETS) {
      return new Response("Not Found", { status: 404 });
    }

    const mappedHtml = HTML_ALIASES[normalized];
    if (mappedHtml || normalized.endsWith(".html")) {
      const targetUrl = new URL(request.url);
      if (mappedHtml) targetUrl.pathname = mappedHtml;
      const assetRes = await env.ASSETS.fetch(new Request(targetUrl.toString(), request));
      if (!assetRes.ok) return assetRes;
      const html = (await assetRes.text()).replace(/\{\{APP_VERSION\}\}/g, version);
      const headers = new Headers(assetRes.headers);
      headers.set("Content-Type", "text/html; charset=utf-8");
      headers.set("Cache-Control", "no-store");
      headers.delete("Content-Length");
      return new Response(html, { status: assetRes.status, headers });
    }

    return env.ASSETS.fetch(request);
  },
};
