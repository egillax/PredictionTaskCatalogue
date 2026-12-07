/* Navigation-instant compatible Task Explorer and hash-accordion helper */
(function () {
  "use strict";

  const REPO_BLOB = "https://github.com/egillax/PredictionTaskCatalogue/blob/main/pkg/inst/cohorts";

  function esc(s) {
    return String(s || "").replace(/[&<>"]/g, (c) => (
      { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]
    ));
  }

  function tagClass(s) {
    if (s === "general_practice") return "ptc-tag gp";
    if (s === "hospital_icu") return "ptc-tag icu";
    if (s === "hospital_ehr") return "ptc-tag ehr";
    return "ptc-tag claims";
  }

  function settingLabel(s) {
    return {
      general_practice: "General Practice",
      hospital_icu: "Hospital & ICU",
      claims: "Claims",
      hospital_ehr: "Hospital EHR",
    }[s] || s;
  }

  function settingPageHref(s) {
    const map = {
      general_practice: "populations/general-practice/",
      hospital_icu: "populations/hospital-icu/",
      claims: "populations/claims-and-ehr/",
      hospital_ehr: "populations/claims-and-ehr/",
    };
    return resolvePageUrl(map[s] || "populations/");
  }

  function domainLabel(d) {
    return {
      cardiovascular: "Cardiovascular",
      msk_geriatric: "MSK & Geriatric",
      metabolic_endocrine: "Metabolic & Endocrine",
      metabolic_renal_gi: "Metabolic, Renal & GI",
      oncology_redflag: "Oncology (GP)",
      oncology_hematology: "Oncology & Hematology",
      respiratory: "Respiratory",
      renal_lab: "Renal & Lab",
      neuro_psych: "Neuro & Psych",
      infectious: "Infectious Disease",
      infectious_respiratory_ob: "ID, Resp & OB/Peds",
      gi_hepatic: "GI & Hepatic",
      hospital_icu: "Hospital & ICU Acute",
      surgery_ortho_msk: "Surgery, Ortho & MSK",
    }[d] || d.replace(/_/g, " ");
  }

  function tierLabel(tier) {
    if (!tier) return "";
    return tier
      .replace("Flagship Start-Here", "Primary Reference")
      .replace("Flagship Hospital/ICU", "Primary Hospital/ICU");
  }

  function resolvePageUrl(relPath) {
    if (typeof window.__md_scope !== "undefined" && window.__md_scope) {
      return new URL(relPath, window.__md_scope).href;
    }
    const p = window.location.pathname;
    if (p.includes("/explorer")) {
      const prefix = p.slice(0, p.indexOf("/explorer") + 1);
      return window.location.origin + prefix + relPath;
    }
    return new URL(relPath, window.location.href).href;
  }

  function copyText(text, btn) {
    const done = () => {
      const prev = btn.textContent;
      btn.textContent = "Copied";
      setTimeout(() => { btn.textContent = prev; }, 1400);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done).catch(() => fallbackCopy(text, done));
    } else {
      fallbackCopy(text, done);
    }
  }

  function fallbackCopy(text, cb) {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand("copy");
      cb();
    } finally {
      document.body.removeChild(ta);
    }
  }

  function formatDeviationHtml(raw) {
    const m = raw.match(/^(.*)\(([^()]+)\)\s*\.?$/);
    if (m && m[1].trim().length > 10) {
      return `<strong>${esc(m[1].trim())}</strong> <span class="ptc-dev-reason">(${esc(m[2].trim())})</span>`;
    }
    return esc(raw);
  }

  function openHashAccordion(explicitHash) {
    const hash = explicitHash || window.location.hash;
    if (!hash || hash.length < 2) return;
    const id = decodeURIComponent(hash.slice(1));
    const el = document.getElementById(id);
    if (!el) return;
    const det = el.tagName === "DETAILS" ? el : el.closest("details");
    if (det && !det.open) {
      det.open = true;
      setTimeout(() => el.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
    }
  }

  function closeAnyMobileSheet() {
    document.body.classList.remove("ptc-sheet-locked");
    const det = document.getElementById("ptc-detail");
    if (det) det.classList.remove("is-sheet-open");
  }

  // Register module-scope listeners once (no leak across navigation.instant page swaps)
  document.addEventListener("keydown", (e) => {
    const root = document.getElementById("ptc-explorer-root");
    if (!root) return;
    const searchEl = document.getElementById("ptc-search");
    const detail = document.getElementById("ptc-detail");
    const tag = document.activeElement ? document.activeElement.tagName : "";
    if (e.key === "/" && document.activeElement !== searchEl && !/INPUT|TEXTAREA|SELECT/.test(tag)) {
      e.preventDefault();
      if (searchEl) searchEl.focus();
    } else if (e.key === "Escape") {
      if (detail && detail.classList.contains("is-sheet-open")) {
        closeAnyMobileSheet();
      } else if (searchEl && document.activeElement === searchEl) {
        searchEl.blur();
      }
    }
  });

  document.addEventListener("click", (e) => {
    const link = e.target && e.target.closest ? e.target.closest('a[href^="#"]') : null;
    if (!link) return;
    const href = link.getAttribute("href");
    if (href && href.length > 1) {
      openHashAccordion(href);
    }
  });

  window.addEventListener("hashchange", () => openHashAccordion());

  function initExplorer() {
    // Always clear any mobile sheet scroll lock on every navigation.instant transition
    closeAnyMobileSheet();
    openHashAccordion();

    const root = document.getElementById("ptc-explorer-root");
    if (!root || root.dataset.initialized === "1") return;
    root.dataset.initialized = "1";

    const tbody = document.getElementById("ptc-tbody");
    const cardsEl = document.getElementById("ptc-cards");
    const detail = document.getElementById("ptc-detail");
    const countEl = document.getElementById("ptc-count");
    const chipsEl = document.getElementById("ptc-chips");
    const searchEl = document.getElementById("ptc-search");
    const settingEl = document.getElementById("ptc-setting");
    const domainEl = document.getElementById("ptc-domain");
    const horizonEl = document.getElementById("ptc-horizon");
    const provEl = document.getElementById("ptc-prov");
    const resetEl = document.getElementById("ptc-reset");
    const filterToggleEl = document.getElementById("ptc-filter-toggle");
    const secondaryFiltersEl = document.getElementById("ptc-secondary-filters");

    let ALL = [];
    let currentFiltered = [];
    let selectedId = null;
    let activeLang = "python";
    let sortCol = "default";
    let sortDir = 1;

    function isMobile() {
      return window.matchMedia("(max-width: 1023px)").matches;
    }

    function openMobileSheet() {
      if (!isMobile()) return;
      detail.classList.add("is-sheet-open");
      document.body.classList.add("ptc-sheet-locked");
      detail.scrollTop = 0;
    }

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
      const primarySetting = t.settings && t.settings.length ? t.settings[0] : "";
      const rSelector = primarySetting ? `setting = "${primarySetting}"` : `wave = "${t.wave}"`;
      return {
        python:
          `import prediction_task_catalogue as ptc\n\n` +
          `tid = "${t.task_id}"\n` +
          `task = ptc.get_task(tid)\n` +
          `target, outcome = ptc.get_task_cohorts(tid)\n` +
          `ptc.export_cohorts(f"./{tid}", only_tasks=[tid])`,
        cli:
          `ptc show ${t.task_id}\n` +
          `ptc export --tasks ${t.task_id} \\\n` +
          `  --out ./${t.task_id}`,
        r:
          `library(PredictionTaskCatalogue)\n\n` +
          `tid <- "${t.task_id}"\n` +
          `task    <- getCatalogueTasks(${rSelector}, onlyTasks = tid)\n` +
          `cohorts <- getCatalogueCohorts(${rSelector}, onlyTasks = tid)\n` +
          `exportCatalogueCohorts(paste0("./", tid), onlyTasks = tid)`,
      };
    }

    function updateActiveHighlight(scrollIntoList) {
      tbody.querySelectorAll("tr[data-task-id]").forEach((tr) => {
        const active = tr.dataset.taskId === selectedId;
        tr.classList.toggle("ptc-active", active);
        tr.setAttribute("aria-selected", active ? "true" : "false");
        if (active && scrollIntoList) {
          tr.scrollIntoView({ block: "nearest" });
        }
      });
      cardsEl.querySelectorAll(".ptc-card[data-task-id]").forEach((card) => {
        const active = card.dataset.taskId === selectedId;
        card.classList.toggle("ptc-active", active);
        if (active && scrollIntoList) {
          card.scrollIntoView({ block: "nearest" });
        }
      });
    }

    function renderEmptyDetail() {
      selectedId = null;
      syncUrl();
      closeAnyMobileSheet();
      detail.innerHTML = `<div class="ptc-empty">Select a task to inspect cohort definitions, paper alignment, and code snippets.</div>`;
    }

    function renderDetail(t, opts) {
      const options = opts || {};
      selectedId = t.task_id;
      syncUrl();
      updateActiveHighlight(Boolean(options.scrollList));

      const methUrl = resolvePageUrl("methodology/");
      const ageTxt =
        t.min_age != null && t.max_age != null
          ? `Age ${t.min_age}–${t.max_age}`
          : t.min_age != null
            ? `Age ≥ ${t.min_age}`
            : t.max_age != null
              ? `Age ≤ ${t.max_age}`
              : "All ages";
      const sexTxt = t.sex ? `, ${t.sex}` : "";
      const snips = snippetsFor(t);

      const metaItems = [
        { label: "TAR Window", val: `${t.risk_window_start}..${t.risk_window_end}d` },
        { label: "Eligibility", val: `${ageTxt}${sexTxt}` },
        { label: "Domain", val: domainLabel(t.domain) },
      ];
      if (t.precedent_grade) {
        metaItems.push({
          label: "Precedent",
          html: `<a href="${methUrl}#grades">Grade ${esc(t.precedent_grade)}</a>`,
        });
      }
      if (t.recommended_rank) {
        metaItems.push({
          label: "Rank",
          val: `#${t.recommended_rank}` + (t.quality_tier ? ` (${tierLabel(t.quality_tier).replace(/^Tier \d+:\s*/, "")})` : ""),
        });
      }
      if (t.primary_pmid) {
        metaItems.push({
          label: "Primary Paper",
          html: `<a href="https://pubmed.ncbi.nlm.nih.gov/${esc(t.primary_pmid)}/" target="_blank" rel="noopener">PMID ${esc(t.primary_pmid)}</a>`,
        });
      }
      if (t.wave && !(t.settings.length === 1 && t.settings[0] === t.wave)) {
        metaItems.push({ label: "Release Wave", val: t.wave });
      }
      metaItems.push({
        label: "Validated On",
        val: t.validated_databases.length ? t.validated_databases.join(", ") : "Queued",
        full: true,
      });

      const activeSetting = settingEl.value;
      const backLinkHtml = activeSetting
        ? `<a class="ptc-back-link" href="${settingPageHref(activeSetting)}">&larr; ${esc(settingLabel(activeSetting))} table</a>`
        : "";

      const valHtml = t.validation_summary
        ? esc(t.validation_summary)
            .replace(/PASS_V3/g, `<a href="${methUrl}#verdict">PASS_V3</a>`)
            .replace(/Site\+Yr AUC|Yr AUC/g, (m) => `<a href="${methUrl}#m5">${m}</a>`)
        : "";

      const devItems = (t.paper_deviations || "")
        .split(/\s*;\s*/)
        .map((s) => s.trim())
        .filter(Boolean);

      const paperHtml =
        t.paper_population || devItems.length
          ? `<div class="ptc-detail-section">
              <div class="ptc-detail-section-title">
                <span>Cited Paper &amp; OMOP Deviations</span>
                ${t.paper_alignment ? `<a class="ptc-align-badge" href="${methUrl}#paper-deviations">${esc(t.paper_alignment)}</a>` : ""}
              </div>
              ${t.named_score ? `<p class="ptc-paper-pop"><strong>Score / Model:</strong> ${esc(t.named_score)}</p>` : ""}
              ${t.paper_population ? `<p class="ptc-paper-pop"><strong>Paper population:</strong> ${esc(t.paper_population)}</p>` : ""}
              ${devItems.length ? `<ul class="ptc-dev-list">${devItems.map((d) => `<li>${formatDeviationHtml(d)}</li>`).join("")}</ul>` : ""}
            </div>`
          : t.named_score
            ? `<div class="ptc-detail-section">
                <div class="ptc-detail-section-title">Clinical Precedent</div>
                <p class="ptc-paper-pop">${esc(t.named_score)}</p>
              </div>`
            : "";

      detail.innerHTML = `
        <div class="ptc-detail-head">
          <h2 class="ptc-detail-title">${esc(t.task_id)}</h2>
          <div class="ptc-detail-actions">
            <button type="button" class="ptc-btn ptc-sheet-close" id="ptc-sheet-close">&larr; Back</button>
            <button type="button" class="ptc-btn" id="ptc-copy-link">Copy link</button>
          </div>
        </div>
        <div class="ptc-context-bar">
          <div class="ptc-tag-list">
            ${t.settings.map((s) => `<a class="${tagClass(s)}" href="${settingPageHref(s)}">${esc(settingLabel(s))}</a>`).join("")}
          </div>
          ${backLinkHtml}
        </div>
        <div class="ptc-meta-grid">
          ${metaItems.map((m) => `
            <div class="ptc-meta-item${m.full ? " ptc-meta-item--full" : ""}">
              <span class="ptc-meta-label">${esc(m.label)}</span>
              <span class="ptc-meta-val">${m.html || esc(m.val)}</span>
            </div>
          `).join("")}
        </div>
        <div class="ptc-cohort-grid">
          <div class="ptc-cohort-card">
            <div class="ptc-cohort-head">
              <span>Target Cohort</span>
              <button type="button" class="ptc-cohort-id ptc-cohort-id-btn" data-ptc-cohort="${t.target_id}" data-ptc-tab="readable" data-ptc-role="Target Cohort · #${t.target_id}" data-ptc-title="${esc(t.target_desc)}" data-ptc-prov="${esc(t.target_provenance)}" title="Inspect cohort definition">#${t.target_id}</button>
            </div>
            <p class="ptc-cohort-desc">${esc(t.target_desc)}</p>
            <div class="ptc-cohort-foot">
              <span>${esc(t.target_provenance)}</span>
              <span class="ptc-cohort-links">
                <a href="${REPO_BLOB}/json/${t.target_id}.json" data-ptc-cohort="${t.target_id}" data-ptc-tab="readable" data-ptc-role="Target Cohort · #${t.target_id}" data-ptc-title="${esc(t.target_desc)}" data-ptc-prov="${esc(t.target_provenance)}">Inspect</a>
                <a href="${REPO_BLOB}/json/${t.target_id}.json" data-ptc-cohort="${t.target_id}" data-ptc-tab="json" data-ptc-role="Target Cohort · #${t.target_id}" data-ptc-title="${esc(t.target_desc)}" data-ptc-prov="${esc(t.target_provenance)}">JSON</a>
                <a href="${REPO_BLOB}/sql/${t.target_id}.sql" data-ptc-cohort="${t.target_id}" data-ptc-tab="sql" data-ptc-role="Target Cohort · #${t.target_id}" data-ptc-title="${esc(t.target_desc)}" data-ptc-prov="${esc(t.target_provenance)}">SQL</a>
              </span>
            </div>
          </div>
          <div class="ptc-cohort-card">
            <div class="ptc-cohort-head">
              <span>Outcome Cohort</span>
              <button type="button" class="ptc-cohort-id ptc-cohort-id-btn" data-ptc-cohort="${t.outcome_id}" data-ptc-tab="readable" data-ptc-role="Outcome Cohort · #${t.outcome_id}" data-ptc-title="${esc(t.outcome_desc)}" data-ptc-prov="${esc(t.outcome_provenance)}" title="Inspect cohort definition">#${t.outcome_id}</button>
            </div>
            <p class="ptc-cohort-desc">${esc(t.outcome_desc)}</p>
            <div class="ptc-cohort-foot">
              <span>${esc(t.outcome_provenance)}</span>
              <span class="ptc-cohort-links">
                <a href="${REPO_BLOB}/json/${t.outcome_id}.json" data-ptc-cohort="${t.outcome_id}" data-ptc-tab="readable" data-ptc-role="Outcome Cohort · #${t.outcome_id}" data-ptc-title="${esc(t.outcome_desc)}" data-ptc-prov="${esc(t.outcome_provenance)}">Inspect</a>
                <a href="${REPO_BLOB}/json/${t.outcome_id}.json" data-ptc-cohort="${t.outcome_id}" data-ptc-tab="json" data-ptc-role="Outcome Cohort · #${t.outcome_id}" data-ptc-title="${esc(t.outcome_desc)}" data-ptc-prov="${esc(t.outcome_provenance)}">JSON</a>
                <a href="${REPO_BLOB}/sql/${t.outcome_id}.sql" data-ptc-cohort="${t.outcome_id}" data-ptc-tab="sql" data-ptc-role="Outcome Cohort · #${t.outcome_id}" data-ptc-title="${esc(t.outcome_desc)}" data-ptc-prov="${esc(t.outcome_provenance)}">SQL</a>
              </span>
            </div>
          </div>
        </div>
        ${valHtml ? `<div class="ptc-detail-section"><div class="ptc-detail-section-title">Empirical Validation</div><p class="ptc-val-text">${valHtml}</p></div>` : ""}
        <div class="ptc-detail-section">
          <div class="ptc-code-panel">
            <div class="ptc-code-bar">
              <div class="ptc-code-tabs" role="tablist" aria-label="Snippet language">
                <button type="button" class="ptc-tab ${activeLang === "python" ? "active" : ""}" data-lang="python">Python</button>
                <button type="button" class="ptc-tab ${activeLang === "cli" ? "active" : ""}" data-lang="cli">CLI</button>
                <button type="button" class="ptc-tab ${activeLang === "r" ? "active" : ""}" data-lang="r">R</button>
              </div>
              <button type="button" class="ptc-btn ptc-copy-btn" id="ptc-copy-code">Copy</button>
            </div>
            <pre><code id="ptc-code-pre">${esc(snips[activeLang])}</code></pre>
          </div>
        </div>
        ${paperHtml}
      `;

      const closeBtn = document.getElementById("ptc-sheet-close");
      if (closeBtn) closeBtn.addEventListener("click", closeAnyMobileSheet);

      // Release mobile sheet scroll lock whenever an internal navigation link inside detail is followed
      detail.querySelectorAll("a[href]:not([target='_blank']):not([data-ptc-cohort])").forEach((a) => {
        a.addEventListener("click", closeAnyMobileSheet);
      });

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

      if (options.openSheet) openMobileSheet();
    }

    function updateSortHeaders() {
      root.querySelectorAll("th.ptc-sortable").forEach((th) => {
        const col = th.dataset.sort;
        const icon = th.querySelector(".ptc-sort-icon");
        if (sortCol === col) {
          th.setAttribute("aria-sort", sortDir === 1 ? "ascending" : "descending");
          if (icon) icon.textContent = sortDir === 1 ? "▲" : "▼";
        } else {
          th.setAttribute("aria-sort", "none");
          if (icon) icon.textContent = "↕";
        }
      });
    }

    function sortRows(rows) {
      if (sortCol === "default") return rows;
      return rows.slice().sort((a, b) => {
        if (sortCol === "horizon") return (a.risk_window_end - b.risk_window_end) * sortDir;
        if (sortCol === "domain") return domainLabel(a.domain).localeCompare(domainLabel(b.domain)) * sortDir;
        if (sortCol === "task_id") return a.task_id.localeCompare(b.task_id) * sortDir;
        return 0;
      });
    }

    function updateChips() {
      const chips = [];
      if (settingEl.value) chips.push({ label: settingLabel(settingEl.value), clear: () => { settingEl.value = ""; } });
      if (domainEl.value) chips.push({ label: domainLabel(domainEl.value), clear: () => { domainEl.value = ""; } });
      if (horizonEl.value) {
        const hl = { short: "≤ 180d", medium: "181–460d", long: "> 460d" }[horizonEl.value] || horizonEl.value;
        chips.push({ label: `TAR ${hl}`, clear: () => { horizonEl.value = ""; } });
      }
      if (provEl.value) {
        const pl = { stock_both: "100% Stock PL", stock_any: "Uses Stock PL", pure_circe: "Pure Circe" }[provEl.value] || provEl.value;
        chips.push({ label: pl, clear: () => { provEl.value = ""; } });
      }
      if (searchEl.value.trim()) {
        chips.push({ label: `"${searchEl.value.trim()}"`, clear: () => { searchEl.value = ""; } });
      }

      const secCount = [domainEl.value, horizonEl.value, provEl.value].filter(Boolean).length;
      if (filterToggleEl) {
        filterToggleEl.textContent = secCount ? `Filters (${secCount})` : "Filters";
      }
      if (resetEl) resetEl.disabled = chips.length === 0 && sortCol === "default";

      chipsEl.innerHTML = "";
      chips.forEach((ch) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "ptc-chip";
        btn.innerHTML = `${esc(ch.label)} <span aria-hidden="true">&times;</span>`;
        btn.addEventListener("click", () => {
          ch.clear();
          applyFilters();
        });
        chipsEl.appendChild(btn);
      });
    }

    function renderRows(rows) {
      currentFiltered = sortRows(rows);
      countEl.textContent = `Showing ${currentFiltered.length} of ${ALL.length} tasks`;
      tbody.innerHTML = "";
      cardsEl.innerHTML = "";

      if (currentFiltered.length === 0) {
        const tr = document.createElement("tr");
        tr.innerHTML = `<td colspan="4" class="ptc-empty">No tasks match the current filters. <button type="button" class="ptc-btn" id="ptc-empty-reset">Reset filters</button></td>`;
        tbody.appendChild(tr);
        cardsEl.innerHTML = `<div class="ptc-empty">No tasks match the current filters. <button type="button" class="ptc-btn" id="ptc-empty-reset-m">Reset filters</button></div>`;
        const b1 = document.getElementById("ptc-empty-reset");
        const b2 = document.getElementById("ptc-empty-reset-m");
        if (b1) b1.addEventListener("click", resetFilters);
        if (b2) b2.addEventListener("click", resetFilters);
        renderEmptyDetail();
        return;
      }

      const tFrag = document.createDocumentFragment();
      const cFrag = document.createDocumentFragment();

      currentFiltered.forEach((t) => {
        const subtitle = t.named_score || `${t.target_desc} → ${t.outcome_desc}`;
        const domText = domainLabel(t.domain);
        const tagsHtml = t.settings.map((s) => `<span class="${tagClass(s)}">${esc(settingLabel(s))}</span>`).join("");

        const tr = document.createElement("tr");
        tr.tabIndex = 0;
        tr.dataset.taskId = t.task_id;
        tr.setAttribute("aria-selected", t.task_id === selectedId ? "true" : "false");
        if (t.task_id === selectedId) tr.className = "ptc-active";
        tr.innerHTML = `
          <td>
            <div class="ptc-task-main">
              <div class="ptc-task-id-line">
                <span class="ptc-task-id" title="${esc(t.task_id)}">${esc(t.task_id)}</span>
                ${t.recommended_rank ? `<span class="ptc-rank-tag">#${t.recommended_rank}</span>` : ""}
              </div>
              <span class="ptc-task-sub" title="${esc(subtitle)}">${esc(subtitle)}</span>
            </div>
          </td>
          <td><div class="ptc-tag-list">${tagsHtml}</div></td>
          <td class="ptc-domain-cell" title="${esc(domText)}">${esc(domText)}</td>
          <td class="ptc-col-num ptc-tar-cell">${t.risk_window_start}..${t.risk_window_end}</td>
        `;
        tr.addEventListener("click", () => renderDetail(t, { openSheet: false }));
        tr.addEventListener("keydown", (e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            renderDetail(t, { openSheet: false });
          } else if (e.key === "ArrowDown") {
            e.preventDefault();
            const next = tr.nextElementSibling;
            if (next && next.dataset.taskId) {
              next.focus();
              const nt = currentFiltered.find((x) => x.task_id === next.dataset.taskId);
              if (nt) renderDetail(nt, { openSheet: false });
            }
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            const prev = tr.previousElementSibling;
            if (prev && prev.dataset.taskId) {
              prev.focus();
              const pt = currentFiltered.find((x) => x.task_id === prev.dataset.taskId);
              if (pt) renderDetail(pt, { openSheet: false });
            }
          }
        });
        tFrag.appendChild(tr);

        const card = document.createElement("div");
        card.className = "ptc-card" + (t.task_id === selectedId ? " ptc-active" : "");
        card.tabIndex = 0;
        card.setAttribute("role", "listitem");
        card.dataset.taskId = t.task_id;
        card.innerHTML = `
          <div class="ptc-card-top">
            <div class="ptc-task-id-line">
              <span class="ptc-task-id">${esc(t.task_id)}</span>
              ${t.recommended_rank ? `<span class="ptc-rank-tag">#${t.recommended_rank}</span>` : ""}
            </div>
            <span class="ptc-card-arrow" aria-hidden="true">&rsaquo;</span>
          </div>
          <div class="ptc-card-meta">
            <div class="ptc-tag-list">${tagsHtml}</div>
            <span>${esc(domText)}</span>
            <span class="ptc-tar-cell">${t.risk_window_start}..${t.risk_window_end}d</span>
          </div>
          <div class="ptc-card-sub">${esc(subtitle.length > 120 ? subtitle.slice(0, 119) + "…" : subtitle)}</div>
        `;
        card.addEventListener("click", () => renderDetail(t, { openSheet: true }));
        card.addEventListener("keydown", (e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            renderDetail(t, { openSheet: true });
          }
        });
        cFrag.appendChild(card);
      });

      tbody.appendChild(tFrag);
      cardsEl.appendChild(cFrag);

      // Keep desktop detail pane synchronized when active filters exclude selectedId;
      // on mobile without an active selection, leave cards unhighlighted until tapped.
      const stillPresent = currentFiltered.find((t) => t.task_id === selectedId);
      if (!stillPresent) {
        if (!isMobile()) {
          renderDetail(currentFiltered[0], { openSheet: false });
        } else {
          selectedId = null;
          syncUrl();
        }
      } else {
        updateActiveHighlight(false);
      }
    }

    function applyFilters() {
      const q = searchEl.value.trim().toLowerCase();
      const tokens = q ? q.split(/\s+/).filter(Boolean) : [];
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
        if (tokens.length) {
          const horizonAliases =
            t.risk_window_end === 365 ? "1y 1-year 365d"
              : t.risk_window_end === 30 ? "30d 1m"
              : t.risk_window_end === 180 ? "180d 6m"
              : t.risk_window_end === 1095 ? "3y 3-year"
              : t.risk_window_end === 1825 ? "5y 5-year"
              : `${t.risk_window_end}d`;
          const ageAliases = t.min_age != null && t.min_age >= 18 ? "adult adults" : (t.max_age != null && t.max_age <= 18 ? "pediatric children" : "all ages");
          const hay = [
            t.task_id, t.domain, domainLabel(t.domain),
            t.settings.map(settingLabel).join(" "), t.settings.join(" "),
            t.target_desc, t.outcome_desc, t.named_score,
            t.primary_pmid, t.target_id, t.outcome_id,
            t.target_provenance, t.outcome_provenance,
            t.paper_population || "", t.paper_deviations || "",
            t.validated_databases.join(" "),
            horizonAliases, ageAliases, t.sex || "",
          ].join(" ").toLowerCase();
          if (!tokens.every((tok) => hay.includes(tok))) return false;
        }
        return true;
      });
      updateChips();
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

    if (filterToggleEl && secondaryFiltersEl) {
      filterToggleEl.addEventListener("click", () => {
        const open = secondaryFiltersEl.classList.toggle("is-open");
        filterToggleEl.setAttribute("aria-expanded", open ? "true" : "false");
      });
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

    fetch(resolvePageUrl("assets/catalogue_data.json"))
      .then((r) => {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.json();
      })
      .then((data) => {
        ALL = data.tasks || [];

        const settingCounts = {};
        ALL.forEach((t) => t.settings.forEach((s) => { settingCounts[s] = (settingCounts[s] || 0) + 1; }));
        settingEl.options[0].textContent = `All Settings (${ALL.length})`;
        Array.from(settingEl.options).slice(1).forEach((opt) => {
          const cnt = settingCounts[opt.value] || 0;
          opt.textContent = `${settingLabel(opt.value)} (${cnt})`;
        });

        const domainCounts = {};
        ALL.forEach((t) => { if (t.domain) domainCounts[t.domain] = (domainCounts[t.domain] || 0) + 1; });
        Object.keys(domainCounts)
          .sort((a, b) => domainLabel(a).localeCompare(domainLabel(b)))
          .forEach((dom) => {
            const opt = document.createElement("option");
            opt.value = dom;
            opt.textContent = `${domainLabel(dom)} (${domainCounts[dom]})`;
            domainEl.appendChild(opt);
          });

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

        if (reqTask) {
          const targetTask = currentFiltered.find((t) => t.task_id === reqTask) || ALL.find((t) => t.task_id === reqTask);
          if (targetTask) {
            renderDetail(targetTask, { scrollList: true, openSheet: true });
          }
        } else if (!isMobile() && currentFiltered[0]) {
          renderDetail(currentFiltered[0], { scrollList: false, openSheet: false });
        }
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

  if (typeof window.document$ !== "undefined" && window.document$.subscribe) {
    window.document$.subscribe(initExplorer);
  } else if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initExplorer);
  } else {
    initExplorer();
  }
})();
