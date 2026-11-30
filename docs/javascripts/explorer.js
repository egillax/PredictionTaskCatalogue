/* Navigation-instant compatible Interactive Task Explorer for PredictionTaskCatalogue */
(function () {
  "use strict";

  const REPO_BLOB = "https://github.com/egillax/PredictionTaskCatalogue/blob/main/pkg/inst/cohorts";

  function esc(s) {
    return String(s || "").replace(/[&<>"]/g, (c) => (
      { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]
    ));
  }

  function pillClass(s) {
    if (s === "general_practice") return "ptc-pill gp";
    if (s === "hospital_icu") return "ptc-pill icu";
    if (s === "hospital_ehr") return "ptc-pill ehr";
    return "ptc-pill claims";
  }

  function settingLabel(s) {
    return {
      general_practice: "General Practice",
      hospital_icu: "Hospital & ICU",
      claims: "Claims",
      hospital_ehr: "Hospital EHR",
    }[s] || s;
  }

  function resolveDataUrl() {
    if (typeof window.__md_scope !== "undefined" && window.__md_scope) {
      return new URL("assets/catalogue_data.json", window.__md_scope).href;
    }
    const p = window.location.pathname;
    if (p.includes("/explorer")) {
      const prefix = p.slice(0, p.indexOf("/explorer") + 1);
      return window.location.origin + prefix + "assets/catalogue_data.json";
    }
    return new URL("assets/catalogue_data.json", window.location.href).href;
  }

  function copyText(text, btn) {
    if (!navigator.clipboard) return;
    navigator.clipboard.writeText(text).then(() => {
      const prev = btn.textContent;
      btn.textContent = "Copied!";
      setTimeout(() => { btn.textContent = prev; }, 1400);
    });
  }

  function initExplorer() {
    const root = document.getElementById("ptc-explorer-root");
    if (!root || root.dataset.initialized === "1") return;
    root.dataset.initialized = "1";

    const tbody = document.getElementById("ptc-tbody");
    const detail = document.getElementById("ptc-detail");
    const countEl = document.getElementById("ptc-count");
    const searchEl = document.getElementById("ptc-search");
    const settingEl = document.getElementById("ptc-setting");
    const domainEl = document.getElementById("ptc-domain");
    const horizonEl = document.getElementById("ptc-horizon");
    const provEl = document.getElementById("ptc-prov");
    const resetEl = document.getElementById("ptc-reset");

    let ALL = [];
    let currentFiltered = [];
    let selectedId = null;
    let activeLang = "python";
    let sortCol = "default";
    let sortDir = 1;

    function syncUrl() {
      const params = new URLSearchParams();
      if (settingEl.value) params.set("setting", settingEl.value);
      if (domainEl.value) params.set("domain", domainEl.value);
      if (horizonEl.value) params.set("horizon", horizonEl.value);
      if (provEl.value) params.set("provenance", provEl.value);
      if (searchEl.value.trim()) params.set("q", searchEl.value.trim());
      if (selectedId) params.set("task", selectedId);
      const qs = params.toString();
      const next = window.location.pathname + (qs ? "?" + qs : "") + window.location.hash;
      window.history.replaceState(null, "", next);
    }

    function snippetsFor(t) {
      return {
        python:
          `import prediction_task_catalogue as ptc\n\n` +
          `task = ptc.get_task("${t.task_id}")\n` +
          `target, outcome = ptc.get_task_cohorts("${t.task_id}")\n` +
          `ptc.export_cohorts("./${t.task_id}", only_tasks=["${t.task_id}"])`,
        cli:
          `ptc show ${t.task_id}\n` +
          `ptc export --tasks ${t.task_id} --out ./${t.task_id}`,
        r:
          `library(PredictionTaskCatalogue)\n\n` +
          `task    <- getCatalogueTasks(wave = "${t.wave}", onlyTasks = "${t.task_id}")\n` +
          `cohorts <- getCatalogueCohorts(wave = "${t.wave}", onlyTasks = "${t.task_id}")\n` +
          `exportCatalogueCohorts("./${t.task_id}", onlyTasks = "${t.task_id}")`,
      };
    }

    function renderDetail(t, doScroll) {
      selectedId = t.task_id;
      syncUrl();

      const pmidHtml = t.primary_pmid
        ? ` &middot; <a href="https://pubmed.ncbi.nlm.nih.gov/${esc(t.primary_pmid)}/" target="_blank" rel="noopener">PMID ${esc(t.primary_pmid)}</a>`
        : "";
      const rankHtml = t.recommended_rank
        ? ` &middot; <strong>Rank #${t.recommended_rank}</strong> (${esc(t.quality_tier)})`
        : "";
      const gradeHtml = t.precedent_grade ? ` &middot; Grade <strong>${esc(t.precedent_grade)}</strong>` : "";
      const ageTxt =
        t.min_age != null && t.max_age != null
          ? `Age ${t.min_age}&ndash;${t.max_age}`
          : t.min_age != null
            ? `Age &ge; ${t.min_age}`
            : t.max_age != null
              ? `Age &le; ${t.max_age}`
              : "All ages";
      const sexTxt = t.sex ? `, ${esc(t.sex)}` : "";
      const demoHtml = ` &middot; Eligibility: <code>${ageTxt}${sexTxt}</code>`;
      const snips = snippetsFor(t);
      const devItems = (t.paper_deviations || "")
        .split(/\s*;\s*/)
        .map((s) => s.trim())
        .filter(Boolean);
      const paperBoxHtml =
        t.paper_population || devItems.length
          ? `<div style="margin:0.75rem 0;padding:0.7rem 0.9rem;border-left:3px solid var(--md-primary-fg-color);background:var(--md-code-bg-color);border-radius:4px;">
              <strong>Cited Paper &amp; Documented OMOP Deviations${t.paper_alignment ? ` (<code>${esc(t.paper_alignment)}</code>)` : ""}:</strong>
              ${t.paper_population ? `<div style="margin-top:0.35rem;"><small><strong>Paper study population:</strong> ${esc(t.paper_population)}</small></div>` : ""}
              ${devItems.length ? `<ul style="margin:0.4rem 0 0 1.1rem;padding:0;font-size:0.84em;">${devItems.map((d) => `<li style="margin:0.2rem 0;">${esc(d)}</li>`).join("")}</ul>` : ""}
            </div>`
          : "";

      detail.innerHTML = `
        <div class="ptc-detail-head">
          <h3><code>${esc(t.task_id)}</code></h3>
          <div>
            <button type="button" class="ptc-btn" id="ptc-copy-link">Copy task link</button>
          </div>
        </div>
        <p>
          ${t.settings.map((s) => `<span class="${pillClass(s)}">${esc(settingLabel(s))}</span>`).join("")}
          &middot; Wave: <code>${esc(t.wave)}</code>
          &middot; TAR: <code>${t.risk_window_start}..${t.risk_window_end}d</code>${demoHtml}${gradeHtml}${rankHtml}${pmidHtml}
        </p>
        <p>
          <strong>Target (<code>#${t.target_id}</code>):</strong> ${esc(t.target_desc)}<br/>
          <small>Provenance: ${esc(t.target_provenance)} &middot;
            <a href="${REPO_BLOB}/json/${t.target_id}.json" target="_blank" rel="noopener">Circe JSON</a> &middot;
            <a href="${REPO_BLOB}/sql/${t.target_id}.sql" target="_blank" rel="noopener">OHDSI SQL</a>
          </small>
        </p>
        <p>
          <strong>Outcome (<code>#${t.outcome_id}</code>):</strong> ${esc(t.outcome_desc)}<br/>
          <small>Provenance: ${esc(t.outcome_provenance)} &middot;
            <a href="${REPO_BLOB}/json/${t.outcome_id}.json" target="_blank" rel="noopener">Circe JSON</a> &middot;
            <a href="${REPO_BLOB}/sql/${t.outcome_id}.sql" target="_blank" rel="noopener">OHDSI SQL</a>
          </small>
        </p>
        ${t.named_score ? `<p><strong>Clinical Precedent:</strong> ${esc(t.named_score)}</p>` : ""}
        ${paperBoxHtml}
        ${t.validation_summary ? `<p><strong>Empirical Validation:</strong> ${esc(t.validation_summary)}</p>` : ""}
        <div class="ptc-code-tabs" role="tablist" aria-label="Quickstart language">
          <button type="button" class="ptc-tab ${activeLang === "python" ? "active" : ""}" data-lang="python">Python</button>
          <button type="button" class="ptc-tab ${activeLang === "cli" ? "active" : ""}" data-lang="cli">CLI</button>
          <button type="button" class="ptc-tab ${activeLang === "r" ? "active" : ""}" data-lang="r">R</button>
        </div>
        <div class="ptc-code-box">
          <button type="button" class="ptc-btn ptc-copy-btn" id="ptc-copy-code">Copy</button>
          <pre><code id="ptc-code-pre">${esc(snips[activeLang])}</code></pre>
        </div>
      `;
      detail.style.display = "block";

      const copyLinkBtn = document.getElementById("ptc-copy-link");
      if (copyLinkBtn) copyLinkBtn.addEventListener("click", () => copyText(window.location.href, copyLinkBtn));

      const copyCodeBtn = document.getElementById("ptc-copy-code");
      const codePre = document.getElementById("ptc-code-pre");
      if (copyCodeBtn) copyCodeBtn.addEventListener("click", () => copyText(snips[activeLang], copyCodeBtn));

      detail.querySelectorAll(".ptc-tab").forEach((tab) => {
        tab.addEventListener("click", () => {
          activeLang = tab.dataset.lang;
          detail.querySelectorAll(".ptc-tab").forEach((b) => b.classList.toggle("active", b === tab));
          if (codePre) codePre.textContent = snips[activeLang];
        });
      });

      renderRows(currentFiltered);
      if (doScroll) {
        const rect = detail.getBoundingClientRect();
        if (rect.top > window.innerHeight - 100 || rect.top < 0) {
          detail.scrollIntoView({ behavior: "smooth", block: "nearest" });
        }
      }
    }

    function updateSortHeaders() {
      const labels = { task_id: "Task ID", domain: "Domain", horizon: "TAR (d)" };
      root.querySelectorAll("th.ptc-sortable").forEach((th) => {
        const col = th.dataset.sort;
        const base = labels[col] || col;
        if (sortCol === col) {
          th.setAttribute("aria-sort", sortDir === 1 ? "ascending" : "descending");
          th.textContent = `${base} ${sortDir === 1 ? "▲" : "▼"}`;
        } else {
          th.setAttribute("aria-sort", "none");
          th.textContent = `${base} ⇅`;
        }
      });
    }

    function sortRows(rows) {
      if (sortCol === "default") return rows;
      return rows.slice().sort((a, b) => {
        if (sortCol === "horizon") return (a.risk_window_end - b.risk_window_end) * sortDir;
        if (sortCol === "domain") return a.domain.localeCompare(b.domain) * sortDir;
        if (sortCol === "task_id") return a.task_id.localeCompare(b.task_id) * sortDir;
        return 0;
      });
    }

    function renderRows(rows) {
      currentFiltered = rows;
      const ordered = sortRows(rows);
      countEl.textContent = `Showing ${ordered.length} of ${ALL.length} tasks`;
      tbody.innerHTML = "";

      if (ordered.length === 0) {
        const tr = document.createElement("tr");
        tr.innerHTML = `<td colspan="7" class="ptc-empty">No tasks match the current filters. <button type="button" class="ptc-btn" id="ptc-empty-reset">Reset filters</button></td>`;
        tbody.appendChild(tr);
        const btn = document.getElementById("ptc-empty-reset");
        if (btn) btn.addEventListener("click", resetFilters);
        return;
      }

      const frag = document.createDocumentFragment();
      ordered.forEach((t) => {
        const tr = document.createElement("tr");
        tr.tabIndex = 0;
        if (t.task_id === selectedId) tr.className = "ptc-active";
        const valBadge = t.validated_databases.length ? t.validated_databases.join(", ") : "Queued";
        const rawSummary = t.named_score || `${t.target_desc} → ${t.outcome_desc}`;
        const summary = rawSummary.length > 92 ? rawSummary.slice(0, 91) + "…" : rawSummary;
        tr.innerHTML = `
          <td><code>${esc(t.task_id)}</code>${t.recommended_rank ? ` <small>(#${t.recommended_rank})</small>` : ""}</td>
          <td>${t.settings.map((s) => `<span class="${pillClass(s)}">${esc(settingLabel(s))}</span>`).join("")}</td>
          <td><code>${esc(t.domain)}</code></td>
          <td><code>${t.risk_window_start}..${t.risk_window_end}</code></td>
          <td><code>${t.target_id}&rarr;${t.outcome_id}</code></td>
          <td><small>${esc(valBadge)}</small></td>
          <td><small>${esc(summary)}</small></td>
        `;
        tr.addEventListener("click", () => renderDetail(t, true));
        tr.addEventListener("keydown", (e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            renderDetail(t, true);
          }
        });
        frag.appendChild(tr);
      });
      tbody.appendChild(frag);
    }

    function applyFilters() {
      const q = searchEl.value.trim().toLowerCase();
      const s = settingEl.value;
      const d = domainEl.value;
      const h = horizonEl.value;
      const p = provEl.value;

      const filtered = ALL.filter((t) => {
        if (s && !t.settings.includes(s)) return false;
        if (d && t.domain !== d) return false;
        if (h === "short" && t.risk_window_end > 180) return false;
        if (h === "medium" && (t.risk_window_end <= 180 || t.risk_window_end > 460)) return false;
        if (h === "long" && t.risk_window_end <= 460) return false;
        if (p === "stock_both" && !(t.target_is_stock_pl && t.outcome_is_stock_pl)) return false;
        if (p === "stock_any" && !(t.target_is_stock_pl || t.outcome_is_stock_pl)) return false;
        if (p === "pure_circe" && t.cohort_mode !== "Pure Circe JSON") return false;
        if (q) {
          const hay = [
            t.task_id, t.domain, t.target_desc, t.outcome_desc, t.named_score,
            t.primary_pmid, t.target_id, t.outcome_id, t.target_provenance,
            t.outcome_provenance, t.paper_population || "", t.paper_deviations || "",
            t.validated_databases.join(" "),
          ].join(" ").toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });
      syncUrl();
      renderRows(filtered);
    }

    function resetFilters() {
      searchEl.value = "";
      settingEl.value = "";
      domainEl.value = "";
      horizonEl.value = "";
      provEl.value = "";
      sortCol = "default";
      sortDir = 1;
      updateSortHeaders();
      applyFilters();
    }

    root.querySelectorAll("th.ptc-sortable").forEach((th) => {
      th.addEventListener("click", () => {
        const col = th.dataset.sort;
        if (sortCol === col) {
          sortDir *= -1;
        } else {
          sortCol = col;
          sortDir = 1;
        }
        updateSortHeaders();
        renderRows(currentFiltered);
      });
    });

    fetch(resolveDataUrl())
      .then((r) => {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.json();
      })
      .then((data) => {
        ALL = data.tasks || [];

        // Populate dynamic care-setting counts
        const settingCounts = {};
        ALL.forEach((t) => t.settings.forEach((s) => { settingCounts[s] = (settingCounts[s] || 0) + 1; }));
        settingEl.options[0].textContent = `All Care Settings (${ALL.length})`;
        Array.from(settingEl.options).slice(1).forEach((opt) => {
          const cnt = settingCounts[opt.value] || 0;
          opt.textContent = `${settingLabel(opt.value)} (${cnt})`;
        });

        // Populate domains
        const domains = Array.from(new Set(ALL.map((t) => t.domain).filter(Boolean))).sort();
        domains.forEach((dom) => {
          const opt = document.createElement("option");
          opt.value = dom;
          opt.textContent = dom;
          domainEl.appendChild(opt);
        });

        // Restore URL query params (?setting=...&task=...) before initial filter/sync
        const params = new URLSearchParams(window.location.search);
        if (params.get("setting")) settingEl.value = params.get("setting");
        if (params.get("domain")) domainEl.value = params.get("domain");
        if (params.get("horizon")) horizonEl.value = params.get("horizon");
        if (params.get("provenance")) provEl.value = params.get("provenance");
        if (params.get("q")) searchEl.value = params.get("q");
        const reqTask = params.get("task");
        if (reqTask && ALL.some((t) => t.task_id === reqTask)) {
          selectedId = reqTask;
        }

        updateSortHeaders();
        applyFilters();

        const targetTask = (reqTask && ALL.find((t) => t.task_id === reqTask)) || currentFiltered[0] || ALL[0];
        if (targetTask) renderDetail(targetTask, Boolean(reqTask));
      })
      .catch((err) => {
        countEl.textContent = "Failed to load task catalogue: " + err;
      });

    searchEl.addEventListener("input", applyFilters);
    [settingEl, domainEl, horizonEl, provEl].forEach((el) => {
      el.addEventListener("change", applyFilters);
    });
    if (resetEl) resetEl.addEventListener("click", resetFilters);
  }

  // Wire into MkDocs Material's navigation.instant observable + fallback for regular page loads
  if (typeof window.document$ !== "undefined" && window.document$.subscribe) {
    window.document$.subscribe(initExplorer);
  } else if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initExplorer);
  } else {
    initExplorer();
  }
})();
