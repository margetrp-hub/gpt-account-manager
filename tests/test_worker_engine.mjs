import test from "node:test";
import assert from "node:assert/strict";

import worker from "../worker/index.mjs";

function makeEnv(extra = {}) {
  return {
    APP_VERSION: "2.1.0",
    APP_TITLE: "GPT账号管理助手",
    ANNOUNCEMENT: "免费双引擎公测中",
    GROUP_LABEL: "交流群",
    GROUP_URL: "https://example.com/group",
    DOCS_LABEL: "教程",
    DOCS_URL: "https://example.com/docs",
    PORTABLE_DOWNLOAD_URL: "https://github.com/margetrp-hub/gpt-account-manager/releases/latest",
    ASSETS: {
      async fetch(req) {
        const pathname = new URL(req.url).pathname;
        if (pathname === "/index.html") {
          return new Response("<html><title>{{APP_VERSION}}</title></html>", {
            status: 200,
            headers: { "Content-Type": "text/html" },
          });
        }
        return new Response("static asset", { status: 200 });
      },
    },
    ...extra,
  };
}

test("worker serves healthz, public-config, HTML version injection, and blocks removed admin routes", async () => {
  const env = makeEnv();

  const healthRes = await worker.fetch(new Request("https://demo.workers.dev/healthz"), env);
  assert.equal(healthRes.status, 200);
  const health = await healthRes.json();
  assert.equal(health.ok, true);
  assert.equal(health.version, "2.1.0");
  assert.equal(health.mode, "personal");
  assert.equal(health.engine, "cloudflare");
  assert.ok(health.capabilities.includes("icloud-api"));

  const cfgRes = await worker.fetch(new Request("https://demo.workers.dev/public-config"), env);
  assert.equal(cfgRes.status, 200);
  const cfg = await cfgRes.json();
  assert.equal(cfg.announcement, "免费双引擎公测中");
  assert.equal(cfg.top_links.length, 2);
  assert.equal(cfg.top_links[0].url, "https://example.com/group");

  const htmlRes = await worker.fetch(new Request("https://demo.workers.dev/"), env);
  assert.equal(htmlRes.status, 200);
  assert.equal(await htmlRes.text(), "<html><title>2.1.0</title></html>");

  for (const removed of ["/admin.html", "/admin-api/extract-jwts", "/api/messages", "/auth/login"]) {
    const res = await worker.fetch(new Request(`https://demo.workers.dev${removed}`), env);
    assert.equal(res.status, 404, `Expected 404 for ${removed}`);
  }
});

test("worker enforces requires_local_engine on login-start, proxy/check, check-subscription, and private CPA SSRF", async () => {
  const env = makeEnv();
  for (const path of [
    "/client-api/proxy/check",
    "/client-api/accounts/check-subscription",
    "/client-api/cpa/login-start",
  ]) {
    const res = await worker.fetch(
      new Request(`https://demo.workers.dev${path}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      }),
      env,
    );
    assert.equal(res.status, 400);
    const body = await res.json();
    assert.equal(body.error_code, "requires_local_engine");
  }

  const ssrfRes = await worker.fetch(
    new Request("https://demo.workers.dev/client-api/cpa/scan-401", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ base_url: "http://127.0.0.1:8317", management_key: "secret" }),
    }),
    env,
  );
  assert.equal(ssrfRes.status, 400);
  const ssrfBody = await ssrfRes.json();
  assert.equal(ssrfBody.error_code, "requires_local_engine");
});

test("worker fetches Graph, CFMail parsed_mails->mails fallback, iCloud API, and External API", async () => {
  const env = makeEnv();
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (input, init) => {
    const url = typeof input === "string" ? input : input.url;
    if (url === "https://login.microsoftonline.com/consumers/oauth2/v2.0/token") {
      return new Response(JSON.stringify({
        access_token: "graph-access",
        refresh_token: "rt-rotated",
        scope: "Mail.Read offline_access",
      }), { status: 200 });
    }
    if (url.startsWith("https://graph.microsoft.com/v1.0/me/mailFolders/inbox/messages")) {
      return new Response(JSON.stringify({
        value: [{
          id: "g-1",
          subject: "Your ChatGPT code is 135790",
          from: { emailAddress: { address: "noreply@tm.openai.com" } },
          body: { contentType: "text", content: "Code: 135790" },
          receivedDateTime: "2026-12-01T10:00:00Z",
        }],
      }), { status: 200 });
    }
    if (url.startsWith("https://graph.microsoft.com/v1.0/me/mailFolders/junkemail/messages")) {
      return new Response(JSON.stringify({ value: [] }), { status: 200 });
    }
    if (url.startsWith("https://temp.example.com/api/parsed_mails")) {
      return new Response("Not Found", { status: 404 });
    }
    if (url.startsWith("https://temp.example.com/api/mails")) {
      return new Response(JSON.stringify({
        results: [{
          id: "t-1",
          source: "openai",
          subject: "Temp OTP 246810",
          text: "Verification code: 246810",
          created_at: "2026-12-01T11:00:00Z",
        }],
      }), { status: 200 });
    }
    if (url.startsWith("https://icloud.example.com/s/share123")) {
      return new Response(JSON.stringify({
        data: [{
          id: "ic-1",
          from: "noreply@openai.com",
          subject: "iCloud verify",
          code: "776655",
          created_at: "2026-12-01T11:30:00Z",
        }],
      }), { status: 200 });
    }
    if (url === "https://ext.example.com/code?email=e%40example.com&token=k1") {
      return new Response(JSON.stringify({ otp: "ABCD-4321", message: "Your code is ABCD-4321" }), { status: 200 });
    }
    throw new Error(`Unexpected upstream URL in test: ${url} (${init?.method || "GET"})`);
  };

  try {
    const res = await worker.fetch(
      new Request("https://demo.workers.dev/client-api/fetch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          limit: 5,
          accounts: [{ email: "o@outlook.com", client_id: "cid", refresh_token: "rt-old" }],
          temp_addresses: [{ email: "t@temp.example.com", base_url: "https://temp.example.com", jwt: "jwt-1" }],
          generic_accounts: [
            { email: "ic@icloud.com", mode: "icloud-api", imap_host: "https://icloud.example.com/s/share123" },
            { email: "e@example.com", mode: "external-api", password: "k1", imap_host: "https://ext.example.com/code?email={email}&token={token}" },
          ],
        }),
      }),
      env,
    );
    assert.equal(res.status, 200);
    const body = await res.json();
    assert.equal(body.summary.total, 4);
    assert.equal(body.summary.ok, 4);
    const msResult = body.results.find((r) => r.email === "o@outlook.com");
    assert.equal(msResult.rotated_refresh_token, "rt-rotated");
    assert.equal(body.messages.length, 4);
    assert.ok(body.messages.some((m) => m.codes.includes("135790")));
    assert.ok(body.messages.some((m) => m.codes.includes("246810")));
    assert.ok(body.messages.some((m) => m.codes.includes("776655")));
    assert.ok(body.messages.some((m) => m.codes.includes("ABCD-4321")));
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("worker forwards phone-provider balance and public CPA scan-401", async () => {
  const env = makeEnv();
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (input) => {
    const url = typeof input === "string" ? input : input.url;
    if (url.startsWith("https://hero-sms.com/stubs/handler_api.php")) {
      return new Response("ACCESS_BALANCE:42.50", { status: 200 });
    }
    if (url === "https://cpa.public.example/v0/management/auth-files") {
      return new Response(JSON.stringify({
        files: [{ id: "f1", email: "bad@example.com", status_code: 401, status_message: "401 unauthorized" }],
      }), { status: 200 });
    }
    throw new Error(`Unexpected fetch URL: ${url}`);
  };

  try {
    const phoneRes = await worker.fetch(
      new Request("https://demo.workers.dev/client-api/phone-provider/balance", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ provider: "herosms", api_key: "key-1" }),
      }),
      env,
    );
    assert.equal(phoneRes.status, 200);
    const phoneBody = await phoneRes.json();
    assert.equal(phoneBody.balance, "42.50");

    const cpaRes = await worker.fetch(
      new Request("https://demo.workers.dev/client-api/cpa/scan-401", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ base_url: "https://cpa.public.example", management_key: "mgmt-1" }),
      }),
      env,
    );
    assert.equal(cpaRes.status, 200);
    const cpaBody = await cpaRes.json();
    assert.equal(cpaBody.success, true);
    assert.equal(cpaBody.total, 1);
  } finally {
    globalThis.fetch = originalFetch;
  }
});
