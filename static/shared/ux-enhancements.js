(function initUxEnhancements() {
  const PRESET_CHIPS = [
    {
      id: "outlook",
      label: "Outlook 四段",
      service: "microsoft",
      guide: "标准四段格式：email----password----client_id----refresh_token（可选 ----分组）。云端模式优先走 Graph，若提示缺权限请点右上角切本机引擎走 IMAP。",
      sample: "user@outlook.com----password----9e5f94bc-e8a4-4e73-b8be-63364c29d753----M.C5...----默认分组",
    },
    {
      id: "cfmail",
      label: "CFMail 临时邮箱",
      service: "temp",
      guide: "Cloudflare Temp Email 格式：邮箱----JWT（可选 ----Worker地址----站点密钥----分组）。也可去「⚙ 设置 → 邮箱接入」一键生成新地址。",
      sample: "temp1@example.com----JWT_TOKEN----https://temp.example.com----默认分组",
    },
    {
      id: "icloud-share",
      label: "iCloud 分享链接",
      service: "generic",
      guide: "直接粘贴分享取信链接，无需密码：email----https://mail-api.example/api/share/TOKEN（自动识别为 icloud-api）。",
      sample: "apple1@icloud.com----https://mail-api.example/api/share/TOKEN----icloud-api----iCloud组",
    },
    {
      id: "icloud-api",
      label: "iCloud API + Key",
      service: "generic",
      guide: "使用 iCloud 接码 API：email----API_KEY----https://mail-api.example----icloud-api（或在设置页填入 Key 直接一键生成邮箱）。",
      sample: "apple2@icloud.com----YOUR_API_KEY----https://mail-api.example----icloud-api----iCloud组",
    },
    {
      id: "external-api",
      label: "外部接码 API",
      service: "generic",
      guide: "任意第三方接码 HTTP/JSON 接口：支持 {email} / {token} / {username} 占位符，自动提取返回 JSON 的 code / otp 字段。",
      sample: "user@example.com----https://api.example.com/mail?email={email}&token={token}----external-api----外部组",
    },
    {
      id: "gmail",
      label: "Gmail (应用密码)",
      service: "generic",
      guide: "需先在 Google 账号开启两步验证并创建 16 位「应用专用密码」；收取邮件需切换右上角「本机便携引擎」走 IMAP。",
      sample: "you@gmail.com----abcd efgh ijkl mnop----imap.gmail.com----993----imap----Gmail",
    },
    {
      id: "qq",
      label: "QQ 邮箱 (授权码)",
      service: "generic",
      guide: "请在 QQ 邮箱网页版「设置 → 账号 → 开启 IMAP/SMTP」生成 16 位授权码（非 QQ 登录密码），并配合本机便携引擎收取。",
      sample: "you@qq.com----16位邮箱授权码----imap.qq.com----993----imap----QQ邮箱",
    },
    {
      id: "163",
      label: "163 邮箱 (授权码)",
      service: "generic",
      guide: "请在 163 邮箱「设置 → POP3/SMTP/IMAP」开启 IMAP 并使用客户端授权密码，配合本机便携引擎收取。",
      sample: "you@163.com----客户端授权密码----imap.163.com----993----imap----163邮箱",
    },
  ];

  function setupPointerSpotlight() {
    let activeCard = null;
    let frameId = 0;
    let lastX = 0;
    let lastY = 0;
    const selector = ".panel, .card, .gam-quick-otp-card, .gam-onboarding-card, .gam-settings-card";

    document.addEventListener("pointermove", (ev) => {
      if (document.documentElement.dataset.uiSpotlight === "off") return;
      const card = ev.target?.closest?.(selector);
      if (!card) return;
      activeCard = card;
      lastX = ev.clientX;
      lastY = ev.clientY;
      if (frameId) return;
      frameId = requestAnimationFrame(() => {
        frameId = 0;
        if (!activeCard) return;
        const rect = activeCard.getBoundingClientRect();
        activeCard.style.setProperty("--ui-spot-x", `${Math.round(lastX - rect.left)}px`);
        activeCard.style.setProperty("--ui-spot-y", `${Math.round(lastY - rect.top)}px`);
      });
    }, { passive: true });
  }

  function setupEscModalDismiss() {
    document.addEventListener("keydown", (ev) => {
      if (ev.key !== "Escape") return;
      const visiblePool = document.querySelector("#gamPoolPushBackdrop:not([hidden])");
      if (visiblePool) {
        visiblePool.hidden = true;
        return;
      }
      const visibleEngine = document.querySelector("#gamEngineBackdrop:not([hidden])");
      if (visibleEngine) {
        visibleEngine.hidden = true;
        return;
      }
      const openBackdrop = document.querySelector(".modal-backdrop:not([hidden])");
      if (openBackdrop) {
        const closeBtn = openBackdrop.querySelector("#closeImportModal, #closeGroupModal, #closeMailboxImport, .icon, [data-close]");
        if (closeBtn) closeBtn.click();
        else openBackdrop.hidden = true;
      }
    });
  }

  function enhanceImportModal() {
    const configs = [
      {
        select: "#importServiceSelect",
        textarea: "#importText",
        hostAnchor: "#importServiceSelect",
      },
      {
        select: "#mailboxImportSource",
        textarea: "#mailboxImportText",
        hostAnchor: "#mailboxImportSource",
      },
    ];

    configs.forEach(({ select: selectSel, textarea: textSel, hostAnchor }) => {
      const selectEl = document.querySelector(selectSel);
      const textEl = document.querySelector(textSel);
      const anchorEl = document.querySelector(hostAnchor);
      if (!selectEl || !textEl || !anchorEl) return;
      const fieldParent = anchorEl.closest("label") || anchorEl.parentElement;
      if (!fieldParent || fieldParent.dataset.gamPresetsInjected) return;
      fieldParent.dataset.gamPresetsInjected = "1";

      const wrap = document.createElement("div");
      wrap.className = "gam-preset-box";
      const chips = document.createElement("div");
      chips.className = "gam-preset-chips";
      const guide = document.createElement("div");
      guide.className = "gam-preset-guide";
      guide.textContent = "点上方任意邮箱预设按钮，即可自动填好格式示例并切换导入类型。支持单条 / 批量粘贴。";

      const quickGen = document.createElement("div");
      quickGen.className = "gam-preset-quickgen";
      quickGen.innerHTML = `<span>还没有测试邮箱？可先在设置页配好接口一键生成</span><a class="gam-pill-btn" href="/settings.html">⚙ 打开建址与设置</a>`;

      PRESET_CHIPS.forEach((preset) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "gam-preset-chip";
        btn.textContent = preset.label;
        btn.addEventListener("click", () => {
          chips.querySelectorAll(".gam-preset-chip").forEach((c) => c.classList.remove("is-active"));
          btn.classList.add("is-active");
          selectEl.value = preset.service;
          selectEl.dispatchEvent(new Event("change", { bubbles: true }));
          guide.textContent = preset.guide;
          if (!textEl.value.trim()) {
            textEl.value = preset.sample;
            textEl.dispatchEvent(new Event("input", { bubbles: true }));
          } else {
            textEl.placeholder = preset.sample;
          }
          textEl.focus();
        });
        chips.appendChild(btn);
      });

      wrap.append(chips, guide, quickGen);
      fieldParent.insertAdjacentElement("afterend", wrap);
    });
  }

  function showToast(msg) {
    const el = document.querySelector("#toast");
    if (!el) return;
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(el._gamUxTimer);
    el._gamUxTimer = setTimeout(() => el.classList.remove("show"), 3200);
  }

  function ensurePoolPushModal() {
    let backdrop = document.querySelector("#gamPoolPushBackdrop");
    if (backdrop) return backdrop;
    backdrop = document.createElement("div");
    backdrop.id = "gamPoolPushBackdrop";
    backdrop.className = "gam-pool-backdrop";
    backdrop.hidden = true;
    backdrop.innerHTML = `
      <section class="gam-pool-modal" role="dialog" aria-modal="true" aria-labelledby="gamPoolModalTitle">
        <div class="modal-head" style="display:flex;justify-content:space-between;align-items:center;gap:12px;">
          <div>
            <p class="eyebrow" style="margin:0;">One-Click Pool Push</p>
            <h3 id="gamPoolModalTitle" style="margin:2px 0 0;font-size:18px;">一键推池 / 批量导出</h3>
          </div>
          <button type="button" id="gamClosePoolModalBtn" class="icon" aria-label="关闭">×</button>
        </div>
        <p id="gamPoolModalSubtitle" style="margin:0;font-size:13px;color:var(--lg-muted);"></p>
        <div class="gam-settings-grid">
          <label class="gam-settings-field">
            <span>选择已保存的推送目标（<a href="/settings.html" style="color:var(--lg-accent);">管理预设</a>）</span>
            <select id="gamPoolPresetSelect"></select>
          </label>
          <label class="gam-settings-field">
            <span>推送目标类型</span>
            <select id="gamPoolTargetType">
              <option value="cpa">CPA 仓库 (/v0/management/auth-files)</option>
              <option value="sub2api">Sub2API 账号导入</option>
              <option value="reg-pool">reg-factory 邮箱池</option>
              <option value="webhook">通用 Webhook / HTTP</option>
            </select>
          </label>
          <label class="gam-settings-field">
            <span>目标 URL（云端限公网；本机引擎支持 127.0.0.1）</span>
            <input id="gamPoolEndpointInput" type="url" placeholder="http://127.0.0.1:8317 或 https://your-pool.example/import">
          </label>
          <label class="gam-settings-field">
            <span>密钥 / Token（可选）</span>
            <input id="gamPoolTokenInput" type="password" autocomplete="off" placeholder="Management Key / Bearer Token">
          </label>
          <label class="gam-settings-field">
            <span>载荷格式</span>
            <select id="gamPoolFormatSelect">
              <option value="reg-pool">reg-factory 邮箱池 JSON</option>
              <option value="txt-lines">四段文本行 (TXT)</option>
              <option value="cpa">CPA Auth JSON</option>
              <option value="sub2api">Sub2API JSON</option>
              <option value="json-items">通用 JSON items</option>
            </select>
          </label>
        </div>
        <div>
          <div style="font-size:12px;color:var(--lg-muted);margin-bottom:4px;">首条样本预览（本地格式化）：</div>
          <pre id="gamPoolPreviewPre" class="gam-pool-preview"></pre>
        </div>
        <div id="gamPoolPushResult" style="font-size:12px;color:var(--lg-muted);"></div>
        <div style="display:flex;flex-wrap:wrap;gap:8px;justify-content:space-between;align-items:center;">
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <button type="button" id="gamPoolCopyBtn">一键复制当前格式</button>
            <button type="button" id="gamPoolSavePresetBtn" class="ghost">存为常用目标</button>
          </div>
          <div style="display:flex;gap:8px;">
            <button type="button" id="gamPoolCancelBtn" class="ghost">取消</button>
            <button type="button" id="gamPoolConfirmBtn" class="primary">立即推送到目标池</button>
          </div>
        </div>
      </section>
    `;
    document.body.appendChild(backdrop);

    const els = {
      subtitle: backdrop.querySelector("#gamPoolModalSubtitle"),
      presetSelect: backdrop.querySelector("#gamPoolPresetSelect"),
      targetType: backdrop.querySelector("#gamPoolTargetType"),
      endpoint: backdrop.querySelector("#gamPoolEndpointInput"),
      token: backdrop.querySelector("#gamPoolTokenInput"),
      format: backdrop.querySelector("#gamPoolFormatSelect"),
      preview: backdrop.querySelector("#gamPoolPreviewPre"),
      result: backdrop.querySelector("#gamPoolPushResult"),
      copyBtn: backdrop.querySelector("#gamPoolCopyBtn"),
      savePresetBtn: backdrop.querySelector("#gamPoolSavePresetBtn"),
      confirmBtn: backdrop.querySelector("#gamPoolConfirmBtn"),
    };

    let currentItems = [];

    function updatePreview() {
      const settingsApi = window.GAM?.userSettings;
      const sample = currentItems.slice(0, 2);
      els.preview.textContent = settingsApi?.formatItemsForPool
        ? settingsApi.formatItemsForPool(sample, els.format.value).slice(0, 800)
        : JSON.stringify(sample, null, 2).slice(0, 800);
    }

    function refreshPresetSelect(preferredMode) {
      const settingsApi = window.GAM?.userSettings;
      const targets = settingsApi?.loadSettings?.()?.poolTargets || [];
      els.presetSelect.innerHTML = `<option value="">-- 自定义填入 --</option>`;
      targets.forEach((t) => {
        const opt = document.createElement("option");
        opt.value = t.id;
        opt.textContent = `${t.name} (${t.type.toUpperCase()})`;
        els.presetSelect.appendChild(opt);
      });
      const matched = targets.find((t) => (preferredMode === "cpa" ? t.type === "cpa" || t.type === "sub2api" : t.type === "reg-pool" || t.type === "webhook")) || targets[0];
      if (matched) {
        els.presetSelect.value = matched.id;
        els.targetType.value = matched.type;
        els.endpoint.value = matched.endpoint;
        els.token.value = matched.token;
        els.format.value = matched.payloadFormat;
      } else if (preferredMode === "cpa") {
        els.targetType.value = "cpa";
        els.format.value = "cpa";
        try {
          const wsId = window.GAM?.base?.getWorkspaceId?.() || "public";
          const cpaSaved = JSON.parse(localStorage.getItem(`ctgptm.cpaSettings:${wsId}`) || "{}");
          if (cpaSaved.base_url) els.endpoint.value = cpaSaved.base_url;
          if (cpaSaved.management_key) els.token.value = cpaSaved.management_key;
        } catch {
          // ignore
        }
      } else {
        els.targetType.value = "reg-pool";
        els.format.value = "reg-pool";
      }
      updatePreview();
    }

    els.presetSelect.addEventListener("change", () => {
      const targets = window.GAM?.userSettings?.loadSettings?.()?.poolTargets || [];
      const found = targets.find((t) => t.id === els.presetSelect.value);
      if (found) {
        els.targetType.value = found.type;
        els.endpoint.value = found.endpoint;
        els.token.value = found.token;
        els.format.value = found.payloadFormat;
        updatePreview();
      }
    });
    els.format.addEventListener("change", updatePreview);
    els.targetType.addEventListener("change", () => {
      if (els.targetType.value === "cpa") els.format.value = "cpa";
      else if (els.targetType.value === "sub2api") els.format.value = "sub2api";
      updatePreview();
    });

    els.copyBtn.addEventListener("click", async () => {
      const text = window.GAM?.userSettings?.formatItemsForPool?.(currentItems, els.format.value)
        || JSON.stringify(currentItems, null, 2);
      await navigator.clipboard.writeText(text);
      showToast(`已复制 ${currentItems.length} 条（${els.format.value}）`);
    });

    els.savePresetBtn.addEventListener("click", () => {
      const settingsApi = window.GAM?.userSettings;
      const endpoint = els.endpoint.value.trim().replace(/\/+$/, "");
      if (!settingsApi || !endpoint) {
        showToast("请先填写目标 URL");
        return;
      }
      const cur = settingsApi.loadSettings();
      const target = settingsApi.normalizeTarget({
        name: `${els.targetType.value.toUpperCase()} (${new URL(endpoint).host})`,
        type: els.targetType.value,
        endpoint,
        token: els.token.value.trim(),
        payloadFormat: els.format.value,
      }, cur.poolTargets.length);
      cur.poolTargets = [...cur.poolTargets, target];
      settingsApi.saveSettings(cur);
      refreshPresetSelect();
      els.presetSelect.value = target.id;
      showToast("已保存推池预设到设置中心");
    });

    els.confirmBtn.addEventListener("click", async () => {
      const endpoint = els.endpoint.value.trim();
      if (!endpoint) {
        showToast("请先填写目标推送地址");
        return;
      }
      const oldText = els.confirmBtn.textContent;
      els.confirmBtn.disabled = true;
      els.confirmBtn.textContent = "推送中...";
      els.result.textContent = `正在推送 ${currentItems.length} 条...`;
      try {
        const resp = await fetch("/client-api/pool/push", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            target_type: els.targetType.value,
            payload_format: els.format.value,
            endpoint,
            token: els.token.value.trim(),
            items: currentItems,
          }),
        });
        const data = await resp.json();
        if (!resp.ok || !data?.success) {
          throw new Error(data?.error_hint || data?.error || `HTTP ${resp.status}`);
        }
        els.result.textContent = `✓ ${data.message || `已推送 ${data.pushed}/${data.total} 条`}`;
        showToast(els.result.textContent);
      } catch (err) {
        els.result.textContent = `× 推送失败：${err?.message || "请求异常"}`;
        showToast("推池失败，可改用「一键复制」");
      } finally {
        els.confirmBtn.disabled = false;
        els.confirmBtn.textContent = oldText;
      }
    });

    const closeModal = () => {
      backdrop.hidden = true;
    };
    backdrop.querySelector("#gamClosePoolModalBtn").addEventListener("click", closeModal);
    backdrop.querySelector("#gamPoolCancelBtn").addEventListener("click", closeModal);
    backdrop.addEventListener("click", (ev) => {
      if (ev.target === backdrop) closeModal();
    });

    backdrop._openWith = ({ mode = "mailbox", items = [], title = "" }) => {
      currentItems = Array.isArray(items) ? items : [];
      els.subtitle.textContent = title || `准备推送 ${currentItems.length} 条记录；也可以零配置直接一键复制。`;
      els.result.textContent = "";
      refreshPresetSelect(mode);
      backdrop.hidden = false;
    };
    return backdrop;
  }

  function openPoolPushModal(options = {}) {
    const items = Array.isArray(options.items) ? options.items : [];
    if (!items.length) {
      showToast("没有可推送的记录，请先选择或准备好数据");
      return;
    }
    ensurePoolPushModal()._openWith(options);
  }

  function bootstrap() {
    setupPointerSpotlight();
    setupEscModalDismiss();
    enhanceImportModal();
  }

  window.GAM = window.GAM || {};
  window.GAM.ux = {
    PRESET_CHIPS,
    enhanceImportModal,
    openPoolPushModal,
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bootstrap, { once: true });
  } else {
    bootstrap();
  }
}());
