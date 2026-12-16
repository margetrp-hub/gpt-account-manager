const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const userSettings = require("../static/shared/user-settings.js");

test("userSettings normalizes settings, syncs legacy keys, and formats pool payloads", () => {
  const storeMap = new Map();
  const mockStorage = {
    getItem: (k) => (storeMap.has(k) ? storeMap.get(k) : null),
    setItem: (k, v) => storeMap.set(k, String(v)),
  };
  const saved = userSettings.saveSettings({
    appearance: { theme: "dark", palette: "iris", density: "compact", fontScale: 1.1, spotlight: false },
    mailProviders: { cfmailBaseUrl: "https://temp.example.com/" },
    poolTargets: [{ name: "CPA", type: "cpa", endpoint: "http://127.0.0.1:8317/", token: "k1" }],
    cfAccounts: [{ name: "主力CF", accountId: "0123456789abcdef0123456789abcdef", apiToken: "cf_tok_1", workersCount: 3, zonesCount: 2 }],
  }, mockStorage);

  assert.equal(saved.appearance.theme, "dark");
  assert.equal(saved.appearance.palette, "iris");
  assert.equal(saved.appearance.density, "compact");
  assert.equal(saved.appearance.fontScale, 1.1);
  assert.equal(saved.appearance.spotlight, false);
  assert.equal(saved.mailProviders.cfmailBaseUrl, "https://temp.example.com");
  assert.equal(saved.poolTargets[0].endpoint, "http://127.0.0.1:8317");
  assert.equal(saved.cfAccounts.length, 1);
  assert.equal(saved.cfAccounts[0].name, "主力CF");
  assert.equal(saved.cfAccounts[0].workersCount, 3);

  const reloaded = userSettings.loadSettings(mockStorage);
  assert.equal(reloaded.appearance.palette, "iris");
  assert.equal(reloaded.cfAccounts[0].accountId, "0123456789abcdef0123456789abcdef");

  for (const paletteName of ["ios", "google", "glacier", "liquid-glass", "cobalt", "bento", "obsidian", "black-gold", "wasteland-industrial", "neutral-black", "nexus", "pop", "vermilion", "mineral", "jade", "iris", "dream-pink", "powder-blue", "default"]) {
    const palSaved = userSettings.normalizeSettings({ appearance: { palette: paletteName } });
    assert.equal(palSaved.appearance.palette, paletteName);
  }
  assert.equal(userSettings.normalizeSettings({ appearance: { palette: "unknown-x" } }).appearance.palette, "cobalt");

  const designSaved = userSettings.normalizeSettings({ appearance: { design: "bento", font: "noto-serif", fontSize: 17, pack: "bento" } });
  assert.equal(designSaved.appearance.design, "bento");
  assert.equal(designSaved.appearance.font, "noto-serif");
  assert.equal(designSaved.appearance.fontSize, 17);
  assert.equal(designSaved.appearance.pack, "bento");
  assert.equal(userSettings.normalizeSettings({ appearance: { design: "unknown-design" } }).appearance.design, "glass");

  userSettings.syncLegacyScopedSettings("ws_1", reloaded, mockStorage);
  assert.equal(JSON.parse(storeMap.get("ctgptm.tempSettings:ws_1")).base_url, "https://temp.example.com");
  assert.equal(JSON.parse(storeMap.get("ctgptm.cpaSettings:ws_1")).base_url, "http://127.0.0.1:8317");

  const txt = userSettings.formatItemsForPool([
    { email: "a@outlook.com", source: "microsoft", password: "p", client_id: "c", refresh_token: "r", category: "G" },
  ], "txt-lines");
  assert.equal(txt, "a@outlook.com----p----c----r----G");

  const sub2Payload = JSON.parse(userSettings.formatItemsForPool([
    { email: "b@example.com", auth_file: { email: "b@example.com", access_token: "at-1", account_id: "acct-1" } },
  ], "sub2api"));
  assert.equal(sub2Payload.data.type, "sub2api-data");
  assert.equal(sub2Payload.data.version, 1);
  assert.equal(sub2Payload.data.accounts[0].platform, "openai");
  assert.equal(sub2Payload.data.accounts[0].credentials.access_token, "at-1");
});

test("mailboxImportUi treats URL-only icloud-api and external-api rows as valid credentials", () => {
  const sandbox = {
    window: {},
    document: { body: { classList: { toggle() {} } } },
  };
  vm.runInNewContext(
    fs.readFileSync("static/shared/mailbox-import-ui.js", "utf8"),
    sandbox,
    { filename: "mailbox-import-ui.js" },
  );
  const helper = sandbox.window.GAM.mailboxImportUi.createMailboxImportUiHelper({
    parseLines: () => ({ rows: [], errors: [] }),
  });
  const summary = helper.summarizeRows([
    { id: "1", source: "generic", mode: "icloud-api", password: "", imap_host: "https://mail.example/api/share/abc" },
    { id: "2", source: "generic", mode: "external-api", password: "", imap_host: "https://api.example/code?email={email}" },
    { id: "3", source: "generic", mode: "imap", password: "", imap_host: "imap.gmail.com" },
  ], { includeMissing: true });
  assert.equal(summary.total, 3);
  assert.equal(summary.missing, 1);
  assert.equal(summary.issues, 1);
});
