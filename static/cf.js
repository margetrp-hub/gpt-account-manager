(() => {
  const settingsApi = window.GAM?.userSettings;
  const baseApi = window.GAM?.base;

  const state = {
    accounts: [],
    selectedId: "",
    overviews: new Map(),
    dnsRecords: [],
    activeTab: "workers",
    varsScriptName: "",
    varsBindings: [],
  };

  const els = {
    totalAccounts: document.querySelector("#cfTotalAccounts"),
    verifiedAccounts: document.querySelector("#cfVerifiedAccounts"),
    totalWorkers: document.querySelector("#cfTotalWorkers"),
    totalZones: document.querySelector("#cfTotalZones"),
    accountList: document.querySelector("#cfAccountList"),
    form: document.querySelector("#cfAccountForm"),
    editId: document.querySelector("#cfEditId"),
    nameInput: document.querySelector("#cfNameInput"),
    tokenInput: document.querySelector("#cfTokenInput"),
    accountIdInput: document.querySelector("#cfAccountIdInput"),
    noteInput: document.querySelector("#cfNoteInput"),
    resetFormBtn: document.querySelector("#cfResetFormBtn"),
    verifyAllBtn: document.querySelector("#cfVerifyAllBtn"),
    openImportBtn: document.querySelector("#cfOpenImportBtn"),
    addNewBtn: document.querySelector("#cfAddNewBtn"),
    currentSummary: document.querySelector("#cfCurrentAccountSummary"),
    verifyCurrentBtn: document.querySelector("#cfVerifyCurrentBtn"),
    refreshOverviewBtn: document.querySelector("#cfRefreshOverviewBtn"),
    deleteCurrentBtn: document.querySelector("#cfDeleteCurrentBtn"),
    tabs: Array.from(document.querySelectorAll("[data-cf-tab]")),
    panels: Array.from(document.querySelectorAll("[data-cf-panel]")),
    subdomainLine: document.querySelector("#cfSubdomainLine"),
    customDomainsCount: document.querySelector("#cfCustomDomainsCount"),
    workersBody: document.querySelector("#cfWorkersBody"),
    zoneSelect: document.querySelector("#cfZoneSelect"),
    dnsSearch: document.querySelector("#cfDnsSearch"),
    loadDnsBtn: document.querySelector("#cfLoadDnsBtn"),
    newDnsBtn: document.querySelector("#cfNewDnsBtn"),
    dnsBody: document.querySelector("#cfDnsBody"),
    icloudBase: document.querySelector("#cfIcloudBase"),
    icloudKey: document.querySelector("#cfIcloudKey"),
    icloudType: document.querySelector("#cfIcloudType"),
    icloudService: document.querySelector("#cfIcloudService"),
    cfmailBase: document.querySelector("#cfCfmailBase"),
    cfmailSitePwd: document.querySelector("#cfCfmailSitePwd"),
    cfmailAdminPwd: document.querySelector("#cfCfmailAdminPwd"),
    saveMailProvidersBtn: document.querySelector("#cfSaveMailProvidersBtn"),
    provisionIcloudBtn: document.querySelector("#cfProvisionIcloudBtn"),
    provisionCfmailBtn: document.querySelector("#cfProvisionCfmailBtn"),
    provisionResult: document.querySelector("#cfProvisionResult"),
    importModal: document.querySelector("#cfImportModal"),
    importTextarea: document.querySelector("#cfImportTextarea"),
    closeImportBtn: document.querySelector("#cfCloseImportBtn"),
    cancelImportBtn: document.querySelector("#cfCancelImportBtn"),
    confirmImportBtn: document.querySelector("#cfConfirmImportBtn"),
    varsModal: document.querySelector("#cfVarsModal"),
    varsSub: document.querySelector("#cfVarsSub"),
    varsList: document.querySelector("#cfVarsList"),
    addVarRowBtn: document.querySelector("#cfAddVarRowBtn"),
    closeVarsBtn: document.querySelector("#cfCloseVarsBtn"),
    cancelVarsBtn: document.querySelector("#cfCancelVarsBtn"),
    saveVarsBtn: document.querySelector("#cfSaveVarsBtn"),
    dnsModal: document.querySelector("#cfDnsModal"),
    dnsModalTitle: document.querySelector("#cfDnsModalTitle"),
    dnsForm: document.querySelector("#cfDnsForm"),
    dnsEditId: document.querySelector("#cfDnsEditId"),
    dnsType: document.querySelector("#cfDnsType"),
    dnsName: document.querySelector("#cfDnsName"),
    dnsContent: document.querySelector("#cfDnsContent"),
    dnsProxied: document.querySelector("#cfDnsProxied"),
    closeDnsBtn: document.querySelector("#cfCloseDnsBtn"),
    cancelDnsBtn: document.querySelector("#cfCancelDnsBtn"),
    toast: document.querySelector("#toast"),
  };

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (ch) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    })[ch]);
  }

  function toast(text) {
    if (window.GAM?.ux?.showToast) {
      window.GAM.ux.showToast(text);
      return;
    }
    if (!els.toast) return;
    els.toast.textContent = text;
    els.toast.classList.add("show");
    clearTimeout(els.toast._timer);
    els.toast._timer = setTimeout(() => els.toast.classList.remove("show"), 2600);
  }

  function maskId(id) {
    const clean = String(id || "").trim();
    if (!clean) return "未识别 Account ID";
    if (clean.length <= 12) return clean;
    return `${clean.slice(0, 6)}...${clean.slice(-4)}`;
  }

  function loadAccountsFromSettings() {
    const settings = settingsApi?.loadSettings?.() || {};
    state.accounts = Array.isArray(settings.cfAccounts) ? settings.cfAccounts : [];
    if (!state.selectedId && state.accounts.length) {
      state.selectedId = state.accounts[0].id;
    } else if (state.selectedId && !state.accounts.some((a) => a.id === state.selectedId)) {
      state.selectedId = state.accounts[0]?.id || "";
    }
  }

  function persistAccounts() {
    if (!settingsApi) return;
    const settings = settingsApi.loadSettings();
    settings.cfAccounts = state.accounts.map((item, idx) => settingsApi.normalizeCfAccount(item, idx));
    settingsApi.saveSettings(settings);
    loadAccountsFromSettings();
  }

  function selectedAccount() {
    return state.accounts.find((a) => a.id === state.selectedId) || null;
  }

  async function callCfApi(body) {
    const res = await fetch("/client-api/cf/action", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data?.success) {
      throw new Error(data?.error_hint || data?.error || `HTTP ${res.status}`);
    }
    return data;
  }

  function renderSummary() {
    const verified = state.accounts.filter((a) => a.status === "active").length;
    const workersTotal = state.accounts.reduce((acc, a) => acc + (Number(a.workersCount) || 0), 0);
    const zonesTotal = state.accounts.reduce((acc, a) => acc + (Number(a.zonesCount) || 0), 0);
    els.totalAccounts.textContent = String(state.accounts.length);
    els.verifiedAccounts.textContent = String(verified);
    els.totalWorkers.textContent = String(workersTotal);
    els.totalZones.textContent = String(zonesTotal);
  }

  function renderAccountList() {
    if (!state.accounts.length) {
      els.accountList.innerHTML = `<div class="empty-cell">暂无 Cloudflare 账号，请添加或批量导入。</div>`;
      return;
    }
    els.accountList.innerHTML = state.accounts.map((acc) => {
      const isSelected = acc.id === state.selectedId;
      const badgeCls = acc.status === "active" ? "ok" : (acc.status === "error" ? "err" : "");
      const badgeLabel = acc.status === "active" ? "可用" : (acc.status === "error" ? "异常" : "待验证");
      return `
        <button type="button" class="cf-account-card ${isSelected ? "is-active" : ""}" data-select-cf="${escapeHtml(acc.id)}">
          <div class="cf-account-card-head">
            <strong>${escapeHtml(acc.name)}</strong>
            <span class="cf-badge ${badgeCls}">${badgeLabel}</span>
          </div>
          <div class="cf-account-card-meta">
            <span>${escapeHtml(maskId(acc.accountId))}</span>
            <span>Workers ${Number(acc.workersCount || 0)} · Zones ${Number(acc.zonesCount || 0)}</span>
          </div>
          ${acc.note ? `<div class="cf-account-card-meta"><span>${escapeHtml(acc.note)}</span></div>` : ""}
        </button>
      `;
    }).join("");
  }

  function fillForm(account) {
    if (!account) {
      els.editId.value = "";
      els.nameInput.value = "";
      els.tokenInput.value = "";
      els.accountIdInput.value = "";
      els.noteInput.value = "";
      return;
    }
    els.editId.value = account.id;
    els.nameInput.value = account.name || "";
    els.tokenInput.value = account.apiToken || "";
    els.accountIdInput.value = account.accountId || "";
    els.noteInput.value = account.note || "";
  }

  function renderDetail() {
    const acc = selectedAccount();
    els.verifyCurrentBtn.disabled = !acc;
    els.refreshOverviewBtn.disabled = !acc;
    els.deleteCurrentBtn.disabled = !acc;

    if (!acc) {
      els.currentSummary.textContent = "请在左侧选择或添加一个 Cloudflare 账号，点击「刷新资源」读取 Workers 与域名列表。";
      els.subdomainLine.textContent = "workers.dev 子域：-";
      els.customDomainsCount.textContent = "自定义域 0 个";
      els.workersBody.innerHTML = `<tr><td colspan="5">暂无选中账号。</td></tr>`;
      els.zoneSelect.innerHTML = `<option value="">请先选择并刷新 CF 账号</option>`;
      els.dnsBody.innerHTML = `<tr><td colspan="6">暂无选中账号。</td></tr>`;
      return;
    }

    els.currentSummary.textContent = `当前账号：${acc.name} · ${maskId(acc.accountId)}${acc.lastVerifiedAt ? ` · 最近更新 ${acc.lastVerifiedAt.slice(0, 16).replace("T", " ")}` : ""}`;
    const overview = state.overviews.get(acc.id);
    if (!overview) {
      els.subdomainLine.textContent = "workers.dev 子域：尚未拉取";
      els.customDomainsCount.textContent = "自定义域 -";
      els.workersBody.innerHTML = `<tr><td colspan="5">点击右上角「刷新资源」拉取本账号下的 Workers 与域名。</td></tr>`;
      els.zoneSelect.innerHTML = `<option value="">点击「刷新资源」加载域名</option>`;
      els.dnsBody.innerHTML = `<tr><td colspan="6">请先刷新账号详情以获取 Zones。</td></tr>`;
      return;
    }

    const workers = Array.isArray(overview.workers) ? overview.workers : [];
    const domains = Array.isArray(overview.domains) ? overview.domains : [];
    const zones = Array.isArray(overview.zones) ? overview.zones : [];
    els.subdomainLine.textContent = overview.subdomain
      ? `workers.dev 子域：${overview.subdomain}.workers.dev`
      : "workers.dev 子域：未开通或无权限读取";
    els.customDomainsCount.textContent = `自定义域 ${domains.length} 个 · Workers ${workers.length} 个`;

    if (!workers.length) {
      els.workersBody.innerHTML = `<tr><td colspan="5">当前账号下暂无 Workers 脚本。</td></tr>`;
    } else {
      const domainByService = new Map();
      domains.forEach((d) => {
        if (!d?.service || !d?.hostname) return;
        const list = domainByService.get(d.service) || [];
        list.push(d.hostname);
        domainByService.set(d.service, list);
      });
      els.workersBody.innerHTML = workers.map((w) => {
        const customHosts = domainByService.get(w.id) || [];
        const links = [
          w.workers_dev_url ? `<a href="${escapeHtml(w.workers_dev_url)}" target="_blank" rel="noreferrer">${escapeHtml(w.workers_dev_url)}</a>` : "",
          ...customHosts.map((h) => `<a href="https://${escapeHtml(h)}" target="_blank" rel="noreferrer">${escapeHtml(h)}</a>`),
        ].filter(Boolean).join("<br>");
        return `
          <tr>
            <td><strong>${escapeHtml(w.id)}</strong></td>
            <td>${links || "-"}</td>
            <td>${escapeHtml(w.usage_model || "bundled")}</td>
            <td>${escapeHtml((w.modified_on || w.created_on || "-").slice(0, 16).replace("T", " "))}</td>
            <td><button type="button" data-worker-vars="${escapeHtml(w.id)}">环境变量</button></td>
          </tr>
        `;
      }).join("");
    }

    const prevZoneId = els.zoneSelect.value;
    els.zoneSelect.innerHTML = zones.length
      ? zones.map((z) => `<option value="${escapeHtml(z.id)}">${escapeHtml(z.name)} (${escapeHtml(z.status)})</option>`).join("")
      : `<option value="">该账号下暂无 Zone 域名</option>`;
    if (prevZoneId && zones.some((z) => z.id === prevZoneId)) {
      els.zoneSelect.value = prevZoneId;
    }
    renderDnsTable();
  }

  function renderDnsTable() {
    const query = els.dnsSearch.value.trim().toLowerCase();
    const filtered = state.dnsRecords.filter((rec) => {
      if (!query) return true;
      return `${rec.type} ${rec.name} ${rec.content}`.toLowerCase().includes(query);
    });
    if (!filtered.length) {
      els.dnsBody.innerHTML = `<tr><td colspan="6">${state.dnsRecords.length ? "没有匹配的 DNS 记录。" : "选择 Zone 后点击「拉取 DNS 记录」。"}</td></tr>`;
      return;
    }
    els.dnsBody.innerHTML = filtered.map((rec) => `
      <tr>
        <td><span class="cf-badge">${escapeHtml(rec.type)}</span></td>
        <td><strong>${escapeHtml(rec.name)}</strong></td>
        <td style="max-width:260px;word-break:break-all;">${escapeHtml(rec.content)}</td>
        <td>${rec.proxied ? "已代理" : "仅 DNS"}</td>
        <td>${rec.ttl === 1 ? "自动" : escapeHtml(String(rec.ttl))}</td>
        <td>
          <div class="cf-row-actions">
            <button type="button" data-dns-edit="${escapeHtml(rec.id)}">编辑</button>
            <button type="button" class="ghost danger" data-dns-del="${escapeHtml(rec.id)}">删除</button>
          </div>
        </td>
      </tr>
    `).join("");
  }

  function renderAll() {
    renderSummary();
    renderAccountList();
    renderDetail();
  }

  async function verifyAccount(acc, { silent = false } = {}) {
    if (!acc?.apiToken) {
      if (!silent) toast("请先填写 API Token");
      return false;
    }
    try {
      const data = await callCfApi({
        action: "verify",
        api_token: acc.apiToken,
        account_id: acc.accountId,
      });
      acc.status = "active";
      if (!acc.accountId && data.default_account_id) {
        acc.accountId = data.default_account_id;
      }
      acc.lastVerifiedAt = new Date().toISOString();
      persistAccounts();
      renderAll();
      if (!silent) toast(`验证成功：${acc.name}`);
      return true;
    } catch (err) {
      acc.status = "error";
      acc.lastVerifiedAt = new Date().toISOString();
      persistAccounts();
      renderAll();
      if (!silent) toast(`验证失败：${err.message}`);
      return false;
    }
  }

  async function loadOverview(acc) {
    if (!acc) return;
    els.refreshOverviewBtn.disabled = true;
    els.refreshOverviewBtn.textContent = "加载中...";
    try {
      const data = await callCfApi({
        action: "overview",
        api_token: acc.apiToken,
        account_id: acc.accountId,
      });
      acc.status = "active";
      acc.accountId = data.account_id || acc.accountId;
      acc.workersCount = Number(data.summary?.workers_count || 0);
      acc.zonesCount = Number(data.summary?.zones_count || 0);
      acc.lastVerifiedAt = new Date().toISOString();
      state.overviews.set(acc.id, data);
      state.dnsRecords = [];
      persistAccounts();
      renderAll();
      toast(`已同步 ${acc.name}：Workers ${acc.workersCount}，Zones ${acc.zonesCount}`);
    } catch (err) {
      acc.status = "error";
      persistAccounts();
      renderAll();
      toast(`读取失败：${err.message}`);
    } finally {
      els.refreshOverviewBtn.disabled = false;
      els.refreshOverviewBtn.textContent = "刷新资源";
    }
  }

  async function loadDnsRecords() {
    const acc = selectedAccount();
    const zoneId = els.zoneSelect.value;
    if (!acc || !zoneId) {
      toast("请先选择有效的 Zone 域名");
      return;
    }
    els.loadDnsBtn.disabled = true;
    els.loadDnsBtn.textContent = "拉取中...";
    try {
      const data = await callCfApi({
        action: "list-dns",
        api_token: acc.apiToken,
        zone_id: zoneId,
      });
      state.dnsRecords = Array.isArray(data.records) ? data.records : [];
      renderDnsTable();
      toast(`已拉取 ${state.dnsRecords.length} 条 DNS 记录`);
    } catch (err) {
      toast(`拉取 DNS 失败：${err.message}`);
    } finally {
      els.loadDnsBtn.disabled = false;
      els.loadDnsBtn.textContent = "拉取 DNS 记录";
    }
  }

  function renderVarsRows(bindings) {
    const plain = bindings.filter((b) => !b.masked && b.type === "plain_text");
    const masked = bindings.filter((b) => b.masked);
    const rowsHtml = plain.map((b, idx) => `
      <div class="cf-var-row" data-var-row>
        <input data-var-name placeholder="变量名" value="${escapeHtml(b.name)}">
        <input data-var-text placeholder="变量值" value="${escapeHtml(b.text)}">
        <button type="button" class="ghost danger" data-remove-var="${idx}">删除</button>
      </div>
    `).join("");
    const secretsHtml = masked.length
      ? `<p class="modal-hint" style="margin:6px 0 0;">保留中的 Secret / 绑定：${escapeHtml(masked.map((m) => `${m.name}(${m.type})`).join("、"))}</p>`
      : "";
    els.varsList.innerHTML = (rowsHtml || `<p class="modal-hint">暂无明文环境变量，点击下方新增。</p>`) + secretsHtml;
  }

  async function openWorkerVarsModal(scriptName) {
    const acc = selectedAccount();
    if (!acc || !scriptName) return;
    state.varsScriptName = scriptName;
    els.varsSub.textContent = `Worker：${scriptName}（仅编辑 plain_text 变量，Secrets 与资产绑定保持不变）`;
    els.varsList.innerHTML = `<p class="modal-hint">正在读取 Cloudflare 变量...</p>`;
    els.varsModal.hidden = false;
    try {
      const data = await callCfApi({
        action: "worker-settings",
        api_token: acc.apiToken,
        account_id: acc.accountId,
        script_name: scriptName,
      });
      state.varsBindings = Array.isArray(data.bindings) ? data.bindings : [];
      renderVarsRows(state.varsBindings);
    } catch (err) {
      els.varsList.innerHTML = `<p class="modal-hint">读取失败：${escapeHtml(err.message)}</p>`;
    }
  }

  function appendVarRow(name = "", text = "") {
    const row = document.createElement("div");
    row.className = "cf-var-row";
    row.setAttribute("data-var-row", "");
    row.innerHTML = `
      <input data-var-name placeholder="变量名" value="${escapeHtml(name)}">
      <input data-var-text placeholder="变量值" value="${escapeHtml(text)}">
      <button type="button" class="ghost danger" data-remove-var="new">删除</button>
    `;
    const hint = els.varsList.querySelector(".modal-hint");
    if (hint && !els.varsList.querySelector("[data-var-row]")) hint.remove();
    els.varsList.prepend(row);
  }

  async function saveWorkerVars() {
    const acc = selectedAccount();
    if (!acc || !state.varsScriptName) return;
    const vars = {};
    els.varsList.querySelectorAll("[data-var-row]").forEach((row) => {
      const k = row.querySelector("[data-var-name]")?.value.trim();
      const v = row.querySelector("[data-var-text]")?.value ?? "";
      if (k) vars[k] = v;
    });
    els.saveVarsBtn.disabled = true;
    els.saveVarsBtn.textContent = "保存中...";
    try {
      await callCfApi({
        action: "update-worker-vars",
        api_token: acc.apiToken,
        account_id: acc.accountId,
        script_name: state.varsScriptName,
        vars,
      });
      els.varsModal.hidden = true;
      toast(`已更新 ${state.varsScriptName} 环境变量`);
    } catch (err) {
      toast(`保存变量失败：${err.message}`);
    } finally {
      els.saveVarsBtn.disabled = false;
      els.saveVarsBtn.textContent = "保存变量到 Cloudflare";
    }
  }

  function openDnsModal(record = null) {
    if (!els.zoneSelect.value) {
      toast("请先选择域名 Zone");
      return;
    }
    els.dnsModalTitle.textContent = record ? "编辑 DNS 记录" : "新增 DNS 记录";
    els.dnsEditId.value = record?.id || "";
    els.dnsType.value = record?.type || "A";
    els.dnsName.value = record?.name || "";
    els.dnsContent.value = record?.content || "";
    els.dnsProxied.checked = Boolean(record?.proxied);
    els.dnsModal.hidden = false;
  }

  els.tabs.forEach((btn) => {
    btn.addEventListener("click", () => {
      const tab = btn.dataset.cfTab;
      state.activeTab = tab;
      els.tabs.forEach((b) => b.setAttribute("aria-selected", String(b === btn)));
      els.panels.forEach((p) => {
        p.hidden = p.dataset.cfPanel !== tab;
      });
    });
  });

  els.accountList.addEventListener("click", (event) => {
    const card = event.target.closest("[data-select-cf]");
    if (!card) return;
    state.selectedId = card.dataset.selectCf || "";
    state.dnsRecords = [];
    fillForm(selectedAccount());
    renderAll();
  });

  els.form.addEventListener("submit", (event) => {
    event.preventDefault();
    const name = els.nameInput.value.trim();
    const apiToken = els.tokenInput.value.trim();
    const accountId = els.accountIdInput.value.trim();
    const note = els.noteInput.value.trim();
    if (!name || !apiToken) {
      toast("请填写账号别名和 API Token");
      return;
    }
    const editId = els.editId.value.trim();
    const existing = state.accounts.find((a) => a.id === editId);
    if (existing) {
      existing.name = name;
      existing.apiToken = apiToken;
      existing.accountId = accountId;
      existing.note = note;
      state.selectedId = existing.id;
    } else {
      const created = settingsApi.normalizeCfAccount({
        id: `cf_${Date.now()}_${Math.random().toString(16).slice(2, 6)}`,
        name,
        apiToken,
        accountId,
        note,
      }, state.accounts.length);
      state.accounts.push(created);
      state.selectedId = created.id;
    }
    persistAccounts();
    fillForm(selectedAccount());
    renderAll();
    toast("已保存 Cloudflare 账号");
  });

  els.resetFormBtn.addEventListener("click", () => fillForm(null));
  els.addNewBtn.addEventListener("click", () => {
    fillForm(null);
    els.nameInput.focus();
  });

  els.verifyCurrentBtn.addEventListener("click", () => verifyAccount(selectedAccount()));
  els.refreshOverviewBtn.addEventListener("click", () => loadOverview(selectedAccount()));
  els.deleteCurrentBtn.addEventListener("click", () => {
    const acc = selectedAccount();
    if (!acc || !confirm(`确定删除本地保存的 CF 账号「${acc.name}」吗？`)) return;
    state.accounts = state.accounts.filter((a) => a.id !== acc.id);
    state.overviews.delete(acc.id);
    state.selectedId = state.accounts[0]?.id || "";
    persistAccounts();
    fillForm(selectedAccount());
    renderAll();
    toast("已移除账号");
  });

  els.verifyAllBtn.addEventListener("click", async () => {
    if (!state.accounts.length) {
      toast("暂无可验证账号");
      return;
    }
    els.verifyAllBtn.disabled = true;
    els.verifyAllBtn.textContent = "验证中...";
    let okCount = 0;
    for (const acc of state.accounts) {
      if (await verifyAccount(acc, { silent: true })) okCount += 1;
    }
    els.verifyAllBtn.disabled = false;
    els.verifyAllBtn.textContent = "全部验证";
    toast(`全部验证完成：可用 ${okCount} / ${state.accounts.length}`);
  });

  els.openImportBtn.addEventListener("click", () => {
    els.importTextarea.value = "";
    els.importModal.hidden = false;
  });
  [els.closeImportBtn, els.cancelImportBtn].forEach((btn) => btn.addEventListener("click", () => {
    els.importModal.hidden = true;
  }));
  els.confirmImportBtn.addEventListener("click", () => {
    const lines = els.importTextarea.value.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
    if (!lines.length) {
      toast("请粘贴要导入的账号行");
      return;
    }
    let added = 0;
    lines.forEach((line, idx) => {
      const parts = line.split("----").map((p) => p.trim());
      if (parts.length < 2 || !parts[1]) return;
      state.accounts.push(settingsApi.normalizeCfAccount({
        name: parts[0],
        apiToken: parts[1],
        accountId: parts[2] || "",
        note: parts[3] || "",
      }, state.accounts.length + idx));
      added += 1;
    });
    if (!added) {
      toast("未识别到有效行（格式：别名----API_TOKEN）");
      return;
    }
    if (!state.selectedId && state.accounts.length) state.selectedId = state.accounts[0].id;
    persistAccounts();
    fillForm(selectedAccount());
    renderAll();
    els.importModal.hidden = true;
    toast(`已导入 ${added} 个 Cloudflare 账号`);
  });

  els.workersBody.addEventListener("click", (event) => {
    const btn = event.target.closest("[data-worker-vars]");
    if (btn) openWorkerVarsModal(btn.dataset.workerVars);
  });

  [els.closeVarsBtn, els.cancelVarsBtn].forEach((btn) => btn.addEventListener("click", () => {
    els.varsModal.hidden = true;
  }));
  els.varsList.addEventListener("click", (event) => {
    const btn = event.target.closest("[data-remove-var]");
    if (btn) btn.closest("[data-var-row]")?.remove();
  });
  els.addVarRowBtn.addEventListener("click", () => appendVarRow());
  els.saveVarsBtn.addEventListener("click", saveWorkerVars);

  els.loadDnsBtn.addEventListener("click", loadDnsRecords);
  els.dnsSearch.addEventListener("input", renderDnsTable);
  els.newDnsBtn.addEventListener("click", () => openDnsModal(null));
  [els.closeDnsBtn, els.cancelDnsBtn].forEach((btn) => btn.addEventListener("click", () => {
    els.dnsModal.hidden = true;
  }));

  els.dnsBody.addEventListener("click", async (event) => {
    const editBtn = event.target.closest("[data-dns-edit]");
    if (editBtn) {
      const rec = state.dnsRecords.find((r) => r.id === editBtn.dataset.dnsEdit);
      if (rec) openDnsModal(rec);
      return;
    }
    const delBtn = event.target.closest("[data-dns-del]");
    if (delBtn) {
      const acc = selectedAccount();
      const zoneId = els.zoneSelect.value;
      const recId = delBtn.dataset.dnsDel;
      if (!acc || !zoneId || !recId || !confirm("确定删除该条 DNS 记录吗？")) return;
      try {
        await callCfApi({ action: "delete-dns", api_token: acc.apiToken, zone_id: zoneId, record_id: recId });
        state.dnsRecords = state.dnsRecords.filter((r) => r.id !== recId);
        renderDnsTable();
        toast("DNS 记录已删除");
      } catch (err) {
        toast(`删除失败：${err.message}`);
      }
    }
  });

  els.dnsForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const acc = selectedAccount();
    const zoneId = els.zoneSelect.value;
    if (!acc || !zoneId) return;
    try {
      await callCfApi({
        action: "upsert-dns",
        api_token: acc.apiToken,
        zone_id: zoneId,
        record: {
          id: els.dnsEditId.value.trim(),
          type: els.dnsType.value,
          name: els.dnsName.value.trim(),
          content: els.dnsContent.value.trim(),
          proxied: els.dnsProxied.checked,
        },
      });
      els.dnsModal.hidden = true;
      toast("DNS 记录已保存");
      await loadDnsRecords();
    } catch (err) {
      toast(`保存 DNS 失败：${err.message}`);
    }
  });

  function workspaceId() {
    return baseApi?.getWorkspaceId?.() || localStorage.getItem("ctgptm.workspaceId") || "public";
  }

  function loadMailProviderForm() {
    if (!settingsApi || !els.icloudBase) return;
    const mp = settingsApi.loadSettings().mailProviders || {};
    els.icloudBase.value = mp.icloudApiBase || "";
    els.icloudKey.value = mp.icloudApiKey || "";
    els.icloudType.value = mp.icloudMailType === "icloud" ? "icloud" : "icloud-code";
    els.icloudService.value = mp.icloudService || "openai";
    els.cfmailBase.value = mp.cfmailBaseUrl || "";
    els.cfmailSitePwd.value = mp.cfmailSitePassword || "";
    els.cfmailAdminPwd.value = mp.cfmailAdminPassword || "";
  }

  function saveMailProviderForm({ silent = false } = {}) {
    if (!settingsApi || !els.icloudBase) return {};
    const cur = settingsApi.loadSettings();
    cur.mailProviders = {
      ...cur.mailProviders,
      icloudApiBase: els.icloudBase.value.trim().replace(/\/+$/, ""),
      icloudApiKey: els.icloudKey.value.trim(),
      icloudMailType: els.icloudType.value === "icloud" ? "icloud" : "icloud-code",
      icloudService: els.icloudService.value.trim() || "openai",
      cfmailBaseUrl: els.cfmailBase.value.trim().replace(/\/+$/, ""),
      cfmailSitePassword: els.cfmailSitePwd.value.trim(),
      cfmailAdminPassword: els.cfmailAdminPwd.value.trim(),
    };
    const saved = settingsApi.saveSettings(cur);
    settingsApi.syncLegacyScopedSettings?.(workspaceId(), saved);
    if (!silent) toast("临时邮箱建址配置已保存");
    return saved.mailProviders;
  }

  function appendProvisionedMailbox(accountObj) {
    const wsId = workspaceId();
    const scopedKey = `ctgptm.mail.accounts:${wsId}`;
    let existing = [];
    try {
      existing = JSON.parse(localStorage.getItem(scopedKey) || "[]");
      if (!Array.isArray(existing)) existing = [];
    } catch {
      existing = [];
    }
    const id = `${accountObj.source || "generic"}:${String(accountObj.email || "").toLowerCase()}`;
    const record = {
      id,
      source: accountObj.source || "generic",
      email: accountObj.email,
      password: accountObj.password || "",
      jwt: accountObj.jwt || "",
      base_url: accountObj.base_url || "",
      site_password: accountObj.site_password || "",
      mode: accountObj.mode || "",
      imap_host: accountObj.imap_host || "",
      category: accountObj.category || "新建邮箱",
      last_status: "idle",
      updated_at: new Date().toISOString(),
    };
    localStorage.setItem(scopedKey, JSON.stringify([record, ...existing.filter((item) => String(item?.id || "") !== id)]));
  }

  async function runProvision(provider) {
    const mp = saveMailProviderForm({ silent: true });
    const isIcloud = provider === "icloud";
    const payload = isIcloud
      ? {
          provider: "icloud",
          base_url: mp.icloudApiBase,
          api_key: mp.icloudApiKey,
          mail_type: mp.icloudMailType,
          service: mp.icloudService,
        }
      : {
          provider: "cfmail",
          base_url: mp.cfmailBaseUrl,
          site_password: mp.cfmailSitePwd !== undefined ? mp.cfmailSitePwd : mp.cfmailSitePassword,
          admin_password: mp.cfmailAdminPassword,
        };
    const btn = isIcloud ? els.provisionIcloudBtn : els.provisionCfmailBtn;
    const oldText = btn.textContent;
    btn.disabled = true;
    btn.textContent = "生成中...";
    try {
      const resp = await fetch("/client-api/mail/provision", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Workspace-Id": workspaceId() },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (!resp.ok || !data?.success || !data?.account) {
        throw new Error(data?.error_hint || data?.error || `HTTP ${resp.status}`);
      }
      appendProvisionedMailbox(data.account);
      if (els.provisionResult) {
        els.provisionResult.hidden = false;
        els.provisionResult.innerHTML = `<strong>✓ 已生成并加入当前工作区邮箱库</strong><br><code></code>`;
        els.provisionResult.querySelector("code").textContent = data.account.line || data.account.email;
      }
      try {
        await navigator.clipboard.writeText(data.account.line || data.account.email);
        toast(`已生成 ${data.account.email} 并复制凭据`);
      } catch {
        toast(`已生成 ${data.account.email}`);
      }
    } catch (err) {
      toast(err?.message || "建址失败");
    } finally {
      btn.disabled = false;
      btn.textContent = oldText;
    }
  }

  els.saveMailProvidersBtn?.addEventListener("click", () => saveMailProviderForm());
  els.provisionIcloudBtn?.addEventListener("click", () => runProvision("icloud"));
  els.provisionCfmailBtn?.addEventListener("click", () => runProvision("cfmail"));

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      els.importModal.hidden = true;
      els.varsModal.hidden = true;
      els.dnsModal.hidden = true;
    }
  });

  loadAccountsFromSettings();
  loadMailProviderForm();
  fillForm(selectedAccount());
  renderAll();
})();
