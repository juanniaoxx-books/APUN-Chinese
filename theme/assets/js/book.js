/* 数据库系统概念 · 阅读增强脚本
 * - 正文字号调节（A A A，记忆在 localStorage）
 * - 顶部阅读进度条
 * - 插图点击放大
 * - 右下角「回到顶部」小圆钮
 * - 页头「四卷 / 附录」下拉菜单
 * - 左栏「本页目录」的当前小节高亮
 */
(function () {
  "use strict";

  var doc$ = typeof document$ !== "undefined" && document$.subscribe
    ? document$
    : { subscribe: function (fn) { if (document.readyState !== "loading") { fn(); } else { document.addEventListener("DOMContentLoaded", fn); } } };

  var SCALES = [0.94, 1, 1.08];
  var STORE_KEY = "book-scale-index";
  var sidebarTocEntries = [];
  var sidebarTocBound = false;

  function applyScale(idx) {
    var i = Math.max(0, Math.min(SCALES.length - 1, idx));
    document.documentElement.style.setProperty("--book-scale", String(SCALES[i]));
    try { localStorage.setItem(STORE_KEY, String(i)); } catch (e) { /* ignore */ }
    var ctl = document.querySelector(".font-ctl");
    if (ctl) {
      ctl.querySelectorAll(".font-btn").forEach(function (b, k) {
        b.classList.toggle("on", k === i);
        b.setAttribute("aria-pressed", k === i ? "true" : "false");
      });
    }
  }

  function buildFontCtl() {
    if (document.querySelector(".font-ctl")) { return; }
    var ctl = document.createElement("div");
    ctl.className = "font-ctl";
    ctl.setAttribute("role", "group");
    ctl.setAttribute("aria-label", "正文字号");
    ["A", "A", "A"].forEach(function (label, i) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "font-btn";
      b.dataset.i = String(i);
      b.textContent = label;
      b.title = ["小号字", "标准字", "大号字"][i];
      b.setAttribute("aria-label", ["小号字", "中号字", "大号字"][i]);
      b.addEventListener("click", function () { applyScale(i); });
      ctl.appendChild(b);
    });
    document.body.appendChild(ctl);
    var saved = 1;
    try {
      var v = localStorage.getItem(STORE_KEY);
      if (v !== null) { saved = parseInt(v, 10) || 1; }
    } catch (e) { /* ignore */ }
    applyScale(saved);
  }

  function buildProgress() {
    if (document.querySelector(".read-progress")) { return; }
    var bar = document.createElement("div");
    bar.className = "read-progress";
    bar.innerHTML = "<i></i>";
    document.body.appendChild(bar);
    var fill = bar.querySelector("i");
    var ticking = false;
    function update() {
      ticking = false;
      var doc = document.documentElement;
      var top = window.scrollY || doc.scrollTop;
      var height = doc.scrollHeight - window.innerHeight;
      var pct = height > 0 ? Math.min(1, Math.max(0, top / height)) : 0;
      fill.style.width = (pct * 100).toFixed(2) + "%";
    }
    window.addEventListener("scroll", function () {
      if (!ticking) { ticking = true; window.requestAnimationFrame(update); }
    }, { passive: true });
    window.addEventListener("resize", update);
    update();
  }

  function buildZoom() {
    var mask = document.querySelector(".img-mask");
    if (!mask) {
      mask = document.createElement("div");
      mask.className = "img-mask";
      mask.innerHTML = '<img alt=""><span class="img-hint">点击任意处关闭 · Esc</span>';
      document.body.appendChild(mask);
      mask.addEventListener("click", function () { mask.classList.remove("show"); });
      document.addEventListener("keydown", function (e) {
        if (e.key === "Escape") { mask.classList.remove("show"); }
      });
    }
    var big = mask.querySelector("img");
    document.querySelectorAll(".book-figure img").forEach(function (img) {
      if (img.dataset.zoomBound) { return; }
      img.dataset.zoomBound = "1";
      img.classList.add("zoomable");
      img.addEventListener("click", function () {
        big.src = img.currentSrc || img.src;
        big.alt = img.alt || "";
        mask.classList.add("show");
      });
    });
  }

  function buildBackTop() {
    var btn = document.querySelector(".book-top");
    if (!btn) {
      btn = document.createElement("button");
      btn.type = "button";
      btn.className = "book-top";
      btn.title = "回到页面顶部";
      btn.setAttribute("aria-label", "回到页面顶部");
      btn.innerHTML =
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" aria-hidden="true">' +
        '<path fill="currentColor" d="M13 20h-2V8l-5.5 5.5-1.42-1.42L12 4.16l7.92 7.92-1.42 1.42L13 8z"/></svg>';
      btn.addEventListener("click", function () {
        var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        window.scrollTo({ top: 0, behavior: reduce ? "auto" : "smooth" });
      });
      document.body.appendChild(btn);
    }

    function update() {
      var top = window.scrollY || document.documentElement.scrollTop || 0;
      var limit = Math.max(480, window.innerHeight * 0.9);
      btn.classList.toggle("is-on", top > limit);
    }

    if (!document.body.dataset.topBound) {
      document.body.dataset.topBound = "1";
      var ticking = false;
      window.addEventListener("scroll", function () {
        if (!ticking) {
          ticking = true;
          window.requestAnimationFrame(function () {
            ticking = false;
            update();
          });
        }
      }, { passive: true });
      window.addEventListener("resize", update);
    }
    update();
  }

  function updateSidebarToc() {
    if (!sidebarTocEntries.length) { return; }
    var header = document.querySelector(".md-header");
    var edge = (header ? header.getBoundingClientRect().height : 0) + 96;
    var current = null;
    sidebarTocEntries.forEach(function (entry) {
      if (entry.heading.getBoundingClientRect().top <= edge) { current = entry; }
    });
    sidebarTocEntries.forEach(function (entry) {
      entry.link.classList.toggle("md-nav__link--active", entry === current);
      if (entry === current) {
        entry.link.setAttribute("aria-current", "location");
      } else {
        entry.link.removeAttribute("aria-current");
      }
    });
  }

  function buildSidebarToc() {
    var toc = document.querySelector(".md-nav--primary .md-nav--secondary");
    sidebarTocEntries = [];
    if (!toc) { return; }

    toc.querySelectorAll('a.md-nav__link[href^="#"]').forEach(function (link) {
      var id;
      try {
        id = decodeURIComponent(link.getAttribute("href").slice(1));
      } catch (e) {
        return;
      }
      var heading = document.getElementById(id);
      if (heading) { sidebarTocEntries.push({ link: link, heading: heading }); }
    });
    sidebarTocEntries.sort(function (a, b) {
      return a.heading.getBoundingClientRect().top - b.heading.getBoundingClientRect().top;
    });

    if (!sidebarTocBound) {
      sidebarTocBound = true;
      var ticking = false;
      var requestUpdate = function () {
        if (!ticking) {
          ticking = true;
          window.requestAnimationFrame(function () {
            ticking = false;
            updateSidebarToc();
          });
        }
      };
      window.addEventListener("scroll", requestUpdate, { passive: true });
      window.addEventListener("resize", requestUpdate);
      window.addEventListener("hashchange", requestUpdate);
    }
    updateSidebarToc();
  }

  function buildDropdowns() {
    var drops = document.querySelectorAll(".booknav-drop");
    if (!drops.length) { return; }
    if (!document.body.dataset.booknavBound) {
      document.body.dataset.booknavBound = "1";
      document.addEventListener("click", function (e) {
        document.querySelectorAll(".booknav-drop[open]").forEach(function (d) {
          if (!d.contains(e.target)) { d.removeAttribute("open"); }
        });
      });
      document.addEventListener("keydown", function (e) {
        if (e.key === "Escape") {
          document.querySelectorAll(".booknav-drop[open]").forEach(function (d) { d.removeAttribute("open"); });
        }
      });
    }
    drops.forEach(function (d) {
      if (d.dataset.bound) { return; }
      d.dataset.bound = "1";
      d.addEventListener("toggle", function () {
        if (d.open) {
          drops.forEach(function (o) { if (o !== d) { o.removeAttribute("open"); } });
        }
      });
    });
  }

  function init() {
    buildFontCtl();
    buildProgress();
    buildZoom();
    buildBackTop();
    buildSidebarToc();
    buildDropdowns();
  }

  doc$.subscribe(init);
})();
