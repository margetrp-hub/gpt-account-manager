(function initEngineRuntime() {
  const THEME_KEY = "gam.theme";
  const ENGINE_MODE_KEY = "gam.engineMode";
  const LOCAL_URL_KEY = "gam.localEngineUrl";
  const ANNOUNCEMENT_DISMISS_KEY = "gam.announcementDismissed";
  const DEFAULT_LOCAL_URL = "http://127.0.0.1:8765";
  const DEFAULT_PORTABLE_URL = "https://github.com/margetrp-hub/gpt-account-manager/releases/latest";

  const savedTheme = (() => {
    try {
      const s = window.GAM?.userSettings?.loadSettings?.();
      if (s?.appearance) {
        window.GAM.userSettings.applyAppearanceToDocument(s.appearance);
        return s.appearance.theme;
      }
      return localStorage.getItem(THEME_KEY) || "light";
    } catch {
      return "light";
    }
  })();
  document.documentElement.dataset.theme = savedTheme === "dark" ? "dark" : "light";
  document.documentElement.dataset.uiMode = document.documentElement.dataset.theme;

  const nativeFetch = window.fetch.bind(window);
  const CLOUD_FETCH_JOBS = new Map();

  let publicConfig = {
    title: "GPT账号管理助手",
    version: "2.5.0",
    mode: "personal",
    engine: "local",
    deploy_mode: "local",
    capabilities: [],
    announcement: "",
    top_links: [],
    portable_download_url: DEFAULT_PORTABLE_URL,
  };
  let hostEngine = "local";
  let localHealthOk = null;

  function resolveDeployMode() {
    if (hostEngine === "cloudflare") return "cloudflare";
    const cfgMode = String(publicConfig?.deploy_mode || "").trim().toLowerCase();
    if (cfgMode === "local" || cfgMode === "server") return cfgMode;
    try {
      const host = String(window.location?.hostname || "").toLowerCase();
      if (host === "127.0.0.1" || host === "localhost" || host === "::1" || host === "[::1]") {
        return "local";
      }
    } catch {
      // ignore
    }
    return "server";
  }

  function getWorkspaceId(headersOrUrl) {
    try {
      const fromHeader = headersOrUrl?.headers?.get?.("X-Workspace-Id")
        || headersOrUrl?.headers?.["X-Workspace-Id"]
        || headersOrUrl?.headers?.["x-workspace-id"];
      if (fromHeader) return String(fromHeader).trim();
    } catch {
      // ignore
    }
    return window.GAM?.base?.getWorkspaceId?.() || localStorage.getItem("ctgptm.workspaceId") || "public";
  }

  function getLocalEngineUrl() {
    try {
      const raw = localStorage.getItem(LOCAL_URL_KEY) || DEFAULT_LOCAL_URL;
      return raw.trim().replace(/\/+$/, "") || DEFAULT_LOCAL_URL;
    } catch {
      return DEFAULT_LOCAL_URL;
    }
  }

  function setLocalEngineUrl(url) {
    const clean = String(url || "").trim().replace(/\/+$/, "") || DEFAULT_LOCAL_URL;
    localStorage.setItem(LOCAL_URL_KEY, clean);
    return clean;
  }

  function getEngineMode() {
    if (hostEngine === "local") return "local";
    try {
      return localStorage.getItem(ENGINE_MODE_KEY) === "local" ? "local" : "cloud";
    } catch {
      return "cloud";
    }
  }

  function setEngineMode(mode) {
    const next = mode === "local" ? "local" : "cloud";
    localStorage.setItem(ENGINE_MODE_KEY, next);
    renderEngineBadge();
    return next;
  }

  function toggleTheme() {
    const current = document.documentElement.dataset.theme === "dark" ? "dark" : "light";
    const next = current === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    document.documentElement.dataset.uiMode = next;
    try {
      localStorage.setItem(THEME_KEY, next);
      const settingsApi = window.GAM?.userSettings;
      if (settingsApi) {
        const cur = settingsApi.loadSettings();
        cur.appearance.theme = next;
        settingsApi.saveSettings(cur);
        settingsApi.applyAppearanceToDocument(cur.appearance);
      }
    } catch {
      // ignore
    }
    updateThemeButton();
    return next;
  }

  function jsonResponse(payload, status = 200) {
    return new Response(JSON.stringify(payload), {
      status,
      headers: {
        "Content-Type": "application/json; charset=utf-8",
        "Cache-Control": "no-store",
      },
    });
  }

  function readLocalJson(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch {
      return fallback;
    }
  }

  function loadStoredAccounts(workspaceId) {
    const scoped = readLocalJson(`ctgptm.mail.accounts:${workspaceId}`, null);
    if (Array.isArray(scoped)) return scoped;
    const legacy = readLocalJson("ctgptm.mail.accounts", []);
    return Array.isArray(legacy) ? legacy : [];
  }

  function saveStoredAccounts(workspaceId, accounts) {
    try {
      localStorage.setItem(`ctgptm.mail.accounts:${workspaceId}`, JSON.stringify(accounts));
    } catch {
      // ignore quota failures
    }
  }

  function splitStoredAccounts(workspaceId) {
    const all = loadStoredAccounts(workspaceId);
    const microsoft = [];
    const temp = [];
    const generic = [];
    all.forEach((item) => {
      if (!item || typeof item !== "object") return;
      if (item.source === "temp") temp.push(item);
      else if (item.source === "generic") generic.push(item);
      else microsoft.push(item);
    });
    return { all, microsoft, temp, generic };
  }

  function loadRefreshResults(workspaceId) {
    const rows = readLocalJson(`ctgptm.mail.refreshResults:${workspaceId}`, []);
    return Array.isArray(rows) ? rows : [];
  }

  function applyRotatedCredentials(workspaceId, results) {
    if (!Array.isArray(results) || !results.length) return;
    const rotatedMap = new Map();
    results.forEach((res) => {
      if (res?.ok && res?.email && res?.rotated_refresh_token) {
        rotatedMap.set(String(res.email).toLowerCase(), String(res.rotated_refresh_token));
      }
    });
    if (!rotatedMap.size) return;
    const all = loadStoredAccounts(workspaceId);
    let changed = false;
    const next = all.map((acc) => {
      if (acc?.source === "microsoft" && rotatedMap.has(String(acc.email || "").toLowerCase())) {
        changed = true;
        return { ...acc, refresh_token: rotatedMap.get(String(acc.email).toLowerCase()) };
      }
      return acc;
    });
    if (changed) saveStoredAccounts(workspaceId, next);
  }

  async function readRequestBody(init) {
    if (!init || !init.body) return {};
    if (typeof init.body === "string") {
      try {
        return JSON.parse(init.body);
      } catch {
        return {};
      }
    }
    return {};
  }

  function parseQueryObject(urlObj) {
    const params = urlObj.searchParams;
    return {
      query: params.get("query") || "",
      sender: params.get("sender") || "",
      source: params.get("source") || "all",
      mail_type: params.get("mail_type") || "all",
      service: params.get("service") || "all",
      category: params.get("category") || "all",
      account: params.get("account") || "",
      accounts: params.getAll("accounts").filter(Boolean),
      limit: params.get("limit") || "80",
      offset: params.get("offset") || "0",
    };
  }

  async function handleCloudFetch(body, workspaceId) {
    const response = await nativeFetch("/client-api/fetch", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Workspace-Id": workspaceId,
      },
      body: JSON.stringify(body),
    });
    const text = await response.text();
    let data = {};
    try {
      data = text ? JSON.parse(text) : {};
    } catch {
      return new Response(text, { status: response.status, headers: response.headers });
    }
    if (response.ok && Array.isArray(data.messages) && data.messages.length && window.GAM?.localStore) {
      await window.GAM.localStore.mergeIncomingMessages(workspaceId, data.messages);
    }
    if (response.ok && Array.isArray(data.results)) {
      applyRotatedCredentials(workspaceId, data.results);
    }
    if (!response.ok && data?.error_code === "requires_local_engine") {
      notifyLocalEngineRequired(data.error_hint || data.error);
    }
    return jsonResponse(data, response.status);
  }

  async function runCloudBatchJob(jobId, payload, workspaceId) {
    const job = CLOUD_FETCH_JOBS.get(jobId);
    if (!job) return;

    const accounts = Array.isArray(payload.accounts) ? payload.accounts : [];
    const tempAddresses = Array.isArray(payload.temp_addresses) ? payload.temp_addresses : [];
    const genericAccounts = Array.isArray(payload.generic_accounts) ? payload.generic_accounts : [];
    const targets = [
      ...accounts.map((item) => ({ kind: "accounts", item })),
      ...tempAddresses.map((item) => ({ kind: "temp_addresses", item })),
      ...genericAccounts.map((item) => ({ kind: "generic_accounts", item })),
    ];
    job.total = targets.length;

    const allResults = [];
    const allMessages = [];
    const allErrors = [];
    const batchSize = 4;

    try {
      for (let i = 0; i < targets.length; i += batchSize) {
        const chunk = targets.slice(i, i + batchSize);
        const lastTarget = chunk[chunk.length - 1]?.item?.email || "";
        job.current_email = lastTarget;
        job.updated_at = new Date().toISOString();

        const chunkPayload = {
          source: payload.source || "all",
          provider: payload.provider || "auto",
          sender_filter: payload.sender_filter || "",
          limit: payload.limit || 20,
          accounts: chunk.filter((c) => c.kind === "accounts").map((c) => c.item),
          temp_addresses: chunk.filter((c) => c.kind === "temp_addresses").map((c) => c.item),
          generic_accounts: chunk.filter((c) => c.kind === "generic_accounts").map((c) => c.item),
        };
        const resp = await handleCloudFetch(chunkPayload, workspaceId);
        const data = await resp.json();
        if (!resp.ok) {
          throw new Error(data.error || "云端取信失败");
        }
        if (Array.isArray(data.results)) allResults.push(...data.results);
        if (Array.isArray(data.messages)) allMessages.push(...data.messages);
        if (Array.isArray(data.errors)) allErrors.push(...data.errors);
        job.processed = Math.min(targets.length, i + chunk.length);
        job.updated_at = new Date().toISOString();
      }

      const failedCount = allResults.filter((r) => !r.ok).length;
      const nowIso = new Date().toISOString();
      job.status = "success";
      job.current_email = "";
      job.finished_at = nowIso;
      job.updated_at = nowIso;
      job.result = {
        results: allResults,
        messages: allMessages,
        errors: allErrors,
        summary: {
          total: allResults.length,
          ok: allResults.length - failedCount,
          failed: failedCount,
          messages: allMessages.length,
        },
        types: window.GAM?.localStore?.MAIL_TYPE_LABELS || {},
      };
    } catch (error) {
      job.status = "failed";
      job.error = error?.message || "云端收信失败";
      job.finished_at = new Date().toISOString();
      job.updated_at = job.finished_at;
    }
  }

  async function handleCloudClientApi(urlObj, init) {
    const path = urlObj.pathname;
    const method = String(init?.method || "GET").toUpperCase();
    const workspaceId = getWorkspaceId(init);
    const store = window.GAM?.localStore;
    if (!store) {
      return nativeFetch(urlObj.pathname + urlObj.search, init);
    }

    if (path === "/client-api/messages" && method === "GET") {
      const messages = await store.loadMessages(workspaceId);
      return jsonResponse(store.queryMessages(messages, parseQueryObject(urlObj)));
    }

    if (path === "/client-api/messages/delete" && method === "POST") {
      const body = await readRequestBody(init);
      const [messages, ignored] = await Promise.all([store.loadMessages(workspaceId), store.loadIgnored(workspaceId)]);
      const res = store.deleteMessages(messages, ignored, body);
      await Promise.all([store.saveMessages(workspaceId, res.messages), store.saveIgnored(workspaceId, res.ignored)]);
      return jsonResponse(res.response);
    }

    if (path === "/client-api/mail-code") {
      const body = method === "POST" ? await readRequestBody(init) : Object.fromEntries(urlObj.searchParams.entries());
      const email = String(body.email || body.account || "").trim().toLowerCase();
      if (body.live || body.refresh || body.fetch_live) {
        const split = splitStoredAccounts(workspaceId);
        const matchMs = split.microsoft.filter((a) => String(a.email || "").toLowerCase() === email);
        const matchTemp = split.temp.filter((a) => String(a.email || "").toLowerCase() === email);
        const matchGeneric = split.generic.filter((a) => String(a.email || "").toLowerCase() === email);
        if (matchMs.length || matchTemp.length || matchGeneric.length) {
          await handleCloudFetch({
            source: body.source || "all",
            provider: body.provider || "auto",
            sender_filter: body.sender || body.sender_filter || "",
            limit: Number(body.limit || 20),
            accounts: matchMs,
            temp_addresses: matchTemp,
            generic_accounts: matchGeneric,
          }, workspaceId);
        }
      }
      const messages = await store.loadMessages(workspaceId);
      try {
        return jsonResponse(store.extractMailCode(messages, body, workspaceId));
      } catch (err) {
        return jsonResponse({ success: false, error: err.message, error_code: "mail_code_read_failed" }, 400);
      }
    }

    if (path === "/client-api/dashboard-stats" && method === "GET") {
      const messages = await store.loadMessages(workspaceId);
      const split = splitStoredAccounts(workspaceId);
      const stats = store.buildDashboardStats({
        accounts: split.microsoft,
        tempAddresses: split.temp,
        genericAccounts: split.generic,
        refreshResults: loadRefreshResults(workspaceId),
        messages,
        days: urlObj.searchParams.get("days") || 30,
        limit: urlObj.searchParams.get("limit") || 300,
        tzOffsetMinutes: urlObj.searchParams.get("tz_offset") || 480,
        appVersion: publicConfig.version,
        workspaceId,
      });
      return jsonResponse(stats);
    }

    if (path === "/client-api/accounts" && method === "GET") {
      return jsonResponse({ accounts: splitStoredAccounts(workspaceId).microsoft });
    }
    if (path === "/client-api/temp-addresses" && method === "GET") {
      return jsonResponse({ addresses: splitStoredAccounts(workspaceId).temp });
    }
    if (path === "/client-api/generic-accounts" && method === "GET") {
      return jsonResponse({ accounts: splitStoredAccounts(workspaceId).generic });
    }
    if (path === "/client-api/refresh-results" && method === "GET") {
      return jsonResponse({ results: loadRefreshResults(workspaceId) });
    }
    if (
      path === "/client-api/accounts/import-pickup"
      || path === "/client-api/temp-addresses/import"
      || path === "/client-api/generic-accounts/import"
      || path === "/client-api/accounts/delete"
    ) {
      return jsonResponse({ success: true, storage: "browser-local" });
    }

    if (path === "/client-api/fetch" && method === "POST") {
      const body = await readRequestBody(init);
      return handleCloudFetch(body, workspaceId);
    }

    if (path === "/client-api/fetch-start" && method === "POST") {
      const body = await readRequestBody(init);
      const jobId = `cfjob_${crypto.randomUUID().replace(/-/g, "").slice(0, 16)}`;
      const nowIso = new Date().toISOString();
      const total = (body.accounts?.length || 0) + (body.temp_addresses?.length || 0) + (body.generic_accounts?.length || 0);
      const job = {
        job_id: jobId,
        status: "running",
        workspace_id: workspaceId,
        created_at: nowIso,
        updated_at: nowIso,
        finished_at: "",
        total,
        processed: 0,
        current_email: "",
        result: null,
        error: "",
      };
      CLOUD_FETCH_JOBS.set(jobId, job);
      void runCloudBatchJob(jobId, body, workspaceId);
      return jsonResponse({ success: true, job });
    }

    if (path === "/client-api/fetch-status" && method === "GET") {
      const jobId = urlObj.searchParams.get("job_id") || "";
      const job = CLOUD_FETCH_JOBS.get(jobId);
      if (!job) {
        return jsonResponse({ success: false, error: "收信任务不存在或已过期" }, 400);
      }
      return jsonResponse({ success: true, job: { ...job } });
    }

    const resp = await nativeFetch(urlObj.pathname + urlObj.search, init);
    if (!resp.ok) {
      try {
        const cloned = resp.clone();
        const data = await cloned.json();
        if (data?.error_code === "requires_local_engine") {
          notifyLocalEngineRequired(data.error_hint || data.error);
        }
      } catch {
        // ignore non-json error bodies
      }
    }
    return resp;
  }

  window.fetch = async function patchedFetch(input, init) {
    const rawUrl = typeof input === "string" ? input : input?.url || "";
    let urlObj = null;
    try {
      urlObj = new URL(rawUrl, window.location.origin);
    } catch {
      return nativeFetch(input, init);
    }
    const isClientApi = urlObj.origin === window.location.origin && urlObj.pathname.startsWith("/client-api/");
    if (!isClientApi) {
      return nativeFetch(input, init);
    }

    const mode = getEngineMode();
    if (mode === "local") {
      if (hostEngine === "local") {
        return nativeFetch(input, init);
      }
      const targetUrl = `${getLocalEngineUrl()}${urlObj.pathname}${urlObj.search}`;
      try {
        return await nativeFetch(targetUrl, init);
      } catch {
        notifyLocalEngineRequired("本机便携服务未启动或无法连接，请先启动 exe 后重试，或切回服务器模式。");
        return jsonResponse({
          success: false,
          error: `无法连接本地服务 (${getLocalEngineUrl()})`,
          error_code: "local_engine_unreachable",
          error_hint: "请先双击运行本机便携版，或在设置中切换回服务器模式。",
        }, 503);
      }
    }

    return handleCloudClientApi(urlObj, init);
  };

  function notifyLocalEngineRequired(message) {
    const toast = document.querySelector("#toast");
    if (toast) {
      toast.textContent = message || "该操作需要本地部署（或连接本地服务），点击右上角切换或下载免安装便携版。";
      toast.classList.add("show");
      clearTimeout(toast._gamTimer);
      toast._gamTimer = setTimeout(() => toast.classList.remove("show"), 4500);
    }
    localHealthOk = false;
    renderEngineBadge();
  }

  async function probeLocalEngine(url = getLocalEngineUrl()) {
    try {
      const resp = await nativeFetch(`${url.replace(/\/+$/, "")}/healthz`, { cache: "no-store" });
      if (!resp.ok) {
        localHealthOk = false;
        return { ok: false, error: `HTTP ${resp.status}` };
      }
      const data = await resp.json();
      localHealthOk = Boolean(data?.ok);
      return { ok: localHealthOk, data };
    } catch (err) {
      localHealthOk = false;
      return { ok: false, error: err?.message || "连接失败" };
    } finally {
      renderEngineBadge();
    }
  }

  function updateThemeButton() {
    const btn = document.querySelector("#gamThemeToggleBtn");
    if (!btn) return;
    const isDark = document.documentElement.dataset.theme === "dark";
    btn.textContent = isDark ? "☀ 浅色" : "☾ 深色";
    btn.setAttribute("aria-pressed", String(isDark));
  }

  function renderEngineBadge() {
    const btn = document.querySelector("#gamEngineToggleBtn");
    if (!btn) return;
    const mode = getEngineMode();
    const deployMode = resolveDeployMode();
    const dot = btn.querySelector(".gam-engine-dot");
    const label = btn.querySelector(".gam-engine-label");
    if (deployMode === "cloudflare") {
      if (label) label.textContent = mode === "local" ? "已连本地" : "边缘静态模式";
      if (dot) {
        dot.classList.toggle("is-local", mode === "local" && localHealthOk !== false);
        dot.classList.toggle("is-error", mode === "local" && localHealthOk === false);
      }
      return;
    }
    if (label) label.textContent = deployMode === "server" ? "服务器部署" : "本地部署";
    if (dot) {
      dot.classList.toggle("is-local", true);
      dot.classList.toggle("is-error", false);
    }
  }

  function renderAnnouncement() {
    const text = String(publicConfig.announcement || "").trim();
    if (!text) return;
    try {
      if (localStorage.getItem(ANNOUNCEMENT_DISMISS_KEY) === text) return;
    } catch {
      // ignore
    }
    if (document.querySelector(".gam-announcement-bar")) return;
    const bar = document.createElement("div");
    bar.className = "gam-announcement-bar";
    bar.innerHTML = `<span></span><button type="button" class="ghost">知道了</button>`;
    bar.querySelector("span").textContent = text;
    bar.querySelector("button").addEventListener("click", () => {
      try {
        localStorage.setItem(ANNOUNCEMENT_DISMISS_KEY, text);
      } catch {
        // ignore
      }
      bar.remove();
    });
    document.body.prepend(bar);
  }

  function ensureEngineModal() {
    let backdrop = document.querySelector("#gamEngineBackdrop");
    if (backdrop) return backdrop;
    backdrop = document.createElement("div");
    backdrop.id = "gamEngineBackdrop";
    backdrop.className = "gam-engine-backdrop";
    backdrop.hidden = true;
    const downloadUrl = publicConfig.portable_download_url || DEFAULT_PORTABLE_URL;
    backdrop.innerHTML = `
      <section class="gam-engine-modal" role="dialog" aria-modal="true" aria-labelledby="gamEngineModalTitle">
        <div class="modal-head" style="margin-bottom:10px;display:flex;justify-content:space-between;align-items:center;">
          <div>
            <p class="eyebrow" style="margin:0;">Deployment Status</p>
            <h3 id="gamEngineModalTitle">部署状态与本地备份</h3>
          </div>
          <button type="button" id="gamCloseEngineModal" class="icon" aria-label="关闭">×</button>
        </div>
        <p>支持「本地部署」与「服务器部署」两种运行状态。账号与配置保存在浏览器工作区与服务端本地存储中。</p>
        <div class="gam-engine-grid">
          <button type="button" class="gam-engine-card" data-engine-choice="local">
            <strong>🖥 本地部署</strong>
            <span>Windows 便携版或本机 Python/Docker · 支持 127.0.0.1 代理与本机 CPA</span>
          </button>
          <button type="button" class="gam-engine-card" data-engine-choice="server">
            <strong>🌐 服务器部署</strong>
            <span>Docker Compose / Linux 服务端 · 多端浏览器访问，支持服务器出口代理</span>
          </button>
        </div>
        <div class="gam-engine-field">
          <input id="gamLocalEngineUrlInput" type="url" placeholder="http://127.0.0.1:8765">
          <button type="button" id="gamProbeLocalBtn">检测本地连接</button>
        </div>
        <div class="gam-engine-field">
          <input id="gamBackupPassphraseInput" type="password" autocomplete="off" placeholder="可选：备份加密口令（导出 AES-GCM / 导入加密备份用）">
        </div>
        <div id="gamEngineProbeStatus" class="gam-engine-status"></div>
        <div class="gam-engine-actions">
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <a class="gam-pill-btn" href="${downloadUrl}" target="_blank" rel="noreferrer">⬇ 下载 Windows 便携版</a>
            <button type="button" id="gamExportFullBackupBtn">导出全量备份</button>
            <label class="gam-pill-btn" style="cursor:pointer;">导入全量备份<input id="gamImportFullBackupInput" type="file" accept=".json,application/json" hidden></label>
            <a class="gam-pill-btn" href="/settings.html">⚙ 部署与设置</a>
          </div>
          <button type="button" id="gamSaveEngineModalBtn" class="primary">确定</button>
        </div>
      </section>
    `;
    document.body.appendChild(backdrop);

    const urlInput = backdrop.querySelector("#gamLocalEngineUrlInput");
    const statusEl = backdrop.querySelector("#gamEngineProbeStatus");
    const cards = backdrop.querySelectorAll("[data-engine-choice]");

    function syncCards() {
      const deployMode = resolveDeployMode();
      const activeChoice = deployMode === "cloudflare"
        ? (getEngineMode() === "local" ? "local" : "server")
        : deployMode;
      cards.forEach((card) => {
        card.classList.toggle("is-active", card.dataset.engineChoice === activeChoice);
      });
    }

    cards.forEach((card) => {
      card.addEventListener("click", () => {
        const choice = card.dataset.engineChoice;
        if (hostEngine === "cloudflare") {
          setEngineMode(choice === "local" ? "local" : "cloud");
          syncCards();
          return;
        }
        statusEl.textContent = choice === "server"
          ? "服务器部署可通过 docker compose up -d 或设置 MAIL_PICKUP_HOST=0.0.0.0 启动。"
          : "本地部署可运行 Windows 便携版或 python server.py（默认 127.0.0.1:8765）。";
      });
    });

    backdrop.querySelector("#gamCloseEngineModal").addEventListener("click", () => {
      backdrop.hidden = true;
    });
    backdrop.querySelector("#gamSaveEngineModalBtn").addEventListener("click", () => {
      setLocalEngineUrl(urlInput.value);
      backdrop.hidden = true;
      renderEngineBadge();
    });
    backdrop.addEventListener("click", (ev) => {
      if (ev.target === backdrop) backdrop.hidden = true;
    });

    backdrop.querySelector("#gamProbeLocalBtn").addEventListener("click", async () => {
      const target = setLocalEngineUrl(urlInput.value);
      statusEl.textContent = `正在检测 ${target}/healthz ...`;
      const probe = await probeLocalEngine(target);
      statusEl.textContent = probe.ok
        ? `已连接本地服务 v${probe.data?.version || ""}（${(probe.data?.capabilities || []).length} 项能力就绪）`
        : `连接失败（${probe.error}）。请确认已双击启动本机便携版。`;
    });

    backdrop.querySelector("#gamExportFullBackupBtn").addEventListener("click", async () => {
      const store = window.GAM?.localStore;
      if (!store) return;
      const wsId = getWorkspaceId();
      const rawBackup = await store.exportFullBackup(wsId);
      const pass = String(backdrop.querySelector("#gamBackupPassphraseInput")?.value || "").trim();
      const payload = pass ? await store.encryptBackupPayload(rawBackup, pass) : rawBackup;
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `gpt-account-manager-${pass ? "encrypted-" : ""}backup-${new Date().toISOString().slice(0, 10)}.json`;
      a.click();
      URL.revokeObjectURL(a.href);
      statusEl.textContent = pass
        ? "已导出 AES-256-GCM 加密备份（含浏览器账号与 IndexedDB 缓存）。"
        : "已导出完整备份（含浏览器账号与 IndexedDB 缓存）。";
    });

    backdrop.querySelector("#gamImportFullBackupInput").addEventListener("change", async (ev) => {
      const file = ev.target.files?.[0];
      if (!file || !window.GAM?.localStore) return;
      try {
        const parsed = JSON.parse(await file.text());
        let pass = String(backdrop.querySelector("#gamBackupPassphraseInput")?.value || "").trim();
        if (parsed?.format === "gam-encrypted-backup-v1" && !pass) {
          pass = String(window.prompt("检测到加密备份文件，请输入解密口令：") || "").trim();
        }
        await window.GAM.localStore.importFullBackup(getWorkspaceId(), parsed, pass);
        statusEl.textContent = "备份导入成功，正在刷新页面...";
        setTimeout(() => window.location.reload(), 600);
      } catch (err) {
        statusEl.textContent = `备份导入失败：${err?.message || "无效 JSON"}`;
      } finally {
        ev.target.value = "";
      }
    });

    backdrop._syncOpen = () => {
      urlInput.value = getLocalEngineUrl();
      syncCards();
      const deployMode = resolveDeployMode();
      statusEl.textContent = deployMode === "server"
        ? "当前运行状态：服务器部署。"
        : deployMode === "local"
          ? "当前运行状态：本地部署。"
          : "当前运行状态：边缘静态模式（可在下方连接本地服务）。";
      backdrop.hidden = false;
    };
    return backdrop;
  }

  function injectTopbarControls() {
    const nav = document.querySelector(".topnav");
    if (!nav) return;
    const beforeNode = nav.querySelector(".github-link") || null;

    if (!nav.dataset.gamTopLinksLoaded && Array.isArray(publicConfig.top_links)) {
      publicConfig.top_links
        .filter((item) => item && item.url && item.label)
        .forEach((item) => {
          const link = document.createElement("a");
          link.className = "runtime-top-link";
          link.href = item.url;
          link.target = "_blank";
          link.rel = "noreferrer";
          link.textContent = item.label;
          nav.insertBefore(link, beforeNode);
        });
      nav.dataset.gamTopLinksLoaded = "1";
    }

    if (!document.querySelector("#gamCommandBtn")) {
      const cmdBtn = document.createElement("button");
      cmdBtn.type = "button";
      cmdBtn.id = "gamCommandBtn";
      cmdBtn.className = "gam-cmd-trigger";
      cmdBtn.setAttribute("aria-label", "打开快捷命令面板 (Ctrl+K)");
      const isMac = typeof navigator !== "undefined" && /Mac|iPhone|iPad/i.test(navigator.platform || navigator.userAgent || "");
      cmdBtn.innerHTML = `<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="8"></circle><path d="m21 21-4.3-4.3"></path></svg><span>命令</span><kbd class="gam-cmd-kbd">${isMac ? "⌘K" : "Ctrl K"}</kbd>`;
      cmdBtn.addEventListener("click", () => {
        window.GAM?.ux?.openCommandPalette?.();
      });
      nav.insertBefore(cmdBtn, beforeNode);
    }

    if (!document.querySelector("#gamEngineToggleBtn")) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.id = "gamEngineToggleBtn";
      btn.className = "gam-pill-btn";
      btn.innerHTML = `<i class="gam-engine-dot"></i><span class="gam-engine-label">运行引擎</span>`;
      btn.addEventListener("click", () => {
        ensureEngineModal()._syncOpen();
      });
      nav.insertBefore(btn, beforeNode);
    }

    if (!document.querySelector("#gamThemeToggleBtn")) {
      const themeBtn = document.createElement("button");
      themeBtn.type = "button";
      themeBtn.id = "gamThemeToggleBtn";
      themeBtn.className = "gam-pill-btn";
      themeBtn.addEventListener("click", toggleTheme);
      nav.insertBefore(themeBtn, beforeNode);
    }

    updateThemeButton();
    renderEngineBadge();
  }

  async function bootstrap() {
    try {
      const resp = await nativeFetch("/public-config", { cache: "no-store" });
      if (resp.ok) {
        const data = await resp.json();
        publicConfig = { ...publicConfig, ...data };
        hostEngine = data.engine === "cloudflare" ? "cloudflare" : "local";
      }
    } catch {
      // keep defaults when offline or static preview
    }
    injectTopbarControls();
    renderAnnouncement();
  }

  window.GAM = window.GAM || {};
  window.GAM.engineRuntime = {
    getEngineMode,
    setEngineMode,
    getDeployMode: resolveDeployMode,
    getLocalEngineUrl,
    setLocalEngineUrl,
    probeLocalEngine,
    toggleTheme,
    updateThemeButton,
    getPublicConfig: () => ({ ...publicConfig }),
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => {
      injectTopbarControls();
      void bootstrap();
    }, { once: true });
  } else {
    injectTopbarControls();
    void bootstrap();
  }
}());
