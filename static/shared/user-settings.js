(function initUserSettings(rootScope) {
  const SETTINGS_KEY = "ctgptm.settings.v2";

  const ALLOWED_PALETTES = [
    "ios",
    "google",
    "glacier",
    "liquid-glass",
    "cobalt",
    "bento",
    "obsidian",
    "black-gold",
    "wasteland-industrial",
    "neutral-black",
    "nexus",
    "pop",
    "vermilion",
    "mineral",
    "jade",
    "iris",
    "dream-pink",
    "powder-blue",
    "yellow-violet",
    "workspace",
    "warm",
    "default",
  ];

  const ALLOWED_DESIGNS = [
    "base",
    "ios",
    "material",
    "glass",
    "geist",
    "carbon",
    "atelier",
    "astryx",
    "brutal",
    "nexus",
    "bento",
    "obsidian",
  ];

  const ALLOWED_FONTS = [
    "geist",
    "system",
    "manrope",
    "noto-sans",
    "noto-serif",
    "wenkai",
    "space-grotesk",
    "plex-mono",
  ];

  const ALLOWED_MATERIALS = ["solid", "frosted", "glass", "liquid"];

  const DEFAULT_APPEARANCE = {
    theme: "light",
    design: "glass",
    palette: "cobalt",
    font: "geist",
    fontSize: 16,
    density: "default",
    fontScale: 1,
    material: "liquid",
    pack: "",
    spotlight: true,
  };

  const DEFAULT_MAIL_PROVIDERS = {
    cfmailBaseUrl: "",
    cfmailSitePassword: "",
    cfmailAdminPassword: "",
    icloudApiBase: "",
    icloudApiKey: "",
    icloudMailType: "icloud-code",
    icloudService: "openai",
    externalTemplates: [
      {
        name: "通用 URL 模板示例",
        urlTemplate: "https://api.example.com/mail?email={email}&token={token}",
        hint: "支持 {email} / {token} / {username} 占位符，返回 JSON 或文本均可提取验证码。",
      },
    ],
  };

  function deepClone(value) {
    return JSON.parse(JSON.stringify(value));
  }

  function coerceText(value) {
    return value === null || value === undefined ? "" : String(value).trim();
  }

  function createDefaultSettings() {
    return {
      appearance: { ...DEFAULT_APPEARANCE },
      mailProviders: deepClone(DEFAULT_MAIL_PROVIDERS),
      poolTargets: [],
      cfAccounts: [],
    };
  }

  function normalizeCfAccount(raw = {}, index = 0) {
    const apiToken = coerceText(raw.apiToken || raw.api_token || raw.token);
    return {
      id: coerceText(raw.id) || `cf_${Date.now()}_${index}`,
      name: coerceText(raw.name || raw.alias || raw.label) || `CF 账号 ${index + 1}`,
      accountId: coerceText(raw.accountId || raw.account_id),
      apiToken,
      note: coerceText(raw.note || raw.remark),
      status: coerceText(raw.status) || "idle",
      lastVerifiedAt: coerceText(raw.lastVerifiedAt || raw.last_verified_at),
      workersCount: Number.isFinite(Number(raw.workersCount)) ? Number(raw.workersCount) : 0,
      zonesCount: Number.isFinite(Number(raw.zonesCount)) ? Number(raw.zonesCount) : 0,
    };
  }

  function normalizeTarget(raw = {}, index = 0) {
    const rawType = coerceText(raw.type || "webhook").toLowerCase();
    const type = ["cpa", "sub2api", "webhook"].includes(rawType) ? rawType : "webhook";
    const rawFmt = coerceText(raw.payloadFormat || raw.payload_format);
    const defaultFmt = type === "cpa" ? "cpa" : type === "sub2api" ? "sub2api" : (rawType === "reg-pool" ? "txt-lines" : "json-items");
    const payloadFormat = rawFmt === "reg-pool" ? "txt-lines" : (rawFmt || defaultFmt);
    return {
      id: coerceText(raw.id) || `pool_${Date.now()}_${index}`,
      name: coerceText(raw.name) || (type === "cpa" ? "我的 CPA 仓库" : type === "sub2api" ? "我的 Sub2API" : "自定义目标池"),
      type,
      endpoint: coerceText(raw.endpoint || raw.base_url).replace(/\/+$/, ""),
      token: coerceText(raw.token || raw.management_key || raw.api_key),
      headerName: coerceText(raw.headerName || raw.header_name) || "Authorization",
      headerPrefix: raw.headerPrefix !== undefined ? String(raw.headerPrefix) : (raw.header_prefix !== undefined ? String(raw.header_prefix) : "Bearer"),
      payloadFormat,
    };
  }

  function normalizeSettings(raw = {}) {
    const base = createDefaultSettings();
    const app = raw.appearance && typeof raw.appearance === "object" ? raw.appearance : {};
    const mail = raw.mailProviders && typeof raw.mailProviders === "object" ? raw.mailProviders : {};
    const fontScaleNum = Number(app.fontScale ?? 1);
    const clampedScale = Number.isFinite(fontScaleNum) ? Math.max(0.9, Math.min(1.25, Math.round(fontScaleNum * 100) / 100)) : 1;
    const rawFontSize = app.fontSize !== undefined && app.fontSize !== null
      ? Number(app.fontSize)
      : Math.round(clampedScale * 16);
    const clampedFontSize = Number.isFinite(rawFontSize) ? Math.max(14, Math.min(18, Math.round(rawFontSize))) : 16;
    const design = ALLOWED_DESIGNS.includes(app.design) ? app.design : "glass";
    const font = ALLOWED_FONTS.includes(app.font) ? app.font : "geist";
    const material = ALLOWED_MATERIALS.includes(app.material)
      ? app.material
      : (design === "ios" || design === "glass" ? "liquid" : "solid");

    base.appearance = {
      theme: app.theme === "dark" ? "dark" : "light",
      design,
      palette: ALLOWED_PALETTES.includes(app.palette) ? app.palette : "cobalt",
      font,
      fontSize: clampedFontSize,
      density: app.density === "compact" ? "compact" : "default",
      fontScale: clampedScale,
      material,
      pack: coerceText(app.pack),
      spotlight: app.spotlight !== false,
    };

    base.mailProviders = {
      cfmailBaseUrl: coerceText(mail.cfmailBaseUrl).replace(/\/+$/, ""),
      cfmailSitePassword: coerceText(mail.cfmailSitePassword),
      cfmailAdminPassword: coerceText(mail.cfmailAdminPassword),
      icloudApiBase: coerceText(mail.icloudApiBase).replace(/\/+$/, ""),
      icloudApiKey: coerceText(mail.icloudApiKey),
      icloudMailType: mail.icloudMailType === "icloud" ? "icloud" : "icloud-code",
      icloudService: coerceText(mail.icloudService) || "openai",
      externalTemplates: Array.isArray(mail.externalTemplates) && mail.externalTemplates.length
        ? mail.externalTemplates.map((t) => ({
            name: coerceText(t?.name) || "自定义 API",
            urlTemplate: coerceText(t?.urlTemplate),
            hint: coerceText(t?.hint),
          })).filter((t) => t.urlTemplate)
        : deepClone(DEFAULT_MAIL_PROVIDERS.externalTemplates),
    };

    base.poolTargets = Array.isArray(raw.poolTargets)
      ? raw.poolTargets.map((item, idx) => normalizeTarget(item, idx)).filter((t) => t.endpoint || t.name)
      : [];

    base.cfAccounts = Array.isArray(raw.cfAccounts)
      ? raw.cfAccounts.map((item, idx) => normalizeCfAccount(item, idx)).filter((a) => a.apiToken || a.name)
      : [];

    return base;
  }

  function getStorage(storageArg) {
    if (storageArg) return storageArg;
    if (typeof localStorage !== "undefined") return localStorage;
    return null;
  }

  function loadSettings(storageArg) {
    const store = getStorage(storageArg);
    const defaults = createDefaultSettings();
    if (!store) return defaults;
    try {
      const legacyTheme = store.getItem("gam.theme");
      const raw = store.getItem(SETTINGS_KEY);
      if (!raw) {
        if (legacyTheme === "dark") defaults.appearance.theme = "dark";
        return defaults;
      }
      const parsed = normalizeSettings(JSON.parse(raw));
      if (!parsed.appearance.theme && legacyTheme === "dark") parsed.appearance.theme = "dark";
      return parsed;
    } catch {
      return defaults;
    }
  }

  function saveSettings(nextSettings, storageArg) {
    const store = getStorage(storageArg);
    const normalized = normalizeSettings(nextSettings);
    if (store) {
      try {
        store.setItem(SETTINGS_KEY, JSON.stringify(normalized));
        store.setItem("gam.theme", normalized.appearance.theme);
      } catch {
        // ignore quota errors
      }
    }
    return normalized;
  }

  function applyAppearanceToDocument(appearance = {}, docArg) {
    const doc = docArg || (typeof document !== "undefined" ? document : null);
    if (!doc || !doc.documentElement) return;
    const root = doc.documentElement;
    const theme = appearance.theme === "dark" ? "dark" : "light";
    const design = ALLOWED_DESIGNS.includes(appearance.design) ? appearance.design : "glass";
    const palette = ALLOWED_PALETTES.includes(appearance.palette) ? appearance.palette : "cobalt";
    const font = ALLOWED_FONTS.includes(appearance.font) ? appearance.font : "geist";
    const material = ALLOWED_MATERIALS.includes(appearance.material)
      ? appearance.material
      : (design === "ios" || design === "glass" ? "liquid" : "solid");
    const density = appearance.density === "compact" ? "compact" : "default";
    const fontScale = Number(appearance.fontScale ?? 1) || 1;
    const fontSize = Number(appearance.fontSize);
    const pack = coerceText(appearance.pack);
    const spotlight = appearance.spotlight !== false;

    root.classList.add("ui-theme");
    root.classList.toggle("dark", theme === "dark");
    root.dataset.theme = theme;
    root.dataset.uiDesign = design;
    root.dataset.uiMaterial = material;
    root.dataset.uiMode = theme;
    root.dataset.uiFont = font;
    if (palette === "default") {
      delete root.dataset.uiPalette;
    } else {
      root.dataset.uiPalette = palette;
    }
    if (pack) {
      root.dataset.uiPack = pack;
    } else {
      delete root.dataset.uiPack;
    }
    root.dataset.uiDensity = density;
    root.dataset.uiSpotlight = spotlight ? "on" : "off";
    root.style.setProperty("--ui-font-scale", String(fontScale));
    if (Number.isFinite(fontSize) && fontSize >= 14 && fontSize <= 18) {
      root.style.setProperty("--ui-root-font-size", `${Math.round(fontSize)}px`);
    }
    const metaTheme = doc.querySelector?.('meta[name="theme-color"]');
    if (metaTheme) {
      metaTheme.setAttribute("content", theme === "dark" ? "#080c14" : "#eef3fa");
    }
  }

  function syncLegacyScopedSettings(workspaceId = "public", settingsArg, storageArg) {
    const store = getStorage(storageArg);
    if (!store) return;
    const settings = settingsArg ? normalizeSettings(settingsArg) : loadSettings(store);
    const mail = settings.mailProviders || {};
    if (mail.cfmailBaseUrl || mail.cfmailSitePassword || mail.cfmailAdminPassword) {
      const tempPayload = {
        base_url: mail.cfmailBaseUrl || "",
        site_password: mail.cfmailSitePassword || "",
        admin_password: mail.cfmailAdminPassword || "",
      };
      try {
        store.setItem(`ctgptm.tempSettings:${workspaceId}`, JSON.stringify(tempPayload));
      } catch {
        // ignore
      }
    }
    const cpaTarget = (settings.poolTargets || []).find((t) => t.type === "cpa");
    if (cpaTarget && cpaTarget.endpoint) {
      try {
        const existingRaw = store.getItem(`ctgptm.cpaSettings:${workspaceId}`);
        const existing = existingRaw ? JSON.parse(existingRaw) : {};
        store.setItem(`ctgptm.cpaSettings:${workspaceId}`, JSON.stringify({
          ...existing,
          base_url: cpaTarget.endpoint,
          management_key: cpaTarget.token || existing.management_key || "",
        }));
      } catch {
        // ignore
      }
    }
  }

  function formatAccountLine(item = {}) {
    const email = coerceText(item.email);
    const source = coerceText(item.source || "generic").toLowerCase();
    if (source === "microsoft") {
      return [
        email,
        coerceText(item.password),
        coerceText(item.client_id),
        coerceText(item.refresh_token),
        coerceText(item.category),
      ].filter((v, idx) => idx < 4 || Boolean(v)).join("----");
    }
    if (source === "temp") {
      return [
        email,
        coerceText(item.jwt),
        coerceText(item.base_url),
        coerceText(item.site_password),
        coerceText(item.category),
      ].filter((v, idx) => idx < 2 || Boolean(v)).join("----");
    }
    return [
      email,
      coerceText(item.password),
      coerceText(item.imap_host || item.pop3_host),
      coerceText(item.mode || "auto"),
      coerceText(item.category),
    ].filter((v, idx) => idx < 3 || Boolean(v)).join("----");
  }

  function buildSub2ApiDataAccount(item = {}, index = 0) {
    if (item && typeof item === "object" && coerceText(item.platform) && coerceText(item.type) && item.credentials && typeof item.credentials === "object") {
      return item;
    }
    const auth = item?.auth_file || item?.auth_json || item || {};
    const tokens = auth?.tokens && typeof auth.tokens === "object" ? auth.tokens : {};
    const accessToken = coerceText(auth.access_token || auth.accessToken || tokens.access_token || item?.access_token);
    const refreshToken = coerceText(auth.refresh_token || auth.refreshToken || tokens.refresh_token || item?.refresh_token);
    const idToken = coerceText(auth.id_token || auth.idToken || tokens.id_token || item?.id_token);
    const accountId = coerceText(auth.chatgpt_account_id || auth.account_id || tokens.account_id || item?.account_id);
    const email = coerceText(auth.email || item?.email);
    const credentials = {};
    if (accessToken) credentials.access_token = accessToken;
    if (refreshToken) credentials.refresh_token = refreshToken;
    if (idToken) credentials.id_token = idToken;
    if (accountId) credentials.chatgpt_account_id = accountId;
    if (email) credentials.email = email;
    return {
      name: coerceText(item?.name || auth.name || email) || `account-${index + 1}`,
      platform: "openai",
      type: "oauth",
      credentials: Object.keys(credentials).length ? credentials : auth,
      concurrency: 10,
      priority: 1,
    };
  }

  function formatItemsForPool(items = [], format = "txt-lines") {
    const rows = Array.isArray(items) ? items : [];
    const fmt = coerceText(format || "txt-lines").toLowerCase();
    if (fmt === "txt-lines") {
      return rows.map((row) => (typeof row === "string" ? row : formatAccountLine(row))).filter(Boolean).join("\n");
    }
    if (fmt === "sub2api") {
      return JSON.stringify({
        data: {
          type: "sub2api-data",
          version: 1,
          exported_at: new Date().toISOString().replace(/\.\d{3}Z$/, "Z"),
          proxies: [],
          accounts: rows.map((item, idx) => buildSub2ApiDataAccount(item, idx)),
        },
        skip_default_group_bind: false,
        group_ids: [],
      }, null, 2);
    }
    if (fmt === "cpa") {
      return JSON.stringify(
        rows.map((item) => item?.auth_file || item?.auth_json || item),
        null,
        2,
      );
    }
    return JSON.stringify({ format: fmt || "json-items", count: rows.length, items: rows }, null, 2);
  }

  const api = {
    SETTINGS_KEY,
    ALLOWED_PALETTES,
    ALLOWED_DESIGNS,
    ALLOWED_FONTS,
    DEFAULT_APPEARANCE,
    DEFAULT_MAIL_PROVIDERS,
    createDefaultSettings,
    normalizeSettings,
    normalizeTarget,
    normalizeCfAccount,
    loadSettings,
    saveSettings,
    applyAppearanceToDocument,
    syncLegacyScopedSettings,
    formatAccountLine,
    formatItemsForPool,
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (rootScope) {
    rootScope.GAM = rootScope.GAM || {};
    rootScope.GAM.userSettings = api;
  }
}(typeof window !== "undefined" ? window : globalThis));
