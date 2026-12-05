/* 缫丝茧检台 · 小籰成绞 */
(function () {
  const api = "/api/reels";
  const title = "小籰成绞";

  function renderReels(el, rows) {
    if (!el) return;
    if (!rows || !rows.length) { el.innerHTML = "<p class=\"muted\">暂无数据</p>"; return; }
    const keys = ["id", "reel_no", "splice_no", "hank_m", "status", "prehang_present", "reject_reasons", "note"];
    const head = "<table><thead><tr>" + keys.map(k => `<th>${k}</th>`).join("") + "</tr></thead><tbody>";
    const body = rows.map(r => "<tr>" + keys.map(k => {
      if (k === "prehang_present") {
        return r[k]
          ? '<td><span class="chip ok">预挂齐</span></td>'
          : '<td><span class="chip warn">预挂缺</span></td>';
      }
      if (k === "reject_reasons") {
        const reasons = r[k] || [];
        return reasons.length
          ? `<td>${reasons.map(x => `<span class="chip warn">${x}</span>`).join(" ")}</td>`
          : '<td><span class="chip ok">无拒因</span></td>';
      }
      return `<td>${r[k] ?? ""}</td>`;
    }).join("") + "</tr>").join("") + "</tbody></table>";
    el.innerHTML = head + body;
  }

  function renderShadow(el, rows) {
    if (!el) return;
    if (!rows || !rows.length) { el.innerHTML = "<p class=\"muted\">无待升正影子</p>"; return; }
    const keys = ["id", "reel_no", "splice_no", "status", "prehang_present", "reject_reasons", "promoted"];
    el.innerHTML = "<table><thead><tr>" + keys.map(k => `<th>${k}</th>`).join("") +
      "<th>操作</th></tr></thead><tbody>" +
      rows.map(r => "<tr>" + keys.map(k => {
        if (k === "prehang_present") {
          return r[k] ? '<td><span class="chip ok">影子预挂齐</span></td>'
            : '<td><span class="chip warn">影子预挂缺</span></td>';
        }
        if (k === "reject_reasons") {
          const reasons = r[k] || [];
          return reasons.length
            ? `<td>${reasons.map(x => `<span class="chip warn">${x}</span>`).join(" ")}</td>`
            : '<td><span class="chip ok">无拒因</span></td>';
        }
        return `<td>${r[k] ?? ""}</td>`;
      }).join("") +
      `<td><button type="button" class="btn-promote" data-id="${r.id}" data-write-only>升正</button></td></tr>`
    ).join("") + "</tbody></table>";
    el.querySelectorAll(".btn-promote").forEach(btn => {
      btn.onclick = async () => {
        try {
          await SR.post(`${api}/shadow/${btn.dataset.id}/promote`, {});
          SR.flash("影子已升正，标签改读正式预挂集合", false);
          await refresh();
        } catch (ex) { SR.flash(ex, true); }
      };
    });
  }

  async function refresh() {
    const rows = await SR.get(api);
    renderReels(document.getElementById("data-table"), rows.items || []);
    const sum = await SR.get(api + "/summary");
    document.getElementById("summary-box").textContent = JSON.stringify(sum, null, 2);
    try {
      const shadow = await SR.get(api + "/shadow");
      renderShadow(document.getElementById("shadow-table"), shadow.items || []);
    } catch (e) {
      document.getElementById("shadow-table").textContent = e.message || String(e);
    }
    try {
      const rec = await SR.get(api + "/reconcile");
      const box = document.getElementById("reconcile-box");
      box.textContent = JSON.stringify(rec, null, 2);
      box.classList.toggle("reconcile-bad", rec.ok === false);
    } catch (e) {
      document.getElementById("reconcile-box").textContent = e.message || String(e);
    }
  }

  function bind() {
    SR.wireChrome();
    document.getElementById("btn-refresh").onclick = () => refresh().catch((e) => SR.flash(e, true));
    document.getElementById("btn-reconcile").onclick = () => refresh().catch((e) => SR.flash(e, true));
    document.getElementById("action-form").onsubmit = async (e) => {
      e.preventDefault();
      try {
        const fd = new FormData(e.target);
        const body = {};
        fd.forEach((v, k) => { body[k] = v; });
        await SR.post(api, body);
        SR.flash(body.lane === "shadow" ? "旁路影子双写完成，正式零改" : title + "已同事务双写绞行与预挂", false);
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
