(function initAppShell() {
  const CORE_MODULES = [
    { key: "inbox", href: "/", icon: "✓", label: "收件箱", group: "mail" },
    { key: "mailboxes", href: "/mailboxes.html", icon: "✉", label: "邮箱管理", group: "mail" },
    { key: "cf", href: "/cf.html", icon: "⊞", label: "邮箱池配置", group: "mail" },
    { key: "subscriptions", href: "/accounts.html", icon: "◎", label: "订阅管理", group: "account" },
    { key: "warehouse", href: "/warehouse.html", icon: "→", label: "CPA 仓管", group: "account" },
    { key: "refresh", href: "/refresh.html", icon: "↻", label: "凭证刷新", group: "account" },
    { key: "converter", href: "/converter.html", icon: "⇄", label: "Session 转换", group: "account" },
    { key: "dashboard", href: "/dashboard.html", icon: "▣", label: "仪表盘", group: "system" },
    { key: "settings", href: "/settings.html", icon: "⚙", label: "设置", group: "system" },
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
