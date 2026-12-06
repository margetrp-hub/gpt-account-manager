(function initAppShell() {
  function navSvg(paths) {
    return `<svg class="gam-nav-icon" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
  }

  const CORE_MODULES = [
    { key: "inbox", href: "/", icon: navSvg('<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11Z"/>'), label: "收件箱", group: "mail" },
    { key: "mailboxes", href: "/mailboxes.html", icon: navSvg('<rect width="20" height="16" x="2" y="4" rx="2"/><path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/>'), label: "邮箱管理", group: "mail" },
    { key: "cf", href: "/cf.html", icon: navSvg('<path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/>'), label: "邮箱池配置", group: "mail" },
    { key: "subscriptions", href: "/accounts.html", icon: navSvg('<rect width="20" height="14" x="2" y="5" rx="2"/><line x1="2" x2="22" y1="10" y2="10"/>'), label: "订阅管理", group: "account" },
    { key: "warehouse", href: "/warehouse.html", icon: navSvg('<path d="m7.5 4.27 9 5.15"/><path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/><path d="m3.3 7 8.7 5 8.7-5"/><path d="M12 22V12"/>'), label: "CPA 仓管", group: "account" },
    { key: "refresh", href: "/refresh.html", icon: navSvg('<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/>'), label: "凭证刷新", group: "account" },
    { key: "converter", href: "/converter.html", icon: navSvg('<path d="m16 3 4 4-4 4"/><path d="M20 7H4"/><path d="m8 21-4-4 4-4"/><path d="M4 17h16"/>'), label: "Session 转换", group: "account" },
    { key: "dashboard", href: "/dashboard.html", icon: navSvg('<rect width="7" height="9" x="3" y="3" rx="1"/><rect width="7" height="5" x="14" y="3" rx="1"/><rect width="7" height="9" x="14" y="12" rx="1"/><rect width="7" height="5" x="3" y="16" rx="1"/>'), label: "仪表盘", group: "system" },
    { key: "settings", href: "/settings.html", icon: navSvg('<path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/>'), label: "设置", group: "system" },
  ];

  const PLUGIN_MODULES = [];

  const LINE_LABELS = {
    inbox: "收件箱",
    mailboxes: "邮箱管理",
    subscriptions: "订阅管理",
    subscriptionsPage: "订阅管理页",
    warehouse: "CPA 仓管",
    refresh: "凭证刷新",
    converter: "Session 转换",
    dashboard: "仪表盘",
    cf: "邮箱池配置",
    settings: "设置",
  };

  function renderLinks(container, modules, currentKey) {
    if (!container) return;
    let lastGroup = "";
    container.innerHTML = modules.map((item) => {
      const sep = lastGroup && item.group && item.group !== lastGroup
        ? `<span class="module-tab-sep" aria-hidden="true"></span>`
        : "";
      lastGroup = item.group || lastGroup;
      const active = item.key === currentKey;
      const current = active ? ' aria-current="page"' : "";
      const className = active ? "module-tab active" : "module-tab";
      return `${sep}
        <a class="${className}" href="${item.href}"${current}>
          <span class="module-tab-icon" aria-hidden="true">${item.icon}</span>
          <strong>${item.label}</strong>
        </a>
      `;
    }).join("");
  }

  function applyShell() {
    const body = document.body;
    if (!body) return;
    const current = String(body.dataset.appCurrent || "inbox").toLowerCase();
    const nav = document.querySelector("[data-app-nav]");
    renderLinks(nav, CORE_MODULES, current);
  }

  window.GAM = window.GAM || {};
  window.GAM.appShell = {
    CORE_MODULES,
    PLUGIN_MODULES,
    LINE_LABELS,
    applyShell,
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", applyShell, { once: true });
  } else {
    applyShell();
  }
}());
