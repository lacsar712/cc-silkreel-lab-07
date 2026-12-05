/* 缫丝茧检台 · 公检标签 */
(function () {
  const api = "/api/tags";
  const title = "公检标签";

  function renderPrehang(el, rows) {
    if (!el) return;
    if (!rows || !rows.length) { el.innerHTML = '<p class="muted">无预挂键：绞签同源批次未齐，挂签将被拒</p>'; return; }
    const keys = ["id", "tag_no", "reel_no", "tag_code", "status", "actor"];
    el.innerHTML = "<table><thead><tr>" + keys.map(k => `<th>${k}</th>`).join("") +
      "<th>可挂签</th></tr></thead><tbody>" +
      rows.map(r => "<tr>" + keys.map(k => `<td>${r[k] ?? ""}</td>`).join("") +
        '<td><span class="chip ok">可挂签绿</span></td></tr>').join("") +
      "</tbody></table>";
  }

  async function refresh() {
    const rows = await SR.get(api);
    SR.renderTable(document.getElementById("data-table"), rows.items || [], ["id", "reel_no", "status", "note"]);
    const sum = await SR.get(api + "/summary");
    document.getElementById("summary-box").textContent = JSON.stringify(sum, null, 2);
    try {
      const pre = await SR.get(api + "/prehang");
      renderPrehang(document.getElementById("prehang-table"), pre.items || []);
    } catch (e) {
      document.getElementById("prehang-table").textContent = e.message || String(e);
    }
  }
  function bind() {
    SR.wireChrome();
    document.getElementById("btn-refresh").onclick = () => refresh().catch((e) => SR.flash(e, true));
    const btnPre = document.getElementById("btn-refresh-prehang");
    if (btnPre) btnPre.onclick = () => refresh().catch((e) => SR.flash(e, true));
    document.getElementById("action-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const fd = new FormData(e.target);
        const body = {};
        fd.forEach((v, k) => { body[k] = v; });
        await SR.post(api, body);
        SR.flash(title + "挂签成功（已核预挂集合）", false);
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
