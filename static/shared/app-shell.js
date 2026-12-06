(function initAppShell() {
  const CORE_MODULES = [
    { key: "inbox", href: "/", icon: "✓", label: "收件箱" },
    { key: "mailboxes", href: "/mailboxes.html", icon: "✉", label: "邮箱管理" },
    { key: "subscriptions", href: "/accounts.html", icon: "◎", label: "订阅管理" },
    { key: "warehouse", href: "/warehouse.html", icon: "→", label: "CPA 仓管" },
    { key: "refresh", href: "/refresh.html", icon: "↻", label: "凭证刷新" },
    { key: "converter", href: "/converter.html", icon: "⇄", label: "Session 转换" },
    { key: "dashboard", href: "/dashboard.html", icon: "▣", label: "仪表盘" },
    { key: "cf", href: "/cf.html", icon: "☁", label: "CF 舰队" },
    { key: "settings", href: "/settings.html", icon: "⚙", label: "设置" },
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
    cf: "CF 舰队",
    settings: "设置",
  };

  function renderLinks(container, modules, currentKey) {
    if (!container) return;
    container.innerHTML = modules.map((item) => {
      const active = item.key === currentKey;
      const current = active ? ' aria-current="page"' : "";
      const className = active ? "module-tab active" : "module-tab";
      return `
        <a class="${className}" href="${item.href}"${current}>
          <span>${item.icon}</span>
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
