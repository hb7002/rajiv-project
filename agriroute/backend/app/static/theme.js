"use strict";

// Loaded in <head> before the page is drawn, so the saved colours never flash.
window.AgriTheme = (() => {
  const KEY = "agriroute.theme";
  const root = document.documentElement;
  const SUN = "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.4 1.4m11.2 11.2L19 19M19 5l-1.4 1.4M6.4 17.6 5 19";
  const MOON = "M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z";
  const buttons = [];

  function get() {
    return root.dataset.theme === "dark" ? "dark" : "light";
  }

  function updateButtons() {
    const isDark = get() === "dark";
    const label = window.AgriI18n.t(isDark ? "Light" : "Dark");
    for (const button of buttons) {
      button.querySelector("path").setAttribute("d", isDark ? SUN : MOON);
      button.querySelector("span").textContent = label;
      button.setAttribute("aria-label", label);
    }
  }

  function set(theme) {
    root.dataset.theme = theme;
    try { localStorage.setItem(KEY, theme); } catch {}
    updateButtons();
    document.dispatchEvent(new Event("themechange"));
  }

  function addButtons() {
    for (const place of document.querySelectorAll(".agri-header-actions,.bulletin-mobile-header > div,.agri-entry-actions")) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "theme-switch";
      button.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path/></svg><span></span>';
      button.onclick = () => set(get() === "dark" ? "light" : "dark");
      place.querySelector(".agri-language-choice").after(button);
      buttons.push(button);
    }
    updateButtons();
  }

  try { root.dataset.theme = localStorage.getItem(KEY) === "dark" ? "dark" : "light"; } catch {}
  document.addEventListener("DOMContentLoaded", addButtons);
  return { get, set };
})();
