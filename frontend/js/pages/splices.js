/* 缫丝茧检台 · 捻接台 */
(function () {
  const api = "/api/splices";
  const title = "捻接台";

  function renderSplices(el, rows) {
    if (!el) return;
    if (!rows || !rows.length) { el.innerHTML = "<p class=\"muted\">暂无数据</p>"; return; }
    const keys = ["id", "splice_no", "brush_no", "joints", "status", "hanked", "hank_block_reasons", "note"];
    const head = "<table><thead><tr>" + keys.map(k => `<th>${k}</th>`).join("") + "</tr></thead><tbody>";
    const body = rows.map(r => "<tr>" + keys.map(k => {
      if (k === "hanked") {
        return r[k]
          ? '<td><span class="chip ok">已绞徽</span></td>'
          : '<td><span class="chip warn">未齐套</span></td>';
      }
      if (k === "hank_block_reasons") {
        const reasons = r[k] || [];
        return reasons.length
          ? `<td>${reasons.map(x => `<span class="chip warn">${x}</span>`).join(" ")}</td>`
          : '<td><span class="chip ok">无阻断</span></td>';
      }
      return `<td>${r[k] ?? ""}</td>`;
    }).join("") + "</tr>").join("") + "</tbody></table>";
    el.innerHTML = head + body;
  }

  async function refresh() {
    const rows = await SR.get(api);
    renderSplices(document.getElementById("data-table"), rows.items || []);
    const sum = await SR.get(api + "/summary");
    document.getElementById("summary-box").textContent = JSON.stringify(sum, null, 2);
  }
  function bind() {
    SR.wireChrome();
    document.getElementById("btn-refresh").onclick = () => refresh().catch((e) => SR.flash(e, true));
    document.getElementById("action-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const fd = new FormData(e.target);
        const body = {};
        fd.forEach((v, k) => { body[k] = v; });
        await SR.post(api, body);
        SR.flash(title + "已写入", false);
        e.target.reset();
        await refresh();
      } catch (ex) { SR.flash(ex, true); }
    };
    document.getElementById("btn-cross").onclick = async () => {
      try {
        const ref = document.getElementById("cross-ref").value.trim();
        const out = await SR.get("/api/gate/snapshot?ref=" + encodeURIComponent(ref));
        document.getElementById("cross-out").textContent = JSON.stringify(out, null, 2);
        SR.renderReadiness(document.getElementById("readiness-box"), out.readiness);
      } catch (ex) { SR.flash(ex, true); }
    };
  }
  function start() {
    bind();
    setTimeout(async () => {
      try { await SR.boot(title); await refresh(); }
      catch (e) { SR.flash(e, true); }
    }, 50);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
