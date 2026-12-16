(function initUxEnhancements() {
  const PRESET_CHIPS = [
    {
      id: "outlook",
      label: "Outlook 四段",
      service: "microsoft",
      guide: "标准四段格式：email----password----client_id----refresh_token（可选 ----分组）。优先走 Graph，若提示缺权限请使用本地/服务器直连 IMAP。",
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
      guide: "需先在 Google 账号开启两步验证并创建 16 位「应用专用密码」；收取邮件需使用本地部署（或连接本地服务）走标准 IMAP。",
      sample: "you@gmail.com----abcd efgh ijkl mnop----imap.gmail.com----993----imap----Gmail",
    },
    {
      id: "qq",
      label: "QQ 邮箱 (授权码)",
      service: "generic",
      guide: "请在 QQ 邮箱网页版「设置 → 账号 → 开启 IMAP/SMTP」生成 16 位授权码（非 QQ 登录密码），并配合本地部署走 IMAP 收取。",
      sample: "you@qq.com----16位邮箱授权码----imap.qq.com----993----imap----QQ邮箱",
    },
    {
      id: "163",
      label: "163 邮箱 (授权码)",
      service: "generic",
      guide: "请在 163 邮箱「设置 → POP3/SMTP/IMAP」开启 IMAP 并使用客户端授权密码，配合本地部署走 IMAP 收取。",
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
      if (ev.isComposing || ev.keyCode === 229) return;
      if (ev.key !== "Escape") return;
      const openApPopover = document.querySelector("#gamAppearancePopover:not([hidden])");
      if (openApPopover) {
        openApPopover.hidden = true;
        document.querySelector("#gamAppearancePickerBtn")?.setAttribute("aria-expanded", "false");
        return;
      }
      const visibleCmd = document.querySelector("#gamCmdBackdrop:not([hidden])");
      if (visibleCmd) {
        if (typeof visibleCmd._closeCmd === "function") visibleCmd._closeCmd();
        else visibleCmd.hidden = true;
        return;
      }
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
    }, true);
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
              <option value="sub2api">Sub2API (/api/v1/admin/accounts/data)</option>
              <option value="webhook">通用 Webhook / HTTP</option>
            </select>
          </label>
          <label class="gam-settings-field">
            <span>目标 URL</span>
            <input id="gamPoolEndpointInput" type="url" placeholder="http://127.0.0.1:8317 或 https://your-pool.example/api/v1/admin/accounts/data">
          </label>
          <label class="gam-settings-field">
            <span>密钥 / Token（CPA/Sub2API 必填）</span>
            <input id="gamPoolTokenInput" type="password" autocomplete="off" placeholder="Management Key / Admin Token">
          </label>
          <label class="gam-settings-field">
            <span>载荷格式</span>
            <select id="gamPoolFormatSelect">
              <option value="txt-lines">四段文本行 (TXT)</option>
              <option value="cpa">CPA Auth JSON</option>
              <option value="sub2api">Sub2API 数据导入包 (sub2api-data v1)</option>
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
      const matched = targets.find((t) => (preferredMode === "cpa" ? t.type === "cpa" || t.type === "sub2api" : t.type === "webhook")) || targets[0];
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
        els.targetType.value = "webhook";
        els.format.value = "txt-lines";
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

  const presetsCache = { loaded: null };
  async function loadAppearancePresets() {
    if (presetsCache.loaded) return presetsCache.loaded;
    try {
      const mod = await import("/vendor/ai-design-system/appearance-presets.js");
      presetsCache.loaded = mod;
      return mod;
    } catch {
      return null;
    }
  }

  const FALLBACK_PALETTES = [
    { value: "ios", label: "晴空蓝", swatch: "#007AFF" },
    { value: "google", label: "彩阶蓝", swatch: "#0B57D0" },
    { value: "glacier", label: "冰川蓝", swatch: "#0E63E5" },
    { value: "liquid-glass", label: "液态琉璃", swatch: "#0B66E4" },
    { value: "cobalt", label: "深海钴蓝", swatch: "#355AE8" },
    { value: "bento", label: "便当暖白", swatch: "#4F46E5" },
    { value: "obsidian", label: "曜石极光", swatch: "#A78BFA" },
    { value: "black-gold", label: "黑金流光", swatch: "#D4AF37" },
    { value: "wasteland-industrial", label: "废土工业", swatch: "#C45109" },
    { value: "neutral-black", label: "中性墨黑", swatch: "#282828" },
    { value: "nexus", label: "玄枢炭墨", swatch: "#282828" },
    { value: "pop", label: "波普撞色", swatch: "#FFD400" },
    { value: "vermilion", label: "和纸朱印", swatch: "#B83828" },
    { value: "mineral", label: "烟岚石青", swatch: "#355A66" },
    { value: "jade", label: "翡翠绿", swatch: "#35765D" },
    { value: "iris", label: "暮紫星云", swatch: "#675BB2" },
    { value: "dream-pink", label: "梦境粉", swatch: "#C84B82" },
    { value: "powder-blue", label: "粉末天青", swatch: "#2B6CB0" },
  ];

  function syncAppearanceForms(appearance) {
    const themeSel = document.querySelector("#settingTheme");
    if (themeSel) themeSel.value = appearance.theme;
    const palSel = document.querySelector("#settingPalette");
    if (palSel) palSel.value = appearance.palette;
    const denSel = document.querySelector("#settingDensity");
    if (denSel) denSel.value = appearance.density;
    const scaleSel = document.querySelector("#settingFontScale");
    if (scaleSel) scaleSel.value = String(appearance.fontScale || 1);
    document.querySelectorAll("#settingPaletteSwatches [data-palette]").forEach((btn) => {
      const matched = btn.dataset.palette === appearance.palette;
      btn.classList.toggle("active", matched);
      btn.setAttribute("aria-checked", matched ? "true" : "false");
    });
    window.GAM?.engineRuntime?.updateThemeButton?.();
  }

  function commitAppearancePatch(patch, toastMsg) {
    const settingsApi = window.GAM?.userSettings;
    if (!settingsApi) return null;
    const current = settingsApi.loadSettings();
    current.appearance = { ...current.appearance, ...patch };
    const saved = settingsApi.saveSettings(current);
    const runApply = () => {
      settingsApi.applyAppearanceToDocument(saved.appearance);
      syncAppearanceForms(saved.appearance);
      window.dispatchEvent(new CustomEvent("gam:appearance-changed", { detail: saved.appearance }));
    };
    if (presetsCache.loaded?.withThemeTransition) {
      presetsCache.loaded.withThemeTransition(runApply);
    } else {
      runApply();
    }
    if (toastMsg) showToast(toastMsg);
    return saved.appearance;
  }

  function mountAppearancePicker(hostEl, { inline = false } = {}) {
    if (!hostEl) return;
    let activeTab = "theme";
    let presets = null;

    function render() {
      const settingsApi = window.GAM?.userSettings;
      if (!settingsApi) return;
      const app = settingsApi.loadSettings().appearance;
      const bundles = presets?.DEFAULT_BUNDLES || [];
      const palettes = presets?.DEFAULT_PALETTES || FALLBACK_PALETTES;
      const designs = presets?.DEFAULT_DESIGNS || [
        { value: "base", label: "静序 · 纯平工作台", description: "纯平色块分区" },
        { value: "ios", label: "液态 · 玻璃", description: "流体折射镜片" },
        { value: "material", label: "彩阶 · 质感层级", description: "柔和色调分层" },
        { value: "glass", label: "霜降 · 冰川", description: "冷调霜透磨砂" },
        { value: "geist", label: "墨界 · 简约黑白", description: "纯黑白高反差" },
        { value: "carbon", label: "格构 · 工业蓝图", description: "直角精密网格" },
        { value: "atelier", label: "织光 · 柔光展陈", description: "温润柔光展陈" },
        { value: "astryx", label: "素构 · 温润纸墨", description: "宣纸微纹质感" },
        { value: "brutal", label: "波普 · 粗野扁平", description: "高饱和撞色面" },
        { value: "nexus", label: "玄枢 · 商业中台", description: "沉稳垂直中台" },
        { value: "bento", label: "便当 · 柔影卡片", description: "暖白圆角卡片" },
        { value: "obsidian", label: "曜石 · 极光终端", description: "纯黑极光终端" },
      ];
      const fonts = presets?.DEFAULT_FONTS || [
        { value: "geist", label: "极简现代", sample: "Aa", family: "'Geist Variable', sans-serif" },
        { value: "system", label: "系统原生", sample: "Aa", family: "'Segoe UI', 'PingFang SC', sans-serif" },
        { value: "manrope", label: "几何人文", sample: "Aa", family: "'Manrope Variable', sans-serif" },
        { value: "noto-sans", label: "思源黑体", sample: "黑", family: "'Noto Sans SC', sans-serif" },
        { value: "noto-serif", label: "雅致衬线", sample: "文", family: "'Noto Serif SC', serif" },
        { value: "wenkai", label: "霞鹜文楷", sample: "楷", family: "'LXGW WenKai', serif" },
        { value: "space-grotesk", label: "科技几何", sample: "Sg", family: "'Space Grotesk', sans-serif" },
        { value: "plex-mono", label: "极客等宽", sample: "01", family: "'IBM Plex Mono', monospace" },
      ];
      const fontSize = Math.max(14, Math.min(18, Math.round(Number(app.fontSize || 16))));
      const fillPct = ((fontSize - 14) / 4) * 100;
      const sizeLabel = presets?.formatAppearanceFontSizeTag
        ? presets.formatAppearanceFontSizeTag(fontSize)
        : (fontSize <= 14 ? "较小" : fontSize === 16 ? "标准" : fontSize === 17 ? "偏大" : "大号");
      const activeDesignMeta = designs.find((d) => d.value === app.design) || designs[0];
      const activePaletteMeta = palettes.find((p) => p.value === app.palette) || palettes[0];
      const activeFontMeta = fonts.find((f) => f.value === app.font) || fonts[0];

      const checkSvg = `<span class="ui-ap-check" aria-hidden="true"><svg width="10" height="10" viewBox="0 0 12 12" fill="none"><path d="M2.5 6.3 5 8.8 9.7 3.5" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg></span>`;

      let bodyHtml = "";
      if (activeTab === "theme") {
        const bundleCards = bundles.map((b) => {
          const pv = presets?.resolveAppearanceBundlePreview
            ? presets.resolveAppearanceBundlePreview(b, app.theme)
            : { bg: b.swatches?.[0] || "#eef3fa", surface: "#ffffff", accent: b.swatches?.[1] || "#0b66e4", border: "rgba(15,23,42,0.12)" };
          const isAct = app.pack ? app.pack === (b.packId || b.id) : (app.design === b.design && app.palette === b.palette && app.theme === b.mode);
          const shortName = b.badge || String(b.label || "").split("·")[0].trim();
          return `
            <button type="button" class="ui-ap-card" data-ap-bundle="${escapeHtml(b.id)}" ${isAct ? 'data-active="true" aria-pressed="true"' : 'aria-pressed="false"'}>
              ${isAct ? checkSvg : ""}
              <div class="ui-ap-mini-window" style="background:${pv.bg};border-color:${pv.border || 'rgba(15,23,42,0.12)'}">
                <div class="ui-ap-mini-bar"><span class="ui-ap-mini-dot" style="background:${pv.accent}"></span><span class="ui-ap-mini-dot" style="background:${pv.border || 'rgba(128,128,128,0.4)'}"></span></div>
                <div class="ui-ap-mini-body">
                  <div class="ui-ap-mini-card" style="background:${pv.surface};border-color:${pv.border || 'rgba(15,23,42,0.1)'}">
                    <span class="ui-ap-mini-line" style="background:${pv.accent};width:64%"></span>
                    <span class="ui-ap-mini-line-short" style="background:${pv.border || 'rgba(128,128,128,0.4)'}"></span>
                  </div>
                </div>
              </div>
              <div class="ui-ap-card-caption"><span class="ui-ap-card-name">${escapeHtml(shortName)}</span></div>
            </button>`;
        }).join("");

        const paletteCards = palettes.map((p) => {
          const isAct = app.palette === p.value;
          return `
            <button type="button" class="ui-ap-palette-card" data-ap-palette="${escapeHtml(p.value)}" ${isAct ? 'data-active="true" aria-pressed="true"' : 'aria-pressed="false"'}>
              <span class="ui-ap-swatch" style="background:${escapeHtml(p.swatch)}"></span>
              <span class="ui-ap-card-name">${escapeHtml(p.label)}</span>
            </button>`;
        }).join("");

        bodyHtml = `
          <div class="ui-ap-section">
            <div class="ui-ap-section-head">
              <span class="ui-ap-section-label">明暗模式</span>
              <span class="ui-ap-section-meta">${app.theme === "dark" ? "深色" : "浅色"}</span>
            </div>
            <div class="ui-ap-mode-seg" role="group" aria-label="明暗模式">
              <button type="button" class="ui-ap-mode-pill" data-ap-mode="light" ${app.theme === "light" ? 'data-active="true" aria-pressed="true"' : 'aria-pressed="false"'}>浅色</button>
              <button type="button" class="ui-ap-mode-pill" data-ap-mode="dark" ${app.theme === "dark" ? 'data-active="true" aria-pressed="true"' : 'aria-pressed="false"'}>深色</button>
            </div>
          </div>
          ${bundleCards ? `
          <div class="ui-ap-section">
            <div class="ui-ap-section-head">
              <span class="ui-ap-section-label">精选主题包 (${bundles.length})</span>
              <span class="ui-ap-section-meta">设计库 v1.21</span>
            </div>
            <div class="ui-ap-bundle-grid">${bundleCards}</div>
          </div>` : ""}
          <div class="ui-ap-section">
            <div class="ui-ap-section-head">
              <span class="ui-ap-section-label">主题色板 (${palettes.length})</span>
              <span class="ui-ap-section-meta">${escapeHtml(activePaletteMeta?.label || app.palette)}</span>
            </div>
            <div class="ui-ap-palette-grid">${paletteCards}</div>
          </div>`;
      } else if (activeTab === "style") {
        const designCards = designs.map((d) => {
          const isAct = app.design === d.value;
          return `
            <button type="button" class="ui-ap-card" data-ap-design="${escapeHtml(d.value)}" ${isAct ? 'data-active="true" aria-pressed="true"' : 'aria-pressed="false"'}>
              ${isAct ? checkSvg : ""}
              <div class="ui-ap-design-stage" data-ap-style="${escapeHtml(d.value)}">
                <div class="ui-ap-design-tile">
                  <span class="ui-ap-mini-line" style="background:currentColor;width:78%"></span>
                  <span class="ui-ap-mini-line-short" style="background:currentColor"></span>
                </div>
                <div class="ui-ap-design-accent"></div>
              </div>
              <div class="ui-ap-card-caption"><span class="ui-ap-card-name">${escapeHtml(d.label)}</span></div>
            </button>`;
        }).join("");

        bodyHtml = `
          <div class="ui-ap-section">
            <div class="ui-ap-section-head">
              <span class="ui-ap-section-label">视觉语言 (${designs.length})</span>
              <span class="ui-ap-section-meta">${escapeHtml(activeDesignMeta?.label || app.design)}</span>
            </div>
            <div class="ui-ap-design-grid">${designCards}</div>
          </div>
          <div class="ui-ap-section">
            <div class="ui-ap-section-head">
              <span class="ui-ap-section-label">界面密度</span>
              <span class="ui-ap-section-meta">${app.density === "compact" ? "紧凑" : "舒适"}</span>
            </div>
            <div class="ui-ap-density-grid">
              <button type="button" class="ui-ap-card" data-ap-density="default" ${app.density !== "compact" ? 'data-active="true" aria-pressed="true"' : 'aria-pressed="false"'}>
                <div class="ui-ap-card-caption"><span class="ui-ap-card-name">舒适</span><span class="ui-ap-card-sub">均衡舒展留白</span></div>
              </button>
              <button type="button" class="ui-ap-card" data-ap-density="compact" ${app.density === "compact" ? 'data-active="true" aria-pressed="true"' : 'aria-pressed="false"'}>
                <div class="ui-ap-card-caption"><span class="ui-ap-card-name">紧凑</span><span class="ui-ap-card-sub">高密多行视野</span></div>
              </button>
            </div>
          </div>`;
      } else {
        const fontCards = fonts.map((f) => {
          const isAct = app.font === f.value;
          return `
            <button type="button" class="ui-ap-card" data-ap-font="${escapeHtml(f.value)}" ${isAct ? 'data-active="true" aria-pressed="true"' : 'aria-pressed="false"'}>
              ${isAct ? checkSvg : ""}
              <span class="ui-ap-font-sample" style="font-family:${escapeHtml(f.family)}">${escapeHtml(f.sample || "Aa")}</span>
              <div class="ui-ap-card-caption"><span class="ui-ap-card-name">${escapeHtml(f.label)}</span></div>
            </button>`;
        }).join("");

        bodyHtml = `
          <div class="ui-ap-slider-box">
            <div class="ui-ap-slider-top">
              <span class="ui-ap-section-label">全局字号</span>
              <span class="ui-ap-size-pill">${fontSize}px · ${escapeHtml(sizeLabel)}</span>
            </div>
            <div class="ui-ap-slider-row">
              <button type="button" class="ui-ap-step-btn" data-ap-size-step="-1" aria-label="缩小字号" ${fontSize <= 14 ? "disabled" : ""}>A-</button>
              <div class="ui-ap-range-wrap">
                <div class="ui-ap-range-track" aria-hidden="true"><div class="ui-ap-range-fill" style="width:${fillPct}%"></div></div>
                <input type="range" class="ui-ap-range-input" data-ap-size-range min="14" max="18" step="1" value="${fontSize}" aria-label="调整字号">
              </div>
              <button type="button" class="ui-ap-step-btn" data-ap-size-step="1" aria-label="放大字号" ${fontSize >= 18 ? "disabled" : ""}>A+</button>
            </div>
          </div>
          <div class="ui-ap-section">
            <div class="ui-ap-section-head">
              <span class="ui-ap-section-label">字体风格 (${fonts.length})</span>
              <span class="ui-ap-section-meta">${escapeHtml(activeFontMeta?.label || app.font)}</span>
            </div>
            <div class="ui-ap-font-grid">${fontCards}</div>
          </div>`;
      }

      hostEl.innerHTML = `
        <div class="ui-ap-panel" data-inline="${inline ? "true" : "false"}">
          <div class="ui-ap-header">
            <span class="ui-ap-title">外观中心</span>
            <div class="ui-ap-tabs" role="tablist">
              <button type="button" class="ui-ap-tab" role="tab" data-ap-tab="theme" aria-selected="${activeTab === "theme" ? "true" : "false"}">主题</button>
              <button type="button" class="ui-ap-tab" role="tab" data-ap-tab="style" aria-selected="${activeTab === "style" ? "true" : "false"}">风格</button>
              <button type="button" class="ui-ap-tab" role="tab" data-ap-tab="typography" aria-selected="${activeTab === "typography" ? "true" : "false"}">字体</button>
            </div>
          </div>
          <div class="ui-ap-body">${bodyHtml}</div>
          <div class="ui-ap-footer">
            <span class="ui-ap-summary">${app.theme === "dark" ? "深色" : "浅色"} · ${escapeHtml(activePaletteMeta?.label || app.palette)} · ${fontSize}px</span>
            <button type="button" class="ui-ap-reset-btn" data-ap-reset>恢复默认</button>
          </div>
        </div>`;

      hostEl.querySelectorAll("[data-ap-tab]").forEach((btn) => {
        btn.addEventListener("click", () => {
          activeTab = btn.dataset.apTab;
          render();
        });
      });
      hostEl.querySelectorAll("[data-ap-mode]").forEach((btn) => {
        btn.addEventListener("click", () => {
          commitAppearancePatch({ theme: btn.dataset.apMode, pack: "" });
        });
      });
      hostEl.querySelectorAll("[data-ap-bundle]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const b = bundles.find((item) => item.id === btn.dataset.apBundle);
          if (!b) return;
          commitAppearancePatch(
            {
              theme: b.mode,
              design: b.design,
              palette: b.palette,
              font: b.font || app.font,
              material: b.material || (b.design === "ios" || b.design === "glass" ? "liquid" : "solid"),
              pack: b.packId || b.id,
            },
            `已切换主题包：${b.badge || b.label}`,
          );
        });
      });
      hostEl.querySelectorAll("[data-ap-palette]").forEach((btn) => {
        btn.addEventListener("click", () => {
          commitAppearancePatch({ palette: btn.dataset.apPalette, pack: "" });
        });
      });
      hostEl.querySelectorAll("[data-ap-design]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const nextDesign = btn.dataset.apDesign;
          commitAppearancePatch({
            design: nextDesign,
            material: nextDesign === "ios" || nextDesign === "glass" ? "liquid" : "solid",
            pack: "",
          });
        });
      });
      hostEl.querySelectorAll("[data-ap-density]").forEach((btn) => {
        btn.addEventListener("click", () => {
          commitAppearancePatch({ density: btn.dataset.apDensity });
        });
      });
      hostEl.querySelectorAll("[data-ap-font]").forEach((btn) => {
        btn.addEventListener("click", () => {
          commitAppearancePatch({ font: btn.dataset.apFont });
        });
      });
      hostEl.querySelectorAll("[data-ap-size-step]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const nextSize = Math.max(14, Math.min(18, fontSize + Number(btn.dataset.apSizeStep)));
          commitAppearancePatch({ fontSize: nextSize, fontScale: Math.round((nextSize / 16) * 100) / 100 });
        });
      });
      const rangeInput = hostEl.querySelector("[data-ap-size-range]");
      if (rangeInput) {
        rangeInput.addEventListener("input", () => {
          const nextSize = Math.max(14, Math.min(18, Number(rangeInput.value) || 16));
          commitAppearancePatch({ fontSize: nextSize, fontScale: Math.round((nextSize / 16) * 100) / 100 });
        });
      }
      const resetBtn = hostEl.querySelector("[data-ap-reset]");
      if (resetBtn) {
        resetBtn.addEventListener("click", () => {
          commitAppearancePatch({ ...settingsApi.DEFAULT_APPEARANCE }, "已恢复默认外观");
        });
      }
    }

    window.addEventListener("gam:appearance-changed", render);
    render();
    loadAppearancePresets().then((mod) => {
      if (mod) {
        presets = mod;
        render();
      }
    });
  }

  function setupTopbarAppearancePicker() {
    const mountBtn = () => {
      const themeBtn = document.querySelector("#gamThemeToggleBtn");
      if (!themeBtn || document.querySelector("#gamAppearancePickerBtn")) return Boolean(themeBtn);
      const btn = document.createElement("button");
      btn.type = "button";
      btn.id = "gamAppearancePickerBtn";
      btn.className = "gam-pill-btn";
      btn.setAttribute("aria-haspopup", "dialog");
      btn.setAttribute("aria-expanded", "false");
      btn.setAttribute("aria-label", "打开外观中心");
      btn.innerHTML = `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="13.5" cy="6.5" r=".5" fill="currentColor"/><circle cx="17.5" cy="10.5" r=".5" fill="currentColor"/><circle cx="8.5" cy="7.5" r=".5" fill="currentColor"/><circle cx="6.5" cy="12.5" r=".5" fill="currentColor"/><path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c.926 0 1.648-.746 1.648-1.688 0-.437-.18-.835-.437-1.125-.29-.289-.438-.652-.438-1.125a1.64 1.64 0 0 1 1.668-1.668h1.996c3.051 0 5.555-2.503 5.555-5.554C21.965 6.012 17.461 2 12 2z"/></svg><span>外观</span>`;

      let popover = document.querySelector("#gamAppearancePopover");
      if (!popover) {
        popover = document.createElement("div");
        popover.id = "gamAppearancePopover";
        popover.className = "gam-ap-popover";
        popover.setAttribute("role", "dialog");
        popover.setAttribute("aria-label", "外观中心");
        popover.hidden = true;
        document.body.appendChild(popover);
        mountAppearancePicker(popover, { inline: false });
      }

      const positionPopover = () => {
        const rect = btn.getBoundingClientRect();
        popover.style.top = `${Math.min(rect.bottom + 8, window.innerHeight - 120)}px`;
        popover.style.right = `${Math.max(12, window.innerWidth - rect.right)}px`;
      };

      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const willOpen = popover.hidden;
        popover.hidden = !willOpen;
        btn.setAttribute("aria-expanded", willOpen ? "true" : "false");
        if (willOpen) positionPopover();
      });

      document.addEventListener("pointerdown", (ev) => {
        if (popover.hidden) return;
        if (popover.contains(ev.target) || btn.contains(ev.target)) return;
        popover.hidden = true;
        btn.setAttribute("aria-expanded", "false");
      });
      window.addEventListener("resize", () => {
        if (!popover.hidden) positionPopover();
      });

      themeBtn.parentNode?.insertBefore(btn, themeBtn);
      return true;
    };

    if (!mountBtn()) {
      const obs = new MutationObserver(() => {
        if (mountBtn()) obs.disconnect();
      });
      obs.observe(document.documentElement, { childList: true, subtree: true });
      setTimeout(() => obs.disconnect(), 8000);
    }

    const inlineMount = document.querySelector("#gamAppearancePickerMount");
    if (inlineMount) {
      mountAppearancePicker(inlineMount, { inline: true });
    }
  }


  function buildCommandItems() {
    const items = [];
    const modules = window.GAM?.appShell?.CORE_MODULES || [
      { key: "inbox", href: "/", label: "收件箱" },
      { key: "mailboxes", href: "/mailboxes.html", label: "邮箱管理" },
      { key: "cf", href: "/cf.html", label: "邮箱池配置" },
      { key: "subscriptions", href: "/accounts.html", label: "订阅管理" },
      { key: "warehouse", href: "/warehouse.html", label: "CPA 仓管" },
      { key: "refresh", href: "/refresh.html", label: "凭证刷新" },
      { key: "converter", href: "/converter.html", label: "Session 转换" },
      { key: "dashboard", href: "/dashboard.html", label: "仪表盘" },
      { key: "settings", href: "/settings.html", label: "设置" },
    ];
    const keywordsMap = {
      inbox: "inbox mail otp 验证码 收件箱",
      mailboxes: "mailboxes list batch 导入 邮箱管理",
      cf: "cf cloudflare cfmail dns worker pool 邮箱池配置",
      subscriptions: "subscriptions accounts team plus pro 订阅管理",
      warehouse: "warehouse cpa sub2api auth 仓管",
      refresh: "refresh token oauth 刷新",
      converter: "converter session jwt 转换",
      dashboard: "dashboard overview stats 仪表盘",
      settings: "settings appearance theme palette backup 设置",
    };

    modules.forEach((mod) => {
      items.push({
        id: `nav:${mod.key}`,
        group: "导航",
        title: `前往「${mod.label}」`,
        subtitle: mod.href,
        keywords: `${mod.label} ${mod.href} ${keywordsMap[mod.key] || ""}`,
        icon: mod.icon || "",
        run: () => {
          if (window.location.pathname === mod.href) return;
          window.location.href = mod.href;
        },
      });
    });

    items.push({
      id: "action:toggle-theme",
      group: "外观",
      title: "切换深色 / 浅色外观模式",
      subtitle: "在冰川浅色与极光深色之间即时切换",
      keywords: "theme dark light 深色 浅色 主题",
      run: () => {
        window.GAM?.engineRuntime?.toggleTheme?.();
        window.GAM?.engineRuntime?.updateThemeButton?.();
      },
    });

    const palettes = FALLBACK_PALETTES;
    palettes.forEach((pal) => {
      items.push({
        id: `palette:${pal.value}`,
        group: "色板",
        title: `切换主色板：${pal.label} (${pal.value})`,
        subtitle: "设计库 v1.21 即时生效并持久保存",
        keywords: `palette color 配色 色板 ${pal.value} ${pal.label}`,
        run: () => {
          commitAppearancePatch({ palette: pal.value, pack: "" }, `已切换主色板：${pal.label}`);
        },
      });
    });

    items.push({
      id: "action:density",
      group: "外观",
      title: "切换界面密度（标准 / 紧凑工作台）",
      subtitle: "调整表格行距与容器呼吸空间",
      keywords: "density compact 密度 紧凑 标准",
      run: () => {
        const settingsApi = window.GAM?.userSettings;
        if (!settingsApi) return;
        const current = settingsApi.loadSettings();
        const nextDensity = current.appearance.density === "compact" ? "default" : "compact";
        current.appearance.density = nextDensity;
        const saved = settingsApi.saveSettings(current);
        settingsApi.applyAppearanceToDocument(saved.appearance);
        const sel = document.querySelector("#settingDensity");
        if (sel) sel.value = nextDensity;
        showToast(nextDensity === "compact" ? "已切换至紧凑工作台密度" : "已切换至标准舒朗密度");
      },
    });

    items.push({
      id: "action:deploy-status",
      group: "系统",
      title: "查看部署状态与本地连接",
      subtitle: "检测本地服务 / 切换连接模式 / 备份导出",
      keywords: "engine local server deploy 连接 部署 状态",
      run: () => {
        const btn = document.querySelector("#gamEngineToggleBtn");
        if (btn) btn.click();
        else window.location.href = "/settings.html";
      },
    });

    const importTrigger = document.querySelector("#openImportModal, #openMailboxImport, #importBtn");
    if (importTrigger) {
      items.push({
        id: "action:open-import",
        group: "操作",
        title: "打开当前页导入窗口",
        subtitle: "快速批量粘贴账号 / 邮箱文本行",
        keywords: "import 批量 导入 粘贴",
        run: () => importTrigger.click(),
      });
    }

    return items;
  }

  function ensureCommandPalette() {
    let backdrop = document.querySelector("#gamCmdBackdrop");
    if (backdrop) return backdrop;

    backdrop = document.createElement("div");
    backdrop.id = "gamCmdBackdrop";
    backdrop.className = "gam-cmd-backdrop";
    backdrop.hidden = true;
    backdrop.setAttribute("role", "dialog");
    backdrop.setAttribute("aria-modal", "true");
    backdrop.setAttribute("aria-label", "全局快捷命令面板");
    backdrop.innerHTML = `
      <div class="gam-cmd-modal">
        <div class="gam-cmd-head">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <circle cx="11" cy="11" r="8"></circle>
            <path d="m21 21-4.3-4.3"></path>
          </svg>
          <input id="gamCmdInput" class="gam-cmd-input" type="text" autocomplete="off" spellcheck="false" placeholder="输入页面名称、色板、功能关键词，↑↓ 选择，Enter 执行...">
          <span class="gam-cmd-kbd">ESC</span>
        </div>
        <div id="gamCmdList" class="gam-cmd-list" role="listbox" aria-label="匹配命令列表"></div>
        <div class="gam-cmd-foot">
          <span>支持模块跳转、明暗模式、12 套主题包与 18 套设计库色板切换</span>
          <span>Ctrl/Cmd + K 唤起 · / 聚焦搜索</span>
        </div>
      </div>
    `;
    document.body.appendChild(backdrop);

    const inputEl = backdrop.querySelector("#gamCmdInput");
    const listEl = backdrop.querySelector("#gamCmdList");
    let activeIndex = 0;
    let filteredItems = [];
    let lastFocused = null;

    function closeCmd() {
      backdrop.hidden = true;
      if (lastFocused && typeof lastFocused.focus === "function") {
        try {
          lastFocused.focus({ preventScroll: true });
        } catch {
          lastFocused.focus();
        }
      }
      lastFocused = null;
    }

    function updateActiveHighlight() {
      const buttons = listEl.querySelectorAll(".gam-cmd-item");
      buttons.forEach((btn, idx) => {
        const isCurrent = idx === activeIndex;
        btn.classList.toggle("is-active", isCurrent);
        btn.setAttribute("aria-selected", isCurrent ? "true" : "false");
        if (isCurrent) btn.scrollIntoView({ block: "nearest" });
      });
    }

    function executeItem(item) {
      if (!item) return;
      closeCmd();
      try {
        item.run();
      } catch (err) {
        showToast(err?.message || "执行命令失败");
      }
    }

    function renderCommands(queryText = "") {
      const all = buildCommandItems();
      const q = String(queryText || "").trim().toLowerCase();
      filteredItems = q
        ? all.filter((item) => (`${item.title} ${item.subtitle} ${item.keywords}`).toLowerCase().includes(q))
        : all;
      activeIndex = 0;

      if (!filteredItems.length) {
        listEl.innerHTML = `<div class="gam-cmd-empty">没有匹配「${escapeHtml(q)}」的命令或页面</div>`;
        return;
      }

      listEl.innerHTML = "";
      filteredItems.forEach((item, idx) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = `gam-cmd-item${idx === 0 ? " is-active" : ""}`;
        btn.setAttribute("role", "option");
        btn.setAttribute("aria-selected", idx === 0 ? "true" : "false");
        const fallbackIcon = `<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>`;
        btn.innerHTML = `
          <span class="gam-cmd-item-main">
            <span class="module-tab-icon" aria-hidden="true">${item.icon || fallbackIcon}</span>
            <span class="gam-cmd-item-text">
              <strong>${escapeHtml(item.title)}</strong>
              <span>${escapeHtml(item.subtitle)}</span>
            </span>
          </span>
          <span class="gam-cmd-group">${escapeHtml(item.group)}</span>
        `;
        btn.addEventListener("mouseenter", () => {
          activeIndex = idx;
          updateActiveHighlight();
        });
        btn.addEventListener("click", () => executeItem(item));
        listEl.appendChild(btn);
      });
    }

    backdrop._closeCmd = closeCmd;
    backdrop._openCmd = () => {
      if (backdrop.hidden) {
        lastFocused = document.activeElement;
      }
      inputEl.value = "";
      renderCommands("");
      backdrop.hidden = false;
      requestAnimationFrame(() => inputEl.focus());
    };

    backdrop.addEventListener("click", (ev) => {
      if (ev.target === backdrop) closeCmd();
    });

    inputEl.addEventListener("input", () => {
      renderCommands(inputEl.value);
    });

    inputEl.addEventListener("keydown", (ev) => {
      if (ev.isComposing || ev.keyCode === 229) return;
      if (ev.key === "ArrowDown") {
        ev.preventDefault();
        if (filteredItems.length) {
          activeIndex = (activeIndex + 1) % filteredItems.length;
          updateActiveHighlight();
        }
      } else if (ev.key === "ArrowUp") {
        ev.preventDefault();
        if (filteredItems.length) {
          activeIndex = (activeIndex - 1 + filteredItems.length) % filteredItems.length;
          updateActiveHighlight();
        }
      } else if (ev.key === "Enter") {
        ev.preventDefault();
        if (filteredItems[activeIndex]) executeItem(filteredItems[activeIndex]);
      }
    });

    backdrop.addEventListener("keydown", (ev) => {
      if (ev.key !== "Tab") return;
      const focusable = Array.from(backdrop.querySelectorAll("input, button:not([disabled])"));
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (ev.shiftKey && document.activeElement === first) {
        ev.preventDefault();
        last.focus();
      } else if (!ev.shiftKey && document.activeElement === last) {
        ev.preventDefault();
        first.focus();
      }
    });

    return backdrop;
  }

  function openCommandPalette() {
    ensureCommandPalette()._openCmd();
  }

  function focusPageSearchInput() {
    const candidates = [
      document.querySelector("#queryInput"),
      document.querySelector("#searchInput"),
      document.querySelector("#keywordInput"),
      document.querySelector('input[type="search"], input[placeholder*="搜索"], input[placeholder*="筛选"]'),
    ];
    const target = candidates.find((el) => el && !el.disabled && el.offsetParent !== null);
    if (!target) return false;
    target.focus();
    if (typeof target.select === "function") target.select();
    return true;
  }

  function setupGlobalShortcuts() {
    document.addEventListener("keydown", (ev) => {
      if (ev.isComposing || ev.keyCode === 229) return;
      const key = String(ev.key || "").toLowerCase();
      if ((ev.ctrlKey || ev.metaKey) && !ev.altKey && !ev.shiftKey && key === "k") {
        ev.preventDefault();
        const cmdBackdrop = ensureCommandPalette();
        if (cmdBackdrop.hidden) cmdBackdrop._openCmd();
        else cmdBackdrop._closeCmd();
        return;
      }
      if (ev.key === "/" && !ev.ctrlKey && !ev.metaKey && !ev.altKey) {
        const tag = String(document.activeElement?.tagName || "").toUpperCase();
        const editable = document.activeElement?.isContentEditable;
        if (["INPUT", "TEXTAREA", "SELECT"].includes(tag) || editable) return;
        const anyOpenModal = document.querySelector("#gamCmdBackdrop:not([hidden]), #gamPoolPushBackdrop:not([hidden]), #gamEngineBackdrop:not([hidden]), .modal-backdrop:not([hidden])");
        if (anyOpenModal) return;
        if (focusPageSearchInput()) {
          ev.preventDefault();
        }
      }
    }, true);
  }

  function bootstrap() {
    setupPointerSpotlight();
    setupEscModalDismiss();
    setupGlobalShortcuts();
    enhanceImportModal();
    setupTopbarAppearancePicker();
  }

  window.GAM = window.GAM || {};
  window.GAM.ux = {
    PRESET_CHIPS,
    enhanceImportModal,
    openPoolPushModal,
    openCommandPalette,
    mountAppearancePicker,
    setupTopbarAppearancePicker,
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bootstrap, { once: true });
  } else {
    bootstrap();
  }
}());
