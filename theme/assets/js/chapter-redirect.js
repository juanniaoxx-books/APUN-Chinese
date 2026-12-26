/* 整章页拆成小节页后，接住旧书签里的章内锚点。
 * 例如 chapters/ch01/#11-命题逻辑 → chapters/ch01/1-1/#11-命题逻辑。
 * 映射表由 build_site.py 生成在章首页的 JSON script 中。
 */
(function () {
  "use strict";
  if (!window.location.hash) { return; }
  var holder = document.getElementById("book-chapter-anchor-map");
  if (!holder) { return; }
  var hash = window.location.hash.slice(1);
  try { hash = decodeURIComponent(hash); } catch (error) { /* 保持原样 */ }
  var anchors;
  try { anchors = JSON.parse(holder.textContent); } catch (error) { return; }
  var target = anchors[hash];
  if (!target) { return; }
  window.location.replace(target.page + (target.anchor ? "#" + encodeURIComponent(target.anchor) : ""));
})();
