const test = require("node:test");
const assert = require("node:assert/strict");

const store = require("../static/shared/local-store.js");

test("messageKey normalizes source, account, and folder case", () => {
  const k1 = store.messageKey({
    source: "Microsoft",
    account: "User@Example.com",
    folder: "INBOX",
    mid: "m-1",
    subject: "Code",
    received_at: "2026-12-01T10:00:00Z",
  });
  const k2 = store.messageKey({
    source: "microsoft",
    account: "user@example.com",
    folder: "inbox",
    mid: "m-1",
    subject: "Code",
    received_at: "2026-12-01T10:00:00Z",
  });
  assert.equal(k1, k2);
});

test("upsertMessages deduplicates, respects ignored set, and sorts newest first", () => {
  const msgOld = {
    source: "temp",
    account: "a@example.com",
    folder: "inbox",
    mid: "1",
    sender: "noreply@openai.com",
    subject: "Older verify 111222",
    body: "code 111222",
    received_at: "2026-12-01T08:00:00Z",
  };
  const msgNew = {
    source: "temp",
    account: "a@example.com",
    folder: "inbox",
    mid: "2",
    sender: "noreply@openai.com",
    subject: "Your ChatGPT code is 998877",
    body: "verification code 998877",
    received_at: "2026-12-01T10:00:00Z",
  };
  const msgIgnored = {
    source: "temp",
    account: "a@example.com",
    folder: "inbox",
    mid: "3",
    subject: "Deleted",
    received_at: "2026-12-01T11:00:00Z",
  };
  const ignored = new Set([store.messageKey(msgIgnored)]);
  const merged = store.upsertMessages([msgOld], [msgNew, msgOld, msgIgnored], ignored);
  assert.equal(merged.length, 2);
  assert.equal(merged[0].mid, "2");
  assert.equal(merged[1].mid, "1");
});

test("queryMessages and extractMailCode support filters, pagination, and code extraction", () => {
  const messages = [
    {
      source: "generic",
      provider: "icloud-api",
      account: "user1@icloud.com",
      folder: "inbox",
      mid: "10",
      sender: "noreply@tm.openai.com",
      subject: "Your ChatGPT verification code",
      body: "Use code 246810 or ABCD-1234",
      mail_type: "verification",
      codes: ["246810", "ABCD-1234"],
      received_at: "2026-12-01T12:00:00Z",
    },
    {
      source: "microsoft",
      account: "user2@outlook.com",
      folder: "inbox",
      mid: "11",
      sender: "noreply@tm.openai.com",
      subject: "Account deactivated",
      body: "Your ChatGPT access deactivated",
      mail_type: "banned",
      received_at: "2026-12-01T11:00:00Z",
    },
  ];

  const page = store.queryMessages(messages, { source: "generic", limit: 1, offset: 0 });
  assert.equal(page.success, true);
  assert.equal(page.count, 1);
  assert.equal(page.messages[0].mid, "10");

  const codeRes = store.extractMailCode(messages, { email: "user1@icloud.com" }, "ws_test");
  assert.equal(codeRes.found, true);
  assert.equal(codeRes.code, "246810");
  assert.deepEqual(codeRes.codes, ["246810", "ABCD-1234"]);
  assert.equal(codeRes.workspace_id, "ws_test");
});

test("deleteMessages removes matched cache rows and records ignored keys against re-import", () => {
  const m1 = {
    source: "temp",
    account: "a@example.com",
    folder: "inbox",
    mid: "1",
    subject: "Keep me",
    received_at: "2026-12-01T09:00:00Z",
  };
  const m2 = {
    source: "temp",
    account: "a@example.com",
    folder: "inbox",
    mid: "2",
    subject: "Remove me",
    received_at: "2026-12-01T10:00:00Z",
  };
  const delResult = store.deleteMessages([m1, m2], new Set(), { messages: [m2] });
  assert.equal(delResult.response.deleted, 1);
  assert.equal(delResult.messages.length, 1);
  assert.equal(delResult.messages[0].mid, "1");
  assert.equal(delResult.ignored.has(store.messageKey(m2)), true);

  const afterRefetch = store.upsertMessages(delResult.messages, [m2], delResult.ignored);
  assert.equal(afterRefetch.length, 1);
  assert.equal(afterRefetch[0].mid, "1");
});

test("buildDashboardStats aggregates mailbox errors, daily counts, and banned summary", () => {
  const stats = store.buildDashboardStats({
    appVersion: "2.2.0",
    workspaceId: "ws_test",
    accounts: [{ email: "o@outlook.com", last_status: "ok" }],
    tempAddresses: [{ email: "t@temp.com", last_status: "error", last_error_code: "temp_invalid_credential" }],
    genericAccounts: [{ email: "i@icloud.com", last_status: "ok" }],
    refreshResults: [{ email: "r@outlook.com", refreshed_at: new Date().toISOString() }],
    messages: [
      {
        source: "microsoft",
        account: "o@outlook.com",
        sender: "noreply@tm.openai.com",
        subject: "Account deactivated notice",
        body: "account deactivated",
        received_at: new Date().toISOString(),
      },
    ],
  });
  assert.equal(stats.success, true);
  assert.equal(stats.version, "2.2.0");
  assert.equal(stats.mailboxes.total, 3);
  assert.equal(stats.mailboxes.error, 1);
  assert.equal(stats.banned_mail.total, 1);
  assert.equal(stats.messages.cached_total, 1);
  assert.equal(stats.risk.level, "high");
});

test("encryptBackupPayload and decryptBackupPayload roundtrip with AES-256-GCM and reject wrong passphrase", async () => {
  const sampleBundle = {
    format: "gpt-account-manager-backup-v2",
    workspace_id: "ws_crypto",
    local_storage: { "ctgptm.mail.accounts:ws_crypto": "[]" },
    messages: [{ mid: "m1", subject: "Verification 123456" }],
  };
  const envelope = await store.encryptBackupPayload(sampleBundle, "my-secret-pass-2026");
  assert.equal(envelope.format, "gam-encrypted-backup-v1");
  assert.equal(envelope.cipher, "AES-GCM");
  assert.ok(envelope.salt && envelope.iv && envelope.ciphertext);

  const decrypted = await store.decryptBackupPayload(envelope, "my-secret-pass-2026");
  assert.equal(decrypted.workspace_id, "ws_crypto");
  assert.equal(decrypted.messages[0].mid, "m1");

  await assert.rejects(
    () => store.decryptBackupPayload(envelope, "wrong-passphrase"),
    /口令错误|损坏/,
  );
});
