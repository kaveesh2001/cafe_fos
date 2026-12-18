"use strict";

/*
 * Loaded first on every page except the login page.
 *  1. Any API answer of 401 ("not logged in") sends the browser to the login page.
 *  2. Shows who is logged in + a Log out button in the top bar.
 *  3. Hides the admin pages from cashiers.
 */
(function () {
  const ADMIN_PAGES = ["/dashboard.html", "/manage.html", "/activity.html"];
  const realFetch = window.fetch.bind(window);

  window.fetch = async function (...args) {
    const response = await realFetch(...args);
    if (response.status === 401) window.location.href = "/login.html";
    return response;
  };

  const style = document.createElement("style");
  style.textContent = `
    .topbar nav { align-items: center; }
    .topbar .who { margin-left: 0.75rem; color: #cfe0d9; font-size: 0.9rem; }
    .topbar .logout {
      margin-left: 0.25rem; padding: 0.3rem 0.8rem; font: inherit; font-size: 0.9rem;
      color: #fff; background: transparent; border: 1px solid rgba(255,255,255,0.4);
      border-radius: 999px; cursor: pointer;
    }
    .topbar .logout:hover { background: rgba(255,255,255,0.12); }
    @media (max-width: 640px) {
      .topbar { flex-wrap: wrap; row-gap: 0.4rem; }
      .topbar nav { flex-wrap: wrap; }
    }
  `;
  document.head.append(style);

  async function start() {
    const response = await window.fetch("/api/auth/me");     // 401 -> login page
    if (!response.ok) return;
    const user = await response.json();

    if (user.role !== "admin") {
      if (ADMIN_PAGES.includes(window.location.pathname)) {
        window.location.href = "/";
        return;
      }
      for (const link of document.querySelectorAll(".topbar a")) {
        if (ADMIN_PAGES.includes(link.getAttribute("href"))) link.hidden = true;
      }
    }

    const nav = document.querySelector(".topbar nav");
    const who = document.createElement("span");
    who.className = "who";
    who.textContent = user.username + " (" + user.role + ")";

    const logout = document.createElement("button");
    logout.type = "button";
    logout.className = "logout";
    logout.textContent = "Log out";
    logout.addEventListener("click", async () => {
      await realFetch("/api/auth/logout", { method: "POST" });
      window.location.href = "/login.html";
    });
    nav.append(who, logout);
  }

  start();
})();