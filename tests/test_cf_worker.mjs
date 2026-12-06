import test from "node:test";
import assert from "node:assert/strict";

import worker from "../worker/index.mjs";
import { handleCfAction } from "../worker/cf.mjs";

function makeEnv() {
  return {
    APP_VERSION: "2.4.0",
    ASSETS: {
      async fetch(req) {
        const pathname = new URL(req.url).pathname;
        if (pathname === "/cf.html") {
          return new Response("<html><title>CF {{APP_VERSION}}</title></html>", {
            status: 200,
            headers: { "Content-Type": "text/html" },
          });
        }
        return new Response("ok", { status: 200 });
      },
    },
  };
}

test("worker serves /cf and /mail-pool routes and exposes mail-pool-config capability", async () => {
  const env = makeEnv();
  const health = await (await worker.fetch(new Request("https://demo.workers.dev/healthz"), env)).json();
  assert.ok(health.capabilities.includes("cf-fleet"));
  assert.ok(health.capabilities.includes("mail-pool-config"));
  assert.ok(health.capabilities.includes("token-probe"));

  const cfRes = await worker.fetch(new Request("https://demo.workers.dev/cf"), env);
  assert.equal(cfRes.status, 200);
  assert.equal(await cfRes.text(), "<html><title>CF 2.4.0</title></html>");

  const aliasRes = await worker.fetch(new Request("https://demo.workers.dev/mail-pool"), env);
  assert.equal(aliasRes.status, 200);
  assert.equal(await aliasRes.text(), "<html><title>CF 2.4.0</title></html>");
});

test("handleCfAction validates inputs, masks secrets, and manages workers & dns", async () => {
  await assert.rejects(() => handleCfAction({ action: "verify" }), /缺少 Cloudflare API Token/);
  await assert.rejects(() => handleCfAction({ action: "list-dns", api_token: "tok", zone_id: "../../etc" }), /格式无效/);
  await assert.rejects(() => handleCfAction({ action: "worker-settings", api_token: "tok", account_id: "acct12345678", script_name: "../bad" }), /格式无效/);

  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (input, init = {}) => {
    const url = typeof input === "string" ? input : input.url;
    if (url.endsWith("/user/tokens/verify")) {
      return new Response(JSON.stringify({ success: true, result: { status: "active" } }), { status: 200 });
    }
    if (url.endsWith("/accounts?per_page=20")) {
      return new Response(JSON.stringify({ success: true, result: [{ id: "acct12345678", name: "Main", type: "standard" }] }), { status: 200 });
    }
    if (url.endsWith("/accounts/acct12345678/workers/scripts")) {
      return new Response(JSON.stringify({ success: true, result: [{ id: "gam-worker", usage_model: "bundled" }] }), { status: 200 });
    }
    if (url.endsWith("/accounts/acct12345678/workers/subdomain")) {
      return new Response(JSON.stringify({ success: true, result: { subdomain: "demo" } }), { status: 200 });
    }
    if (url.endsWith("/accounts/acct12345678/workers/domains")) {
      return new Response(JSON.stringify({ success: true, result: [] }), { status: 200 });
    }
    if (url.includes("/zones?account.id=acct12345678")) {
      return new Response(JSON.stringify({ success: true, result: [{ id: "zone12345678", name: "example.org", status: "active", plan: { name: "Free" } }] }), { status: 200 });
    }
    if (url.endsWith("/accounts/acct12345678/workers/scripts/gam-worker/settings")) {
      if (init.method === "PATCH") {
        const settingsRaw = String(init.body?.get?.("settings") || "");
        assert.ok(!settingsRaw.includes("extra_readonly_field"));
        const parsed = JSON.parse(settingsRaw);
        assert.deepEqual(Object.keys(parsed), ["bindings"]);
        return new Response(JSON.stringify({ success: true, result: { bindings: [{ name: "SEC", type: "secret_text" }, { name: "ANNOUNCEMENT", type: "plain_text", text: "hi" }] } }), { status: 200 });
      }
      return new Response(JSON.stringify({ success: true, result: { extra_readonly_field: "drop-me", bindings: [{ name: "SEC", type: "secret_text", text: "topsecret" }, { name: "ANNOUNCEMENT", type: "plain_text", text: "old" }] } }), { status: 200 });
    }
    if (url.includes("/zones/zone12345678/dns_records")) {
      if (init.method === "POST") {
        return new Response(JSON.stringify({ success: true, result: { id: "rec12345678", type: "TXT", name: "_verify", content: "v=1" } }), { status: 200 });
      }
      return new Response(JSON.stringify({ success: true, result: [{ id: "rec12345678", type: "TXT", name: "_verify.example.org", content: "v=1", proxied: false, ttl: 1 }] }), { status: 200 });
    }
    throw new Error(`unexpected fetch ${url}`);
  };

  try {
    const env = makeEnv();
    const overviewRes = await worker.fetch(new Request("https://demo.workers.dev/client-api/cf/action", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "overview", api_token: "tok" }),
    }), env);
    assert.equal(overviewRes.status, 200);
    const ov = await overviewRes.json();
    assert.equal(ov.workers[0].workers_dev_url, "https://gam-worker.demo.workers.dev");
    assert.equal(ov.zones[0].name, "example.org");

    const settingsRes = await handleCfAction({
      action: "worker-settings",
      api_token: "tok",
      account_id: "acct12345678",
      script_name: "gam-worker",
    });
    const sec = settingsRes.bindings.find((b) => b.name === "SEC");
    assert.equal(sec.masked, true);
    assert.equal(sec.text, "");

    const patchRes = await handleCfAction({
      action: "update-worker-vars",
      api_token: "tok",
      account_id: "acct12345678",
      script_name: "gam-worker",
      vars: { ANNOUNCEMENT: "hi" },
    });
    assert.equal(patchRes.bindings.length, 2);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("worker handles /client-api/accounts/probe-tokens and post-upload CPA verification", async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (input) => {
    const url = typeof input === "string" ? input : input.url;
    if (url.startsWith("https://chatgpt.com/backend-api/accounts/check/")) {
      const auth = input instanceof Request ? input.headers.get("Authorization") : "";
      if (String(auth).includes("bad-401")) {
        return new Response(JSON.stringify({ detail: "Invalid token" }), { status: 401 });
      }
      return new Response(JSON.stringify({
        accounts: {
          default: {
            account: { id: "acct-1", plan_type: "plus", features: ["codex"] },
            entitlement: { subscription_plan: "plus", has_active_subscription: true },
          },
        },
      }), { status: 200 });
    }
    if (url.endsWith("/v0/management/auth-files?name=test.json")) {
      return new Response(JSON.stringify({ status: "ok" }), { status: 200 });
    }
    if (url.endsWith("/v0/management/auth-files")) {
      return new Response(JSON.stringify({ files: [{ name: "test.json", auth_index: "idx_1" }] }), { status: 200 });
    }
    if (url.endsWith("/v0/management/api-call")) {
      return new Response(JSON.stringify({ status_code: 200 }), { status: 200 });
    }
    throw new Error(`unexpected url ${url}`);
  };

  try {
    const env = makeEnv();
    const probeRes = await worker.fetch(new Request("https://demo.workers.dev/client-api/accounts/probe-tokens", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        items: [
          { id: "1", email: "ok@example.com", access_token: "good-tok" },
          { id: "2", email: "missing@example.com" },
        ],
      }),
    }), env);
    assert.equal(probeRes.status, 200);
    const probeJson = await probeRes.json();
    assert.equal(probeJson.summary.alive, 1);
    assert.equal(probeJson.summary.failed, 1);
    assert.equal(probeJson.results[0].plan_type, "plus");

    const replaceRes = await worker.fetch(new Request("https://demo.workers.dev/client-api/cpa/replace-auth", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        base_url: "https://cpa.example.com",
        management_key: "k",
        name: "test.json",
        auth_file: { email: "ok@example.com", access_token: "good-tok" },
      }),
    }), env);
    assert.equal(replaceRes.status, 200);
    const replaceJson = await replaceRes.json();
    assert.equal(replaceJson.result.action, "replaced_verified");
    assert.equal(replaceJson.result.probe.status_code, 200);
  } finally {
    globalThis.fetch = originalFetch;
  }
});
