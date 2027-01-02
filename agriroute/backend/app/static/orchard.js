"use strict";

// Moving background: drifting leaves and grains, the Overview photos and the menu highlight.
// Everything stays still only when the device itself asks for reduced motion.
(() => {
  const stayStill = matchMedia("(prefers-reduced-motion: reduce)");
  const field = document.querySelector(".orchard");

  // Every second item is styled as a golden grain in design.css.
  function addLeaves(count, place) {
    for (let n = 0; n < count; n++) {
      const leaf = document.createElement("i");
      const { left, top, size, delay, time } = place(n);
      leaf.style.left = left + "%";
      leaf.style.top = top + "%";
      leaf.style.setProperty("--size", size + "px");
      leaf.style.animationDelay = -delay + "s";
      leaf.style.animationDuration = time + "s";
      field.append(leaf);
    }
  }
  if (field) {
    addLeaves(26, n => ({ left: n * 37 % 103, top: n * 63 % 101, size: 7 + n % 6 * 6, delay: n * 3, time: 13 + n % 7 * 2 }));
    addLeaves(22, n => ({ left: (n * 29 + 11) % 101, top: (n * 47 + 9) % 99, size: 12 + n % 5 * 6, delay: n * 4, time: 14 + n % 6 * 2 }));
  }

  // Overview: show the next photo every 7 seconds, but never while the farmer is filling the form.
  function changePhotos() {
    const photos = [...document.querySelectorAll(".scenes .growers")];
    const form = document.querySelector("#recommend");
    if (photos.length < 2 || stayStill.matches) return;
    for (const photo of photos.filter(p => p.dataset.src)) {
      photo.sizes = "100vw";
      photo.srcset = photo.dataset.src + "-small.webp 1100w, " + photo.dataset.src + ".webp 2000w";
    }
    let current = 0, filling = false;
    form.addEventListener("focusin", () => { filling = true; });
    form.addEventListener("focusout", () => { filling = false; });
    setInterval(() => {
      const next = (current + 1) % photos.length;
      if (filling || document.hidden || !photos[next].naturalWidth) return;
      photos[current].classList.remove("on");
      photos[next].classList.add("on");
      current = next;
    }, 7000);
  }
  if (document.body.dataset.page === "dashboard") setTimeout(changePhotos, 600);

  // Slide the menu highlight from the previous page to this one.
  const KEY = "agriroute.activeView";
  function moveHighlight() {
    const page = document.body.dataset.page;
    let previous;
    try {
      previous = sessionStorage.getItem(KEY);
      sessionStorage.setItem(KEY, page);
    } catch {}
    for (const nav of document.querySelectorAll(".bulletin-nav,.bulletin-bottom-nav")) {
      const current = nav.querySelector('a[aria-current="page"]');
      if (!current) continue;
      current.classList.remove("moving-tab");
      if (!previous || previous === page || stayStill.matches) continue;
      const before = [...nav.querySelectorAll("a")].find(a => a.getAttribute("href") === previous + ".html");
      if (!before || !current.offsetWidth || !before.offsetWidth) continue;
      const start = before.getBoundingClientRect(), end = current.getBoundingClientRect();
      current.style.setProperty("--nav-offset", (start.left - end.left) + "px");
      current.style.setProperty("--nav-scale", String(start.width / end.width));
      current.classList.add("moving-tab");
    }
  }
  document.addEventListener("DOMContentLoaded", moveHighlight);
  window.addEventListener("pageshow", event => { if (event.persisted) moveHighlight(); });
})();
