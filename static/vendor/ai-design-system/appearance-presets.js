export const DEFAULT_FONT_STOPS = Object.freeze([
  { value: 14, label: "小" },
  { value: 15, label: "标准" },
  { value: 16, label: "大" },
  { value: 17, label: "特大" },
]);

export const DEFAULT_FONT_SIZE_STOPS = DEFAULT_FONT_STOPS;

export const DEFAULT_DENSITIES = Object.freeze([
  { value: "comfortable", label: "舒适", description: "均衡舒展留白" },
  { value: "compact", label: "紧凑", description: "高密多行视野" },
]);

export const DEFAULT_DESIGNS = Object.freeze([
  { value: "base", label: "静序 · 纯平工作台", description: "零阴影纯平色块分区、1px 发丝边框与高可读极简工作台" },
  { value: "ios", label: "液态 · 玻璃", description: "原生流体折射镜片、悬浮双岛与宽椭圆胶囊" },
  { value: "material", label: "彩阶 · 质感层级", description: "无硬框色调分层、胶囊指示器与柔和浮影" },
  { value: "glass", label: "霜降 · 冰川", description: "冷调霜透磨砂、1px 冰晶/黑金微光描边与克制浮层" },
  { value: "geist", label: "墨界 · 简约黑白", description: "纯黑白高反差、零阴影硬描边与 80px 等宽工程网格" },
  { value: "carbon", label: "格构 · 工业蓝图", description: "绝对直角、底划线输入与深黑顶栏高密网格" },
  { value: "atelier", label: "织光 · 柔光展陈", description: "舒展字阶、漫射光晕与轻柔展陈卡片" },
  { value: "astryx", label: "素构 · 温润纸墨", description: "宣纸微纹、衬线展示大标题与朱印按压质感" },
  { value: "brutal", label: "波普 · 粗野扁平", description: "2px 纯黑实线边框、零模糊硬偏移阴影与高饱和撞色平面" },
  { value: "nexus", label: "玄枢 · 商业中台", description: "浅灰石面、玄炭墨主色、高密经营数据表与沉稳垂直中台" },
  { value: "bento", label: "便当 · 柔影卡片", description: "暖白大圆角便当盒网格、柔和漫射投影与 SaaS 卡片分区" },
  { value: "obsidian", label: "曜石 · 极光终端", description: "锐利控制台边角、微光极光描边与纯黑高对比终端表面" },
]);

export const DEFAULT_PALETTES = Object.freeze([
  { value: "vermilion", label: "朱砂红", swatch: "#B83828" },
  { value: "ios", label: "晴空蓝", swatch: "#007AFF" },
  { value: "black-gold", label: "鎏金", swatch: "#D4AF37" },
  { value: "jade", label: "翡翠绿", swatch: "#35765D" },
  { value: "iris", label: "暮紫", swatch: "#675BB2" },
  { value: "neutral-black", label: "炭墨", swatch: "#282828" },
]);

export const ALL_PALETTES = Object.freeze([
  ...DEFAULT_PALETTES,
  { value: "google", label: "彩阶蓝", swatch: "#0B57D0" },
  { value: "glacier", label: "冰川蓝", swatch: "#0E63E5" },
  { value: "liquid-glass", label: "液态琉璃", swatch: "#0B66E4" },
  { value: "cobalt", label: "深海钴蓝", swatch: "#355AE8" },
  { value: "bento", label: "便当暖白", swatch: "#4F46E5" },
  { value: "obsidian", label: "曜石极光", swatch: "#A78BFA" },
  { value: "wasteland-industrial", label: "废土工业", swatch: "#C45109" },
  { value: "nexus", label: "玄枢炭墨", swatch: "#282828" },
  { value: "pop", label: "波普撞色", swatch: "#FFD400" },
  { value: "mineral", label: "烟岚石青", swatch: "#355A66" },
  { value: "dream-pink", label: "梦境粉", swatch: "#C84B82" },
  { value: "powder-blue", label: "粉末天青", swatch: "#2B6CB0" },
  { value: "yellow-violet", label: "黄紫", swatch: "#6B46C1" },
  { value: "workspace", label: "工作区", swatch: "#2563EB" },
  { value: "warm", label: "暖陶纸感", swatch: "#B45309" },
  { value: "default", label: "默认配色", swatch: "#2F54EB" },
]);

export const DEFAULT_FONTS = Object.freeze([
  {
    value: "geist",
    label: "现代",
    sample: "Aa",
    family: "'Geist Variable', 'Noto Sans SC Variable', sans-serif",
  },
  {
    value: "noto-serif",
    label: "衬线",
    sample: "文",
    family: "'Noto Serif SC Variable', serif",
  },
  {
    value: "plex-mono",
    label: "等宽",
    sample: "01",
    family: "'IBM Plex Mono', 'Noto Sans SC Variable', monospace",
  },
]);

export const ALL_FONTS = Object.freeze([
  ...DEFAULT_FONTS,
  {
    value: "system",
    label: "系统原生",
    sample: "Aa",
    family: "'Segoe UI', 'PingFang SC', 'Microsoft YaHei UI', sans-serif",
  },
  {
    value: "manrope",
    label: "几何人文",
    sample: "Aa",
    family: "'Manrope Variable', 'Noto Sans SC Variable', sans-serif",
  },
  {
    value: "noto-sans",
    label: "思源黑体",
    sample: "黑",
    family: "'Noto Sans SC Variable', sans-serif",
  },
  {
    value: "wenkai",
    label: "霞鹜文楷",
    sample: "楷",
    family: "'LXGW WenKai', 'Noto Serif SC Variable', serif",
  },
  {
    value: "space-grotesk",
    label: "科技几何",
    sample: "Sg",
    family: "'Space Grotesk Variable', 'Noto Sans SC Variable', sans-serif",
  },
  {
    value: "fraunces",
    label: "展示衬线",
    sample: "Fr",
    family: "'Fraunces Variable', 'Noto Serif SC Variable', serif",
  },
]);

export const DEFAULT_DECORATIONS = Object.freeze([
  { value: "none", label: "无装饰", description: "纯净平面表面" },
  { value: "gradient", label: "渐变封面", description: "柔和氛围色域光晕" },
  { value: "fluted", label: "棱纹玻璃", description: "长虹玻璃纵向折射纹理" },
  { value: "grid", label: "工作网格", description: "精密工程坐标格纹" },
  { value: "paper", label: "微纤维纸纹", description: "宣纸自然纤维肌理" },
  { value: "brushed", label: "拉丝金属", description: "工业拉丝钢面质感" },
  { value: "halftone", label: "半色调网点", description: "波普印刷网点肌理" },
]);

export const THEME_PACKS = Object.freeze({
  liquid: Object.freeze({
    id: "liquid",
    label: "液态 · 玻璃",
    badge: "液态玻璃",
    description: "流体折射镜片、霜透磨砂与深空黑金双态玻璃",
    design: "ios",
    palette: "ios",
    mode: "light",
    material: "liquid",
    glassVariant: "clear",
    transparency: 56,
    decoration: "gradient",
    font: "system",
    headingFont: "system",
    buttonFeel: "standard",
    motion: "soft",
    density: "comfortable",
    swatches: ["#e3f0ff", "#007aff", "#081224", "#38a3ff"],
  }),
  frost: Object.freeze({
    id: "frost",
    label: "霜降 · 冰川",
    badge: "冰川琉璃",
    description: "冷调霜透磨砂玻璃与 1px 冰晶高光棱线",
    design: "glass",
    palette: "glacier",
    mode: "light",
    material: "glass",
    glassVariant: "clear",
    transparency: 68,
    decoration: "fluted",
    font: "geist",
    headingFont: "geist",
    buttonFeel: "standard",
    motion: "soft",
    density: "comfortable",
    swatches: ["#eef5fc", "#0e63e5", "#091120", "#5cb2ff"],
  }),
  "frost-gold": Object.freeze({
    id: "frost-gold",
    label: "霜降 · 黑金",
    badge: "黑金奢曜",
    description: "深邃曜石霜透玻璃搭配 24K 香槟金棱线折射光泽",
    design: "glass",
    palette: "black-gold",
    mode: "dark",
    previewDarkLock: true,
    material: "glass",
    glassVariant: "regular",
    transparency: 68,
    decoration: "brushed",
    font: "geist",
    headingFont: "geist",
    buttonFeel: "standard",
    motion: "soft",
    density: "comfortable",
    swatches: ["#f7f4ec", "#b88928", "#0b0a08", "#e2be68"],
  }),
  ink: Object.freeze({
    id: "ink",
    label: "墨界 · 极简工程",
    badge: "极简工程",
    description: "纯白工程网格、锐角发丝边框与零阴影极简工作台",
    design: "geist",
    palette: "neutral-black",
    mode: "light",
    material: "solid",
    glassVariant: "regular",
    decoration: "grid",
    font: "geist",
    headingFont: "geist",
    buttonFeel: "flat",
    motion: "crisp",
    density: "compact",
    swatches: ["#ffffff", "#111111", "#09090b", "#f4f4f6"],
  }),
  wasteland: Object.freeze({
    id: "wasteland",
    label: "废土 · 工业重工",
    badge: "废土工业",
    description: "冷硬钢灰蓝图与高危琥珀警示的等宽工程控制台",
    design: "carbon",
    palette: "wasteland-industrial",
    mode: "dark",
    material: "solid",
    glassVariant: "regular",
    decoration: "none",
    font: "plex-mono",
    headingFont: "space-grotesk",
    buttonFeel: "flat",
    motion: "crisp",
    density: "compact",
    swatches: ["#eceff2", "#c45109", "#0b0e12", "#f59e0b"],
  }),
  tonal: Object.freeze({
    id: "tonal",
    label: "彩阶 · 质感层级",
    badge: "彩阶质感",
    description: "色调分层无硬框卡片、胶囊高亮与柔和浮影",
    design: "material",
    palette: "google",
    mode: "light",
    material: "solid",
    glassVariant: "regular",
    decoration: "none",
    font: "manrope",
    headingFont: "manrope",
    buttonFeel: "standard",
    motion: "standard",
    density: "comfortable",
    swatches: ["#f0f4f9", "#0b57d0", "#131314", "#a8c7fa"],
  }),
  paper: Object.freeze({
    id: "paper",
    label: "素构 · 温润纸墨",
    badge: "温润纸墨",
    description: "宣纸微纹、衬线展示大标题与朱印夜读双态质感",
    design: "astryx",
    palette: "vermilion",
    mode: "light",
    material: "solid",
    glassVariant: "regular",
    decoration: "paper",
    font: "noto-sans",
    headingFont: "noto-serif",
    buttonFeel: "stamp",
    motion: "crisp",
    density: "comfortable",
    swatches: ["#f6f2eb", "#b83828", "#161311", "#e37e6b"],
  }),
  atelier: Object.freeze({
    id: "atelier",
    label: "织光 · 柔光展陈",
    badge: "柔光展陈",
    description: "舒展字阶、漫射光晕与轻柔展陈卡片",
    design: "atelier",
    palette: "iris",
    mode: "light",
    material: "solid",
    glassVariant: "regular",
    decoration: "gradient",
    font: "manrope",
    headingFont: "fraunces",
    buttonFeel: "tactile",
    motion: "soft",
    density: "comfortable",
    swatches: ["#f7f6fb", "#675bb2", "#110f1a", "#c4b9ee"],
  }),
  pop: Object.freeze({
    id: "pop",
    label: "波普 · 粗野扁平",
    badge: "波普扁平",
    description: "2px 实线边框、明黄撞色与硬偏移阴影",
    design: "brutal",
    palette: "pop",
    mode: "light",
    material: "solid",
    glassVariant: "regular",
    decoration: "none",
    font: "space-grotesk",
    headingFont: "space-grotesk",
    buttonFeel: "stamp",
    motion: "crisp",
    density: "comfortable",
    swatches: ["#fffdf5", "#ffd400", "#121212", "#ffd400"],
  }),
  nexus: Object.freeze({
    id: "nexus",
    label: "玄枢 · 商业中台",
    badge: "商业中台",
    description: "石面灰阶与玄炭墨主色打造高密沉稳经营驾驶舱",
    design: "nexus",
    palette: "nexus",
    mode: "light",
    material: "solid",
    glassVariant: "regular",
    decoration: "none",
    font: "geist",
    headingFont: "geist",
    buttonFeel: "standard",
    motion: "crisp",
    density: "compact",
    swatches: ["#f1f2f4", "#282828", "#121316", "#e6e6e6"],
  }),
  bento: Object.freeze({
    id: "bento",
    label: "便当 · 柔影卡片",
    badge: "便当柔影",
    description: "现代 SaaS 暖白大圆角便当盒布局与暖炭深色双态",
    design: "bento",
    palette: "bento",
    mode: "light",
    material: "solid",
    glassVariant: "regular",
    decoration: "none",
    font: "geist",
    headingFont: "manrope",
    buttonFeel: "standard",
    motion: "soft",
    density: "comfortable",
    swatches: ["#faf7f2", "#4f46e5", "#141210", "#818cf8"],
  }),
  obsidian: Object.freeze({
    id: "obsidian",
    label: "曜石 · 极光终端",
    badge: "曜石极光",
    description: "银白日间开发台与纯黑 OLED 紫青极光描边双态",
    design: "obsidian",
    palette: "obsidian",
    mode: "dark",
    material: "frosted",
    glassVariant: "regular",
    transparency: 76,
    decoration: "gradient",
    font: "plex-mono",
    headingFont: "space-grotesk",
    buttonFeel: "flat",
    motion: "crisp",
    density: "compact",
    swatches: ["#f3f5f9", "#6d28d9", "#000000", "#a78bfa"],
  }),
  base: Object.freeze({
    id: "base",
    label: "静序 · 纯平工作台",
    badge: "纯平基线",
    description: "零阴影纯平色块分区、1px 发丝边框与高可读极简工作台",
    design: "base",
    palette: "default",
    mode: "light",
    material: "solid",
    glassVariant: "regular",
    decoration: "none",
    font: "manrope",
    headingFont: "manrope",
    buttonFeel: "standard",
    motion: "standard",
    density: "comfortable",
    swatches: ["#f7f8fa", "#18191c", "#0c1018", "#f2f5fa"],
  }),
});

export const THEME_PACK_LIST = Object.freeze(Object.values(THEME_PACKS));

export const LEGACY_THEME_PACK_ALIASES = Object.freeze({
  "ios-liquid-glass": "liquid",
  "ios-liquid-dark": "liquid",
  "liquid-glass": "frost",
  "liquid-glacier": "frost",
  "liquid-glacier-dark": "frost",
  "bundle-liquid-glass": "frost",
  "bundle-black-gold": "frost-gold",
  "liquid-black-gold": "frost-gold",
  "black-gold": "frost-gold",
  clarity: "ink",
  "swiss-minimal": "ink",
  "bundle-swiss": "ink",
  geist: "ink",
  "geist-dark": "ink",
  "wasteland-industrial": "wasteland",
  "bundle-industrial": "wasteland",
  grid: "wasteland",
  "carbon-blueprint": "wasteland",
  "google-m3-light": "tonal",
  "google-m3-dark": "tonal",
  "vermilion-paper": "paper",
  "bundle-vermilion": "paper",
  "bundle-mineral": "paper",
  "astryx-mineral": "paper",
  "astryx-jade": "paper",
  "atelier-soft": "atelier",
  "atelier-iris": "atelier",
  "pop-brutal": "pop",
  "nexus-console": "nexus",
  "bento-saas": "bento",
  "obsidian-oled": "obsidian",
});

export function resolveThemePack(idOrAlias) {
  if (typeof idOrAlias !== "string") return undefined;
  const key = idOrAlias.trim().toLowerCase();
  if (!key) return undefined;
  if (Object.hasOwn(THEME_PACKS, key)) return THEME_PACKS[key];
  const mapped = LEGACY_THEME_PACK_ALIASES[key];
  return mapped ? THEME_PACKS[mapped] : undefined;
}

export const THEME_PRESETS = Object.freeze(
  Object.fromEntries(
    Object.entries(THEME_PACKS).map(([key, pack]) => [
      key,
      Object.freeze({
        ...(pack.mode === "dark" ? { mode: "dark" } : {}),
        design: pack.design,
        palette: pack.palette,
        material: pack.material,
        glassVariant: pack.glassVariant,
        ...(pack.transparency !== undefined ? { transparency: pack.transparency } : {}),
        decoration: pack.decoration,
        font: pack.font,
        headingFont: pack.headingFont,
        buttonFeel: pack.buttonFeel,
        motion: pack.motion,
        density: pack.density,
      }),
    ]),
  ),
);

export const CURATED_THEME_PACK_IDS = Object.freeze([
  "paper",
  "liquid",
  "frost-gold",
  "ink",
]);

function packToBundle(pack) {
  return Object.freeze({
    id: pack.id,
    packId: pack.id,
    label: pack.label,
    badge: pack.badge,
    description: pack.description,
    design: pack.design,
    palette: pack.palette,
    mode: pack.mode,
    ...(pack.previewDarkLock ? { previewDarkLock: true } : {}),
    material: pack.material,
    glassVariant: pack.glassVariant,
    ...(pack.transparency !== undefined ? { transparency: pack.transparency } : {}),
    decoration: pack.decoration,
    font: pack.font,
    headingFont: pack.headingFont,
    buttonFeel: pack.buttonFeel,
    motion: pack.motion,
    density: pack.density,
    swatches: pack.swatches,
  });
}

export const ALL_BUNDLES = Object.freeze(THEME_PACK_LIST.map(packToBundle));

export const DEFAULT_BUNDLES = Object.freeze(
  CURATED_THEME_PACK_IDS.map((id) => packToBundle(THEME_PACKS[id])),
);

export const EXTENDED_BUNDLES = Object.freeze(
  ALL_BUNDLES.filter((bundle) => !CURATED_THEME_PACK_IDS.includes(bundle.id)),
);

export const APPEARANCE_TAB_ORDER = Object.freeze([
  { id: "theme", label: "主题" },
  { id: "style", label: "风格" },
  { id: "typography", label: "字体" },
]);

export const APPEARANCE_MODE_CARDS = Object.freeze([
  {
    value: "light",
    label: "浅色模式",
    sub: "通透明亮",
    bg: "#f3f6fb",
    surface: "#ffffff",
    rail: "#e2e8f0",
    accent: "#0e63e5",
    line: "#334155",
  },
  {
    value: "dark",
    label: "深色模式",
    sub: "低眩护眼",
    bg: "#0e1118",
    surface: "#1a1f2c",
    rail: "#262d3d",
    accent: "#d4af37",
    line: "#cbd5e1",
  },
]);

export function resolveAppearanceBundlePreview(bundle, previewMode) {
  if (bundle.preview) return bundle.preview;
  const darkLocked = Boolean(bundle.previewDarkLock || bundle.id === "frost-gold" || bundle.packId === "frost-gold");
  const effectiveMode = darkLocked
    ? "dark"
    : previewMode === "light" || previewMode === "dark"
      ? previewMode
      : bundle.mode;
  const isDark = effectiveMode === "dark";
  const hasDualSwatches = Array.isArray(bundle.swatches) && bundle.swatches.length >= 4;
  const bg =
    (isDark && hasDualSwatches ? bundle.swatches[2] : bundle.swatches?.[0]) ??
    (isDark ? "#0d111a" : "#eff5fc");
  const accent =
    (isDark && hasDualSwatches ? bundle.swatches[3] : bundle.swatches?.[1]) ??
    (isDark ? "#5cb2ff" : "#0e63e5");
  return {
    bg,
    surface: isDark ? "rgba(255,255,255,0.09)" : "rgba(255,255,255,0.86)",
    accent,
    text: isDark ? "#f1f5f9" : "#1e293b",
    border: isDark ? "rgba(255,255,255,0.16)" : "rgba(15,23,42,0.12)",
    glass: Boolean(
      bundle.design === "glass" ||
        bundle.design === "ios" ||
        bundle.design === "obsidian" ||
        bundle.material === "liquid" ||
        bundle.material === "glass" ||
        bundle.material === "frosted",
    ),
  };
}

let themeSwitchToken = 0;
let inThemeCallback = false;

export function suppressThemeSwitchTransitions(targetRoot) {
  if (typeof document === "undefined") return () => {};
  const root = targetRoot ?? document.documentElement;
  if (!root?.dataset) return () => {};
  const token = ++themeSwitchToken;
  root.dataset.uiThemeSwitching = "true";
  const clear = () => {
    if (themeSwitchToken === token && root?.dataset) {
      delete root.dataset.uiThemeSwitching;
    }
  };
  if (typeof requestAnimationFrame === "function") {
    requestAnimationFrame(() => {
      requestAnimationFrame(clear);
    });
  } else {
    setTimeout(clear, 32);
  }
  return clear;
}

export function withThemeTransition(applyTheme) {
  if (typeof applyTheme !== "function") return;
  if (typeof document === "undefined" || inThemeCallback) {
    applyTheme();
    return;
  }
  const root = document.documentElement;
  const token = ++themeSwitchToken;
  const clearSwitching = () => {
    if (typeof requestAnimationFrame === "function") {
      requestAnimationFrame(() => {
        requestAnimationFrame(() => {
          if (themeSwitchToken === token && root?.dataset) {
            delete root.dataset.uiThemeSwitching;
          }
        });
      });
    } else if (themeSwitchToken === token && root?.dataset) {
      delete root.dataset.uiThemeSwitching;
    }
  };
  const runApply = () => {
    inThemeCallback = true;
    try {
      applyTheme();
    } finally {
      inThemeCallback = false;
    }
  };
  const reduce =
    typeof window !== "undefined" && typeof window.matchMedia === "function"
      ? window.matchMedia("(prefers-reduced-motion: reduce)")
      : null;
  if (root?.dataset) root.dataset.uiThemeSwitching = "true";
  if (typeof document.startViewTransition === "function" && !reduce?.matches) {
    try {
      const transition = document.startViewTransition(runApply);
      transition?.ready?.catch?.(() => {});
      Promise.resolve(transition?.finished)
        .catch(() => {})
        .finally(clearSwitching);
      return;
    } catch {
      // Fall through to synchronous fallback when ViewTransition cannot start
    }
  }
  try {
    runApply();
    if (root) void root.offsetHeight;
  } finally {
    clearSwitching();
  }
}

export function applyAppearanceToRoot(state = {}, root, options = {}) {
  const el = root ?? (typeof document !== "undefined" ? document.documentElement : null);
  if (!el || typeof el.setAttribute !== "function") return null;

  const commit = () => {
    const resolvedMode =
      state.mode === "system"
        ? typeof window !== "undefined" &&
          typeof window.matchMedia === "function" &&
          window.matchMedia("(prefers-color-scheme: dark)").matches
          ? "dark"
          : "light"
        : state.mode;

    if (resolvedMode === "light" || resolvedMode === "dark") {
      el.setAttribute("data-ui-mode", resolvedMode);
      el.setAttribute("data-theme", resolvedMode);
      if (state.mode === "system") {
        el.setAttribute("data-ui-mode-pref", "system");
      } else {
        el.setAttribute("data-ui-mode-pref", resolvedMode);
      }
      if (el.classList && typeof el.classList.toggle === "function") {
        el.classList.toggle("dark", resolvedMode === "dark");
      }
      if (el.style) {
        el.style.colorScheme = resolvedMode;
      }
      if (options.syncThemeColor !== false && typeof document !== "undefined") {
        const meta = document.querySelector?.('meta[name="theme-color"]');
        if (meta) {
          meta.setAttribute(
            "content",
            options.themeColor ?? (resolvedMode === "dark" ? "#0c1018" : "#ffffff"),
          );
        }
      }
    }
    if (state.design) el.setAttribute("data-ui-design", state.design);
    if (state.palette) {
      el.setAttribute("data-palette", state.palette);
      el.setAttribute("data-ui-palette", state.palette);
    }
    if (state.density) el.setAttribute("data-ui-density", state.density);
    if (state.font) el.setAttribute("data-ui-font", state.font);
    if (state.headingFont !== undefined) {
      if (state.headingFont) el.setAttribute("data-ui-heading-font", state.headingFont);
      else el.removeAttribute?.("data-ui-heading-font");
    }
    if (state.material) el.setAttribute("data-ui-material", state.material);
    if (state.glassVariant) {
      el.setAttribute("data-ui-glass", state.glassVariant);
      el.setAttribute("data-ui-glass-variant", state.glassVariant);
    }
    if (state.transparency !== undefined && Number.isFinite(state.transparency) && el.style) {
      const clampedTransparency = Math.max(0, Math.min(100, Math.round(state.transparency)));
      el.style.setProperty("--ui-glass-tint", `${100 - clampedTransparency}%`);
    }
    if (state.decoration) el.setAttribute("data-ui-decoration", state.decoration);
    if (state.buttonFeel) el.setAttribute("data-ui-button-feel", state.buttonFeel);
    if (state.motion) el.setAttribute("data-ui-motion", state.motion);
    if (state.pack !== undefined) {
      if (state.pack) el.setAttribute("data-ui-pack", state.pack);
      else el.removeAttribute?.("data-ui-pack");
    }
    if (state.fontSize !== undefined && Number.isFinite(state.fontSize) && el.style) {
      const px = Math.max(13, Math.min(19, Math.round(state.fontSize)));
      el.style.fontSize = `${px}px`;
      el.style.setProperty("--ui-root-font-size", `${px}px`);
    }
  };

  if (options.transition) {
    withThemeTransition(commit);
  } else {
    commit();
  }
  return el;
}

export function formatAppearanceFontSizeTag(value, stops = DEFAULT_FONT_STOPS) {
  const exact = stops.find((s) => s.value === value);
  if (exact) return exact.label;
  if (value <= 13) return "极小";
  if (value === 15) return "略小";
  if (value >= 19) return "特大";
  return `${value}px`;
}

export function normalizeAppearanceFontMetrics({
  fontSize = 16,
  defaultFontSize = 16,
  minFontSize = 13,
  maxFontSize = 19,
  fontSizeStep = 1,
} = {}) {
  const hasBounds = Number.isFinite(minFontSize) && Number.isFinite(maxFontSize);
  const safeMin = hasBounds ? Math.min(minFontSize, maxFontSize) : 13;
  const safeMax = hasBounds ? Math.max(minFontSize, maxFontSize) : 19;
  const safeStep = Number.isFinite(fontSizeStep) && fontSizeStep > 0 ? fontSizeStep : 1;
  const rawDefault = Number.isFinite(defaultFontSize) ? defaultFontSize : 16;
  const safeDefaultSize = Math.max(safeMin, Math.min(safeMax, Math.round(rawDefault)));
  const rawSize = Number.isFinite(fontSize) ? fontSize : safeDefaultSize;
  const safeSize = Math.max(safeMin, Math.min(safeMax, Math.round(rawSize)));
  const rangeSpan = Math.max(1, safeMax - safeMin);
  const fillPercent = ((safeSize - safeMin) / rangeSpan) * 100;
  const tickCount = Math.max(2, Math.floor(rangeSpan / safeStep) + 1);
  return {
    safeMin,
    safeMax,
    safeStep,
    safeDefaultSize,
    safeSize,
    rangeSpan,
    fillPercent,
    tickCount,
  };
}

export const THEME_EDITOR_DEFAULTS = Object.freeze({
  canvas: "#ffffff",
  sidebar: "#f4f4f5",
  surface: "#ffffff",
  text: "#18181b",
  accent: "#18181b",
  border: "#e4e4e7",
});

export const THEME_EDITOR_PRESETS = Object.freeze([
  Object.freeze({
    id: "ink",
    label: "墨界 Ink",
    swatch: THEME_EDITOR_DEFAULTS.accent,
    tokens: Object.freeze({ ...THEME_EDITOR_DEFAULTS }),
  }),
  Object.freeze({
    id: "paper",
    label: "宣纸 Paper",
    swatch: "#8c6d46",
    tokens: Object.freeze({
      canvas: "#f8f5ef",
      sidebar: "#efe9de",
      surface: "#fffdf9",
      text: "#2c241b",
      accent: "#8c6d46",
      border: "#e2d8c8",
    }),
  }),
  Object.freeze({
    id: "frost-gold",
    label: "霜降黑金",
    swatch: "#d9b65b",
    tokens: Object.freeze({
      canvas: "#0d1016",
      sidebar: "#131722",
      surface: "#181d2b",
      text: "#eef2f8",
      accent: "#d9b65b",
      border: "#2a3142",
    }),
  }),
  Object.freeze({
    id: "liquid",
    label: "液态晴空",
    swatch: "#0ea5e9",
    tokens: Object.freeze({
      canvas: "#f4f8fc",
      sidebar: "#eaf2fa",
      surface: THEME_EDITOR_DEFAULTS.surface,
      text: "#0f172a",
      accent: "#0ea5e9",
      border: "#d6e4f0",
    }),
  }),
  Object.freeze({
    id: "matcha",
    label: "抹茶竹韵",
    swatch: "#2f6f4e",
    tokens: Object.freeze({
      canvas: "#f4f7f4",
      sidebar: "#e8efe9",
      surface: THEME_EDITOR_DEFAULTS.surface,
      text: "#1c2a22",
      accent: "#2f6f4e",
      border: "#d2dfd6",
    }),
  }),
]);
