# Interactive Task Explorer

Filter all **170 curated OMOP CDM prediction tasks** by care setting, clinical domain, horizon, or keyword. Click any row to inspect exact cohort provenance, empirical validation metrics, PubMed citation, and ready-to-copy **Python** and **R** snippets.

<div class="ptc-controls">
  <input id="ptc-search" type="search" placeholder="Search task ID, disease, score, PMID, or cohort ID..." />
  <select id="ptc-setting">
    <option value="">All Care Settings (170)</option>
    <option value="general_practice">General Practice (35+6)</option>
    <option value="hospital_icu">Hospital &amp; ICU (38)</option>
    <option value="claims">US Claims (97)</option>
    <option value="hospital_ehr">Hospital EHR (96)</option>
  </select>
  <select id="ptc-domain">
    <option value="">All Domains</option>
  </select>
  <select id="ptc-horizon">
    <option value="">All Horizons</option>
    <option value="short">Short (&le; 180d)</option>
    <option value="medium">Medium (181–460d / ~1y)</option>
    <option value="long">Long (&gt; 460d / 2–5y)</option>
  </select>
  <span id="ptc-count" class="ptc-count">Loading tasks...</span>
</div>

<div class="ptc-table-wrap">
  <table class="ptc-table">
    <thead>
      <tr>
        <th>Task ID</th>
        <th>Care Setting(s)</th>
        <th>Domain</th>
        <th>TAR (d)</th>
        <th>Cohorts (T &rarr; O)</th>
        <th>Validated On</th>
        <th>Summary / Score</th>
      </tr>
    </thead>
    <tbody id="ptc-tbody"></tbody>
  </table>
</div>

<div id="ptc-detail" class="ptc-detail" style="display:none;"></div>

<script>
(function () {
  const tbody = document.getElementById("ptc-tbody");
  const detail = document.getElementById("ptc-detail");
  const countEl = document.getElementById("ptc-count");
  const searchEl = document.getElementById("ptc-search");
  const settingEl = document.getElementById("ptc-setting");
  const domainEl = document.getElementById("ptc-domain");
  const horizonEl = document.getElementById("ptc-horizon");

  let ALL = [];
  let selectedId = null;

  function esc(s) {
    return String(s || "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  }

  function pillClass(s) {
    if (s === "general_practice") return "ptc-pill gp";
    if (s === "hospital_icu") return "ptc-pill icu";
    return "ptc-pill claims";
  }

  function settingLabel(s) {
    return { general_practice: "General Practice", hospital_icu: "Hospital/ICU", claims: "Claims", hospital_ehr: "Hospital EHR" }[s] || s;
  }

  function renderDetail(t) {
    selectedId = t.task_id;
    const pmidHtml = t.primary_pmid
      ? ` &middot; <a href="https://pubmed.ncbi.nlm.nih.gov/${esc(t.primary_pmid)}/" target="_blank" rel="noopener">PMID ${esc(t.primary_pmid)}</a>`
      : "";
    const rankHtml = t.recommended_rank ? ` &middot; <strong>Rank #${t.recommended_rank}</strong> (${esc(t.quality_tier)})` : "";
    const gradeHtml = t.precedent_grade ? ` &middot; Grade <strong>${esc(t.precedent_grade)}</strong>` : "";
    const statsHtml = t.validation_summary ? `<p><strong>Empirical Validation:</strong> ${esc(t.validation_summary)}</p>` : "";
    const provHtml = (t.target_provenance || t.outcome_provenance)
      ? `<p><strong>Cohort Provenance:</strong> Target <code>#${t.target_id}</code> (${esc(t.target_provenance || "bundled")}) &rarr; Outcome <code>#${t.outcome_id}</code> (${esc(t.outcome_provenance || "bundled")})</p>`
      : `<p><strong>Cohorts:</strong> Target <code>#${t.target_id}</code> &rarr; Outcome <code>#${t.outcome_id}</code></p>`;

    const pySnippet = `import prediction_task_catalogue as ptc\n\ntask = ptc.get_task("${t.task_id}")\ntarget, outcome = ptc.get_task_cohorts("${t.task_id}")\nptc.export_cohorts("./${t.task_id}", wave="${t.wave}", only_tasks=["${t.task_id}"])`;
    const rSnippet = `library(PredictionTaskCatalogue)\n\ntask    <- getCatalogueTasks(wave = "${t.wave}", onlyTasks = "${t.task_id}")\ncohorts <- getCatalogueCohorts(wave = "${t.wave}", onlyTasks = "${t.task_id}")`;

    detail.innerHTML = `
      <h3><code>${esc(t.task_id)}</code></h3>
      <p>
        ${t.settings.map(s => `<span class="${pillClass(s)}">${esc(settingLabel(s))}</span>`).join("")}
        &middot; Wave: <code>${esc(t.wave)}</code>
        &middot; TAR: <code>${t.risk_window_start}..${t.risk_window_end}d</code>${gradeHtml}${rankHtml}${pmidHtml}
      </p>
      <p><strong>Target:</strong> ${esc(t.target_desc)}<br/><strong>Outcome:</strong> ${esc(t.outcome_desc)}</p>
      ${t.named_score ? `<p><strong>Precedent / Score:</strong> ${esc(t.named_score)}</p>` : ""}
      ${provHtml}
      ${statsHtml}
      <p><strong>Python Quickstart:</strong></p>
      <pre><code>${esc(pySnippet)}</code></pre>
      <p><strong>R Quickstart:</strong></p>
      <pre><code>${esc(rSnippet)}</code></pre>
    `;
    detail.style.display = "block";
    renderRows(currentFiltered);
  }

  let currentFiltered = [];

  function renderRows(rows) {
    currentFiltered = rows;
    countEl.textContent = `Showing ${rows.length} of ${ALL.length} tasks`;
    tbody.innerHTML = "";
    const frag = document.createDocumentFragment();
    rows.forEach(t => {
      const tr = document.createElement("tr");
      if (t.task_id === selectedId) tr.className = "ptc-active";
      const valBadge = t.validated_databases.length ? t.validated_databases.join(", ") : "Queued";
      const summary = t.named_score || `${t.target_desc} → ${t.outcome_desc}`;
      tr.innerHTML = `
        <td><code>${esc(t.task_id)}</code>${t.recommended_rank ? ` <small>(#${t.recommended_rank})</small>` : ""}</td>
        <td>${t.settings.map(s => `<span class="${pillClass(s)}">${esc(settingLabel(s))}</span>`).join("")}</td>
        <td><code>${esc(t.domain)}</code></td>
        <td><code>${t.risk_window_start}..${t.risk_window_end}</code></td>
        <td><code>${t.target_id}&rarr;${t.outcome_id}</code></td>
        <td><small>${esc(valBadge)}</small></td>
        <td><small>${esc(summary.slice(0, 95))}</small></td>
      `;
      tr.addEventListener("click", () => renderDetail(t));
      frag.appendChild(tr);
    });
    tbody.appendChild(frag);
  }

  function applyFilters() {
    const q = searchEl.value.trim().toLowerCase();
    const s = settingEl.value;
    const d = domainEl.value;
    const h = horizonEl.value;

    const filtered = ALL.filter(t => {
      if (s && !t.settings.includes(s)) return false;
      if (d && t.domain !== d) return false;
      if (h === "short" && t.risk_window_end > 180) return false;
      if (h === "medium" && (t.risk_window_end <= 180 || t.risk_window_end > 460)) return false;
      if (h === "long" && t.risk_window_end <= 460) return false;
      if (q) {
        const hay = `${t.task_id} ${t.domain} ${t.target_desc} ${t.outcome_desc} ${t.named_score} ${t.primary_pmid} ${t.target_id} ${t.outcome_id} ${t.validated_databases.join(" ")}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
    renderRows(filtered);
  }

  // Relative path works both at root and under GitHub Pages subpaths
  const jsonUrl = new URL("../assets/catalogue_data.json", window.location.href).href;
  fetch(jsonUrl)
    .then(r => r.json())
    .then(data => {
      ALL = data.tasks || [];
      const domains = Array.from(new Set(ALL.map(t => t.domain).filter(Boolean))).sort();
      domains.forEach(dom => {
        const opt = document.createElement("option");
        opt.value = dom;
        opt.textContent = dom;
        domainEl.appendChild(opt);
      });
      applyFilters();
      if (ALL.length > 0) renderDetail(ALL[0]);
    })
    .catch(err => {
      countEl.textContent = "Failed to load catalogue_data.json: " + err;
    });

  [searchEl, settingEl, domainEl, horizonEl].forEach(el => {
    el.addEventListener("input", applyFilters);
    el.addEventListener("change", applyFilters);
  });
})();
</script>
