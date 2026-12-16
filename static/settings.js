(function initSettingsPage() {
  const settingsApi = window.GAM?.userSettings;
  const runtime = window.GAM?.engineRuntime;
  const localStore = window.GAM?.localStore;
  const base = window.GAM?.base;

  if (!settingsApi) return;

  const toastEl = document.querySelector("#toast");
  function showToast(msg) {
    if (!toastEl) return;
    toastEl.textContent = msg;
    toastEl.classList.add("show");
    clearTimeout(toastEl._timer);
    toastEl._timer = setTimeout(() => toastEl.classList.remove("show"), 3200);
  }

  function workspaceId() {
    return base?.getWorkspaceId?.() || localStorage.getItem("ctgptm.workspaceId") || "public";
  }

  let draft = settingsApi.loadSettings();

  const els = {
    tabs: document.querySelectorAll("[data-settings-tab]"),
    panels: document.querySelectorAll("[data-settings-panel]"),
    theme: document.querySelector("#settingTheme"),
    palette: document.querySelector("#settingPalette"),
    paletteSwatches: document.querySelectorAll("#settingPaletteSwatches [data-palette]"),
    density: document.querySelector("#settingDensity"),
    fontScale: document.querySelector("#settingFontScale"),
    spotlight: document.querySelector("#settingSpotlight"),
    engineMode: document.querySelector("#settingEngineMode"),
    deployModeBadge: document.querySelector("#settingDeployModeBadge"),
    localEngineUrl: document.querySelector("#settingLocalEngineUrl"),
    probeEngineBtn: document.querySelector("#settingProbeEngineBtn"),
    engineStatus: document.querySelector("#settingEngineStatus"),
    portableLink: document.querySelector("#settingPortableLink"),
    icloudBase: document.querySelector("#settingIcloudBase"),
    icloudKey: document.querySelector("#settingIcloudKey"),
    icloudType: document.querySelector("#settingIcloudType"),
    icloudService: document.querySelector("#settingIcloudService"),
    provisionIcloudBtn: document.querySelector("#provisionIcloudBtn"),
    cfmailBase: document.querySelector("#settingCfmailBase"),
    cfmailSitePwd: document.querySelector("#settingCfmailSitePwd"),
    cfmailAdminPwd: document.querySelector("#settingCfmailAdminPwd"),
    provisionCfmailBtn: document.querySelector("#provisionCfmailBtn"),
    provisionResultBox: document.querySelector("#provisionResultBox"),
    poolFormName: document.querySelector("#poolFormName"),
    poolFormType: document.querySelector("#poolFormType"),
    poolFormEndpoint: document.querySelector("#poolFormEndpoint"),
    poolFormToken: document.querySelector("#poolFormToken"),
    poolFormHeaderName: document.querySelector("#poolFormHeaderName"),
    poolFormFormat: document.querySelector("#poolFormFormat"),
    addPoolTargetBtn: document.querySelector("#addPoolTargetBtn"),
    poolTargetList: document.querySelector("#poolTargetList"),
    poolTargetCount: document.querySelector("#poolTargetCount"),
    backupSummaryStats: document.querySelector("#backupSummaryStats"),
    backupPassphraseInput: document.querySelector("#backupPassphraseInput"),
    exportEncryptedBackupBtn: document.querySelector("#exportEncryptedBackupBtn"),
    importEncryptedBackupInput: document.querySelector("#importEncryptedBackupInput"),
    clearLocalMessagesBtn: document.querySelector("#clearLocalMessagesBtn"),
    backupActionFeedback: document.querySelector("#backupActionFeedback"),
    dirtyNote: document.querySelector("#settingsDirtyNote"),
    saveAllBtn: document.querySelector("#saveAllSettingsBtn"),
    resetBtn: document.querySelector("#resetSettingsBtn"),
  };

  function switchTab(name) {
    els.tabs.forEach((btn) => {
      if (btn.dataset.settingsTab === name) btn.setAttribute("aria-current", "page");
      else btn.removeAttribute("aria-current");
    });
    els.panels.forEach((panel) => {
      panel.hidden = panel.dataset.settingsPanel !== name;
    });
  }

  function syncPaletteSwatches(activePalette) {
    els.paletteSwatches?.forEach((btn) => {
      const matched = btn.dataset.palette === activePalette;
      btn.classList.toggle("active", matched);
      btn.setAttribute("aria-checked", matched ? "true" : "false");
    });
  }

  function syncFormFromDraft() {
    els.theme.value = draft.appearance.theme;
    els.palette.value = draft.appearance.palette;
    syncPaletteSwatches(draft.appearance.palette);
    els.density.value = draft.appearance.density;
    els.fontScale.value = String(draft.appearance.fontScale || 1);
    els.spotlight.checked = draft.appearance.spotlight !== false;

    const deployMode = runtime?.getDeployMode?.() || "local";
    if (els.deployModeBadge) {
      els.deployModeBadge.textContent = deployMode === "server"
        ? "服务器部署"
        : deployMode === "cloudflare"
          ? "边缘静态模式"
          : "本地部署";
    }
    if (els.engineMode) {
      els.engineMode.value = deployMode === "server" ? "server" : "local";
    }
    if (els.localEngineUrl) els.localEngineUrl.value = runtime?.getLocalEngineUrl?.() || "http://127.0.0.1:8765";

    els.icloudBase.value = draft.mailProviders.icloudApiBase || "";
    els.icloudKey.value = draft.mailProviders.icloudApiKey || "";
    els.icloudType.value = draft.mailProviders.icloudMailType || "icloud-code";
    els.icloudService.value = draft.mailProviders.icloudService || "openai";
    els.cfmailBase.value = draft.mailProviders.cfmailBaseUrl || "";
    els.cfmailSitePwd.value = draft.mailProviders.cfmailSitePassword || "";
    els.cfmailAdminPwd.value = draft.mailProviders.cfmailAdminPassword || "";

    renderPoolTargets();
  }

  function pullDraftFromForm() {
    const latest = settingsApi.loadSettings().appearance;
    draft.appearance = {
      ...latest,
      ...draft.appearance,
      theme: els.theme.value === "dark" ? "dark" : "light",
      palette: els.palette.value || "cobalt",
      density: els.density.value === "compact" ? "compact" : "default",
      fontScale: Number(els.fontScale.value || 1) || 1,
      spotlight: Boolean(els.spotlight.checked),
    };
    draft.mailProviders = {
      ...draft.mailProviders,
      icloudApiBase: els.icloudBase.value.trim().replace(/\/+$/, ""),
      icloudApiKey: els.icloudKey.value.trim(),
      icloudMailType: els.icloudType.value === "icloud" ? "icloud" : "icloud-code",
      icloudService: els.icloudService.value.trim() || "openai",
      cfmailBaseUrl: els.cfmailBase.value.trim().replace(/\/+$/, ""),
      cfmailSitePassword: els.cfmailSitePwd.value.trim(),
      cfmailAdminPassword: els.cfmailAdminPwd.value.trim(),
    };
  }

  function renderPoolTargets() {
    const list = draft.poolTargets || [];
    if (els.poolTargetCount) els.poolTargetCount.textContent = String(list.length);
    if (!els.poolTargetList) return;
    if (!list.length) {
      els.poolTargetList.innerHTML = `<div style="color:var(--lg-muted);font-size:13px;">还没有保存推送目标，上方填入后即可在「邮箱管理」「凭证刷新」弹窗中直接选择。</div>`;
      return;
    }
    els.poolTargetList.innerHTML = "";
    list.forEach((item, index) => {
      const card = document.createElement("div");
      card.style.cssText = "display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;padding:10px 12px;border-radius:14px;border:1px solid var(--lg-hairline);background:var(--lg-field-bg);";
      const info = document.createElement("div");
      info.innerHTML = `<strong></strong><div style="font-size:12px;color:var(--lg-muted);word-break:break-all;"></div>`;
      info.querySelector("strong").textContent = `${item.name} (${item.type.toUpperCase()})`;
      info.querySelector("div").textContent = `${item.endpoint} · 格式: ${item.payloadFormat}`;
      const actions = document.createElement("div");
      actions.style.cssText = "display:flex;gap:6px;";
      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "ghost danger";
      delBtn.textContent = "删除";
      delBtn.addEventListener("click", () => {
        draft.poolTargets.splice(index, 1);
        renderPoolTargets();
        markDirty();
      });
      actions.appendChild(delBtn);
      card.append(info, actions);
      els.poolTargetList.appendChild(card);
    });
  }

  function markDirty() {
    if (els.dirtyNote) els.dirtyNote.textContent = "有未保存修改（外观已实时预览）";
  }

  function saveCurrentDraft() {
    pullDraftFromForm();
    draft = settingsApi.saveSettings(draft);
    settingsApi.applyAppearanceToDocument(draft.appearance);
    settingsApi.syncLegacyScopedSettings(workspaceId(), draft);
    if (runtime) {
      runtime.setLocalEngineUrl?.(els.localEngineUrl?.value);
      if (runtime.getDeployMode?.() === "cloudflare") {
        runtime.setEngineMode?.(els.engineMode?.value === "local" ? "local" : "cloud");
      }
    }
    if (els.dirtyNote) els.dirtyNote.textContent = "✓ 所有设置已保存到当前浏览器。";
    showToast("设置已保存");
  }

  function appendAccountToBrowserWorkspace(accountObj) {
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
    const next = [record, ...existing.filter((item) => String(item?.id || "") !== id)];
    localStorage.setItem(scopedKey, JSON.stringify(next));
  }

  async function runProvision(provider) {
    pullDraftFromForm();
    const isIcloud = provider === "icloud";
    const payload = isIcloud
      ? {
          provider: "icloud",
          base_url: draft.mailProviders.icloudApiBase,
          api_key: draft.mailProviders.icloudApiKey,
          mail_type: draft.mailProviders.icloudMailType,
          service: draft.mailProviders.icloudService,
        }
      : {
          provider: "cfmail",
          base_url: draft.mailProviders.cfmailBaseUrl,
          site_password: draft.mailProviders.cfmailSitePassword,
          admin_password: draft.mailProviders.cfmailAdminPassword,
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
      if (!resp.ok || !data?.success || !data.account) {
        throw new Error(data?.error || `HTTP ${resp.status}`);
      }
      appendAccountToBrowserWorkspace(data.account);
      saveCurrentDraft();
      if (els.provisionResultBox) {
        els.provisionResultBox.hidden = false;
        els.provisionResultBox.innerHTML = `<strong>✓ 已生成并写入当前浏览器邮箱库</strong><br><code></code>`;
        els.provisionResultBox.querySelector("code").textContent = data.account.line || data.account.email;
      }
      try {
        await navigator.clipboard.writeText(data.account.line || data.account.email);
        showToast(`已生成 ${data.account.email} 并复制凭据`);
      } catch {
        showToast(`已生成 ${data.account.email}`);
      }
    } catch (err) {
      showToast(err?.message || "建址失败");
    } finally {
      btn.disabled = false;
      btn.textContent = oldText;
    }
  }

  async function refreshBackupStats() {
    const wsId = workspaceId();
    let accountCount = 0;
    try {
      const raw = JSON.parse(localStorage.getItem(`ctgptm.mail.accounts:${wsId}`) || "[]");
      accountCount = Array.isArray(raw) ? raw.length : 0;
    } catch {
      accountCount = 0;
    }
    const messages = localStore ? await localStore.loadMessages(wsId) : [];
    if (els.backupSummaryStats) {
      els.backupSummaryStats.textContent = `当前工作空间（${wsId}）本地共有 ${accountCount} 个邮箱凭据、${messages.length} 封 IndexedDB 缓存邮件。`;
    }
  }

  els.tabs.forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.settingsTab));
  });

  function applyAndPersistAppearance() {
    pullDraftFromForm();
    syncPaletteSwatches(draft.appearance.palette);
    settingsApi.applyAppearanceToDocument(draft.appearance);
    const persisted = settingsApi.loadSettings();
    persisted.appearance = { ...draft.appearance };
    settingsApi.saveSettings(persisted);
    runtime?.updateThemeButton?.();
    if (els.dirtyNote) els.dirtyNote.textContent = "✓ 外观偏好已即时保存并生效。";
  }

  [els.theme, els.palette, els.density, els.fontScale, els.spotlight].forEach((input) => {
    input?.addEventListener("change", applyAndPersistAppearance);
  });

  els.paletteSwatches?.forEach((btn) => {
    btn.addEventListener("click", () => {
      const nextPalette = btn.dataset.palette || "cobalt";
      if (els.palette) els.palette.value = nextPalette;
      applyAndPersistAppearance();
    });
  });

  els.probeEngineBtn?.addEventListener("click", async () => {
    const target = runtime?.setLocalEngineUrl?.(els.localEngineUrl.value) || els.localEngineUrl.value;
    els.engineStatus.textContent = "正在探测...";
    const res = await runtime?.probeLocalEngine?.(target);
    els.engineStatus.textContent = res?.ok
      ? `✓ 连接成功 v${res.data?.version || ""}（${(res.data?.capabilities || []).length} 项能力）`
      : `× 连接失败：${res?.error || "未启动"}`;
  });

  els.provisionIcloudBtn?.addEventListener("click", () => runProvision("icloud"));
  els.provisionCfmailBtn?.addEventListener("click", () => runProvision("cfmail"));

  els.poolFormType?.addEventListener("change", () => {
    const val = els.poolFormType.value;
    if (els.poolFormFormat) {
      els.poolFormFormat.value = val === "cpa" ? "cpa" : val === "sub2api" ? "sub2api" : "json-items";
    }
  });

  els.addPoolTargetBtn?.addEventListener("click", () => {
    const endpoint = els.poolFormEndpoint.value.trim().replace(/\/+$/, "");
    if (!endpoint) {
      showToast("请填写目标池 URL");
      return;
    }
    const target = settingsApi.normalizeTarget({
      name: els.poolFormName.value.trim() || els.poolFormType.options[els.poolFormType.selectedIndex]?.text || "目标池",
      type: els.poolFormType.value,
      endpoint,
      token: els.poolFormToken.value.trim(),
      headerName: els.poolFormHeaderName.value.trim() || "Authorization",
      payloadFormat: els.poolFormFormat.value,
    }, (draft.poolTargets || []).length);
    draft.poolTargets = [...(draft.poolTargets || []), target];
    els.poolFormName.value = "";
    els.poolFormEndpoint.value = "";
    els.poolFormToken.value = "";
    renderPoolTargets();
    saveCurrentDraft();
  });

  els.exportEncryptedBackupBtn?.addEventListener("click", async () => {
    if (!localStore) return;
    const raw = await localStore.exportFullBackup(workspaceId());
    raw.settings_v2 = settingsApi.loadSettings();
    const pass = els.backupPassphraseInput.value.trim();
    const out = pass ? await localStore.encryptBackupPayload(raw, pass) : raw;
    const blob = new Blob([JSON.stringify(out, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `gpt-account-manager-${pass ? "encrypted-" : ""}backup-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(a.href);
    els.backupActionFeedback.textContent = pass ? "✓ 已导出 AES-256-GCM 加密备份文件。" : "✓ 已导出明文 JSON 备份文件。";
  });

  els.importEncryptedBackupInput?.addEventListener("change", async (ev) => {
    const file = ev.target.files?.[0];
    if (!file || !localStore) return;
    try {
      const parsed = JSON.parse(await file.text());
      let pass = els.backupPassphraseInput.value.trim();
      if (parsed?.format === "gam-encrypted-backup-v1" && !pass) {
        pass = String(window.prompt("检测到加密备份文件，请输入解密口令：") || "").trim();
      }
      const decrypted = parsed?.format === "gam-encrypted-backup-v1"
        ? await localStore.decryptBackupPayload(parsed, pass)
        : parsed;
      await localStore.importFullBackup(workspaceId(), decrypted, pass);
      if (decrypted?.settings_v2) {
        draft = settingsApi.saveSettings(decrypted.settings_v2);
        settingsApi.applyAppearanceToDocument(draft.appearance);
        syncFormFromDraft();
      }
      els.backupActionFeedback.textContent = "✓ 备份导入成功，正在刷新...";
      await refreshBackupStats();
    } catch (err) {
      els.backupActionFeedback.textContent = `× 导入失败：${err?.message || "无效文件"}`;
    } finally {
      ev.target.value = "";
    }
  });

  els.clearLocalMessagesBtn?.addEventListener("click", async () => {
    if (!localStore) return;
    await localStore.saveMessages(workspaceId(), []);
    els.backupActionFeedback.textContent = "✓ 已清空当前工作空间的 IndexedDB 邮件缓存。";
    await refreshBackupStats();
  });

  els.saveAllBtn?.addEventListener("click", saveCurrentDraft);
  els.resetBtn?.addEventListener("click", () => {
    draft = settingsApi.saveSettings(settingsApi.createDefaultSettings());
    settingsApi.applyAppearanceToDocument(draft.appearance);
    syncFormFromDraft();
    showToast("已恢复默认设置");
  });

  syncFormFromDraft();
  void refreshBackupStats();
}());
