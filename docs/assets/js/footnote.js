/*
 * 脚注预览：鼠标停在脚注号上时浮出原文定义；点击仍使用浏览器原生跳转，
 * 到页底后再由「↩」返回。键盘聚焦脚注号时也能看到同样的预览。
 */
(function () {
  "use strict";

  var popup = null;
  var hideTimer = null;

  function ensurePopup() {
    if (popup) { return popup; }
    popup = document.getElementById("book-footnote-pop");
    if (popup) { return popup; }
    popup = document.createElement("aside");
    popup.id = "book-footnote-pop";
    popup.className = "book-footnote-pop";
    popup.setAttribute("role", "tooltip");
    popup.hidden = true;
    popup.addEventListener("mouseenter", function () { cancelHide(); });
    popup.addEventListener("mouseleave", scheduleHide);
    document.body.appendChild(popup);
    return popup;
  }

  function cancelHide() {
    if (hideTimer) {
      window.clearTimeout(hideTimer);
      hideTimer = null;
    }
  }

  function hide() {
    cancelHide();
    if (popup) { popup.hidden = true; }
  }

  function scheduleHide() {
    cancelHide();
    hideTimer = window.setTimeout(hide, 160);
  }

  function targetFor(ref) {
    var href = ref.getAttribute("href") || "";
    if (href.charAt(0) !== "#") { return null; }
    var id;
    try { id = decodeURIComponent(href.slice(1)); } catch (error) { id = href.slice(1); }
    return document.getElementById(id);
  }

  function place(ref) {
    popup.hidden = false;
    var rect = ref.getBoundingClientRect();
    var width = popup.offsetWidth;
    var height = popup.offsetHeight;
    var left = Math.min(
      Math.max(8, rect.left + rect.width / 2 - width / 2),
      Math.max(8, window.innerWidth - width - 8)
    );
    var top = rect.bottom + 10;
    if (top + height > window.innerHeight - 8) {
      top = Math.max(8, rect.top - height - 10);
    }
    popup.style.left = Math.round(left) + "px";
    popup.style.top = Math.round(top) + "px";
  }

  function show(ref) {
    cancelHide();
    var target = targetFor(ref);
    if (!target) { return; }
    ensurePopup();
    popup.innerHTML = "";
    var label = document.createElement("span");
    label.className = "book-footnote-pop__label";
    label.textContent = "脚注";
    var copy = target.cloneNode(true);
    copy.removeAttribute("id");
    copy.className = "book-footnote-pop__body";
    copy.querySelectorAll(".footnote-backref").forEach(function (node) {
      node.parentNode.removeChild(node);
    });
    popup.appendChild(label);
    popup.appendChild(copy);
    ref.setAttribute("aria-describedby", "book-footnote-pop");
    place(ref);
  }

  function bind(ref) {
    if (ref.dataset.bookFootnoteBound) { return; }
    ref.dataset.bookFootnoteBound = "1";
    if (window.matchMedia && window.matchMedia("(hover: hover)").matches) {
      ref.addEventListener("mouseenter", function () { show(ref); });
      ref.addEventListener("mouseleave", scheduleHide);
    }
    ref.addEventListener("focus", function () { show(ref); });
    ref.addEventListener("blur", scheduleHide);
    ref.addEventListener("click", hide);
  }

  function init() {
    document.querySelectorAll("a.footnote-ref").forEach(bind);
  }

  window.addEventListener("resize", hide);
  window.addEventListener("scroll", hide, { passive: true });

  if (window.document$ && typeof window.document$.subscribe === "function") {
    window.document$.subscribe(init);
  } else if (document.readyState !== "loading") {
    init();
  } else {
    document.addEventListener("DOMContentLoaded", init);
  }
})();
