const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const CONVERTER_HTML = path.join(__dirname, "..", "static", "converter.html");
const ALL_FORMATS = [
  "sub2api",
  "cpa",
  "cockpit",
  "9router",
  "codex",
  "axonhub",
  "codexmanager",
  "opencode",
  "newapi",
  "tokens-txt",
  "csv",
  "env",
];

function createFakeElement(selector, overrides = {}) {
  const listeners = {};
  const attrs = {};
  let hidden = Boolean(overrides.hidden);
  return {
    selector,
    listeners,
    attrs,
    value: "",
    textContent: "",
    innerHTML: "",
    disabled: false,
    files: [],
    dataset: { ...(overrides.dataset || {}) },
    style: {},
    classList: {
      set: new Set(),
      add(cls) {
        this.set.add(cls);
      },
      remove(cls) {
        this.set.delete(cls);
      },
      toggle(cls, force) {
        if (force === undefined) {
          if (this.set.has(cls)) this.set.delete(cls);
          else this.set.add(cls);
          return this.set.has(cls);
        }
        if (force) this.set.add(cls);
        else this.set.delete(cls);
        return Boolean(force);
      },
      contains(cls) {
        return this.set.has(cls);
      },
    },
    get hidden() {
      return hidden;
    },
    set hidden(val) {
      hidden = Boolean(val);
    },
    addEventListener(type, fn) {
      listeners[type] = fn;
    },
    setAttribute(key, val) {
      attrs[key] = String(val);
    },
    getAttribute(key) {
      return attrs[key] ?? null;
    },
    click() {
      if (typeof listeners.click === "function") {
        listeners.click({ target: this });
      }
    },
    remove() {},
    select() {},
  };
}

function dispatch(element, type) {
  const fn = element.listeners[type];
  assert.equal(typeof fn, "function", `missing ${type} listener on ${element.selector}`);
  fn({ target: element });
}

function loadConverter(htmlPath = CONVERTER_HTML) {
  const html = fs.readFileSync(htmlPath, "utf8");
  const scripts = Array.from(html.matchAll(/<script>([\s\S]*?)<\/script>/g));
  const mainScript = scripts.map((m) => m[1]).find((code) => code.includes("FORMAT_META"));
  assert.ok(mainScript, "expected converter inline script containing FORMAT_META");

  const elements = new Map();
  const formatButtons = ALL_FORMATS.map((format) => {
    const el = createFakeElement(`[data-format="${format}"]`, { dataset: { format } });
    el.setAttribute("aria-pressed", format === "sub2api" ? "true" : "false");
    return el;
  });

  const downloads = [];
  const document = {
    querySelector(selector) {
      if (!elements.has(selector)) {
        elements.set(selector, createFakeElement(selector));
      }
      return elements.get(selector);
    },
    querySelectorAll(selector) {
      if (selector === "[data-format]") {
        return formatButtons;
      }
      return [];
    },
    addEventListener() {},
    createElement(tag) {
      if (tag === "a") {
        const anchor = {
          href: "",
          download: "",
          click() {
            downloads.push({ href: this.href, download: this.download });
          },
          remove() {},
        };
        return anchor;
      }
      return createFakeElement(tag);
    },
    body: {
      append() {},
    },
    execCommand() {
      return true;
    },
  };

  const sandbox = {
    window: { GAM: {} },
    document,
    navigator: {
      clipboard: {
        async writeText() {},
      },
    },
    Blob,
    URL: {
      createObjectURL: () => "blob:mock-url",
      revokeObjectURL: () => {},
    },
    TextEncoder,
    TextDecoder,
    atob: (str) => Buffer.from(str, "base64").toString("binary"),
    btoa: (bin) => Buffer.from(bin, "binary").toString("base64"),
    setTimeout: () => 0,
    Date,
    Math,
    JSON,
    Object,
    Array,
    Number,
    String,
    Boolean,
    WeakSet,
    Error,
  };

  vm.runInNewContext(mainScript, sandbox);
  return { elements, formatButtons, downloads, document };
}

function jwtWithPayload(payload) {
  return [
    Buffer.from(JSON.stringify({ alg: "none", typ: "JWT" })).toString("base64url"),
    Buffer.from(JSON.stringify(payload)).toString("base64url"),
    "sig",
  ].join(".");
}

function selectFormat(formatButtons, format) {
  const btn = formatButtons.find((item) => item.dataset.format === format);
  assert.ok(btn, `missing format button ${format}`);
  dispatch(btn, "click");
  return btn;
}

test("all 12 format buttons exist in converter.html and switch cleanly", () => {
  const { elements, formatButtons } = loadConverter();
  const input = elements.get("#session-input");
  const output = elements.get("#output");

  input.value = JSON.stringify({
    user: { id: "user-1", email: "alice@example.com" },
    expires: "2026-08-06T14:29:36.155Z",
    account: { id: "acc-uuid-1", planType: "plus" },
    accessToken: jwtWithPayload({
      exp: 1786026576,
      "https://api.openai.com/auth": { chatgpt_account_id: "acc-uuid-1", chatgpt_plan_type: "plus" },
    }),
    sessionToken: "sess-token-1",
  });
  dispatch(input, "input");

  for (const format of ALL_FORMATS) {
    const btn = selectFormat(formatButtons, format);
    assert.equal(btn.getAttribute("aria-pressed"), "true");
    assert.ok(output.value.length > 0, `expected non-empty output for ${format}`);
  }
});

test("sub2api uses JWT exp without refreshToken and omits expiry when refreshable (upstream a097eb1)", () => {
  const { elements } = loadConverter();
  const input = elements.get("#session-input");
  const output = elements.get("#output");

  input.value = JSON.stringify([
    {
      user: { email: "short@example.com" },
      accessToken: jwtWithPayload({
        exp: 1780473960,
        "https://api.openai.com/auth": { chatgpt_account_id: "acct-short" },
      }),
    },
    {
      user: { email: "refreshable@example.com" },
      accessToken: jwtWithPayload({
        exp: 1780473960,
        "https://api.openai.com/auth": { chatgpt_account_id: "acct-refresh" },
      }),
      refreshToken: "real-rt-123",
      expiresAt: "2026-09-01T00:00:00.000Z",
    },
  ]);
  dispatch(input, "input");

  const doc = JSON.parse(output.value);
  assert.equal(doc.accounts.length, 2);

  const shortAcct = doc.accounts[0];
  assert.equal(shortAcct.expires_at, 1780473960);
  assert.equal(shortAcct.auto_pause_on_expired, true);

  const refreshAcct = doc.accounts[1];
  assert.equal(refreshAcct.expires_at, undefined);
  assert.equal(refreshAcct.auto_pause_on_expired, undefined);
  assert.equal(refreshAcct.credentials.expires_at, undefined);
  assert.equal(refreshAcct.credentials.expires_in, undefined);
});

test("codex auth.json export matches native CLI shape (upstream b66f6fb)", () => {
  const { elements, formatButtons, downloads } = loadConverter();
  const input = elements.get("#session-input");
  const output = elements.get("#output");

  selectFormat(formatButtons, "codex");
  input.value = JSON.stringify({
    user: { id: "u-1", email: "codex@example.com" },
    expires: "2026-08-06T14:29:36.155Z",
    account: { id: "00000000-0000-4000-9000-000000000000", planType: "plus" },
    accessToken: "access-codex",
  });
  dispatch(input, "input");

  const parsed = JSON.parse(output.value);
  assert.equal(parsed.auth_mode, "chatgpt");
  assert.equal(parsed.OPENAI_API_KEY, null);
  assert.equal(parsed.tokens.access_token, "access-codex");
  assert.equal(parsed.tokens.refresh_token, "");
  assert.equal(parsed.tokens.account_id, "00000000-0000-4000-9000-000000000000");
  assert.equal(parsed.tokens.id_token.split(".").length, 3);
  assert.match(parsed.last_refresh, /^\d{4}-\d{2}-\d{2}T/);

  dispatch(elements.get("#download-output"), "click");
  assert.match(downloads[0].download, /\.codex\..+\.json$/);
});

test("opencode and newapi exports produce expected schema and round-trip into codex", () => {
  const { elements, formatButtons } = loadConverter();
  const input = elements.get("#session-input");
  const output = elements.get("#output");

  input.value = JSON.stringify({
    email: "dev@example.com",
    accessToken: jwtWithPayload({ exp: 1786026576, email: "dev@example.com" }),
    refreshToken: "rt-opencode",
    accountId: "acct-oc-1",
    planType: "team",
  });
  dispatch(input, "input");

  selectFormat(formatButtons, "opencode");
  const oc = JSON.parse(output.value);
  assert.equal(oc.openai.type, "oauth");
  assert.equal(oc.openai.refresh, "rt-opencode");
  assert.equal(oc.openai.accountId, "acct-oc-1");
  assert.equal(typeof oc.openai.expires, "number");

  selectFormat(formatButtons, "newapi");
  const na = JSON.parse(output.value);
  assert.equal(na.type, 1);
  assert.equal(na.name, "dev@example.com");
  assert.ok(na.key.length > 10);
  const other = JSON.parse(na.other);
  assert.equal(other.account_id, "acct-oc-1");
  assert.equal(other.plan_type, "team");

  // Round-trip OpenCode JSON back into Codex CLI auth.json
  selectFormat(formatButtons, "codex");
  input.value = JSON.stringify(oc);
  dispatch(input, "input");
  const rtCodex = JSON.parse(output.value);
  assert.equal(rtCodex.tokens.refresh_token, "rt-opencode");
  assert.equal(rtCodex.tokens.account_id, "acct-oc-1");
});

test("tokens-txt, csv, and env formats export text/table/dotenv and round-trip", () => {
  const { elements, formatButtons, downloads } = loadConverter();
  const input = elements.get("#session-input");
  const output = elements.get("#output");

  input.value = JSON.stringify([
    {
      email: "a@example.com",
      name: "Alice, Org",
      accessToken: "atk-1",
      refreshToken: "rtk-1",
      account: { id: "acc-1", planType: "plus" },
    },
    {
      email: "b@example.com",
      accessToken: "atk-2",
      account: { id: "acc-2", planType: "free" },
    },
  ]);
  dispatch(input, "input");

  // tokens-txt
  selectFormat(formatButtons, "tokens-txt");
  const txtLines = output.value.split("\n");
  assert.equal(txtLines.length, 2);
  assert.equal(txtLines[0], "a@example.com----atk-1----rtk-1----acc-1----plus");
  assert.equal(txtLines[1], "b@example.com----atk-2--------acc-2----free");
  dispatch(elements.get("#download-output"), "click");
  assert.match(downloads.at(-1).download, /\.tokens-txt\..+\.txt$/);

  // csv
  selectFormat(formatButtons, "csv");
  const csvLines = output.value.split("\n");
  assert.equal(csvLines.length, 3);
  assert.match(csvLines[0], /^email,name,account_id,plan_type,expires_at,/);
  assert.ok(csvLines[1].includes('"Alice, Org"'));
  dispatch(elements.get("#download-output"), "click");
  assert.match(downloads.at(-1).download, /\.csv\..+\.csv$/);

  // env
  selectFormat(formatButtons, "env");
  assert.ok(output.value.includes("OPENAI_ACCESS_TOKEN_1=atk-1"));
  assert.ok(output.value.includes("OPENAI_REFRESH_TOKEN_1=rtk-1"));
  assert.ok(output.value.includes("OPENAI_ACCESS_TOKEN_2=atk-2"));
  dispatch(elements.get("#download-output"), "click");
  assert.match(downloads.at(-1).download, /\.env\..+\.env$/);

  // Round-trip delimited txt back into sub2api JSON
  selectFormat(formatButtons, "sub2api");
  input.value = txtLines.join("\n");
  dispatch(input, "input");
  const rebuilt = JSON.parse(output.value);
  assert.equal(rebuilt.accounts.length, 2);
  assert.equal(rebuilt.accounts[0].extra.email, "a@example.com");
  assert.equal(rebuilt.accounts[1].credentials.plan_type, "free");
});
