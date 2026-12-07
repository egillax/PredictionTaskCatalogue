/* Interactive In-Docs OHDSI Circe Cohort Viewer (Readable ATLAS Summary + JSON Tree + Pretty JSON + SQL)
 * Zero external dependencies; compatible with Material for MkDocs `navigation.instant`.
 */
(function () {
  "use strict";

  const REPO_RAW_BASE = "https://raw.githubusercontent.com/egillax/PredictionTaskCatalogue/main/pkg/inst";
  const REPO_BLOB_BASE = "https://github.com/egillax/PredictionTaskCatalogue/blob/main/pkg/inst";
  const ATHENA_TERM = "https://athena.ohdsi.org/search-terms/terms/";

  const fetchCache = new Map();
  let modalEl = null;
  let lastTriggerEl = null;
  let currentState = null;

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"]/g, (c) => (
      { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]
    ));
  }

  const SCRIPT_SITE_ROOT = (() => {
    const scripts = document.getElementsByTagName("script");
    for (let i = scripts.length - 1; i >= 0; i -= 1) {
      const src = scripts[i].src || "";
      const idx = src.indexOf("javascripts/cohort_viewer.js");
      if (idx >= 0) return src.slice(0, idx);
    }
    return null;
  })();

  function resolveAssetUrl(relPath) {
    if (typeof window.__md_scope !== "undefined" && window.__md_scope) {
      return new URL(relPath, window.__md_scope).href;
    }
    if (SCRIPT_SITE_ROOT) {
      return new URL(relPath, SCRIPT_SITE_ROOT).href;
    }
    return new URL(relPath, window.location.href).href;
  }

  function copyText(text, btn) {
    const prev = btn.textContent;
    const done = () => {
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

  function downloadText(filename, text, mime) {
    const blob = new Blob([text], { type: mime || "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function fetchWithFallback(localRelPath, rawFallbackPath) {
    const key = localRelPath;
    if (fetchCache.has(key)) return fetchCache.get(key);
    const primaryUrl = resolveAssetUrl(localRelPath);
    const fallbackUrl = rawFallbackPath ? `${REPO_RAW_BASE}/${rawFallbackPath}` : null;
    const p = fetch(primaryUrl)
      .then((r) => {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.text();
      })
      .catch((err) => {
        if (!fallbackUrl) throw err;
        return fetch(fallbackUrl).then((r2) => {
          if (!r2.ok) throw new Error("HTTP " + r2.status);
          return r2.text();
        });
      });
    fetchCache.set(key, p);
    p.catch(() => fetchCache.delete(key));
    return p;
  }

  // ---------------------------------------------------------------------------
  // Circe JSON -> ATLAS-style Human-Readable Renderer
  // ---------------------------------------------------------------------------

  const DOMAIN_META = {
    ConditionOccurrence: { label: "Condition", cls: "cond" },
    ConditionEra: { label: "Condition Era", cls: "cond" },
    DrugExposure: { label: "Drug", cls: "drug" },
    DrugEra: { label: "Drug Era", cls: "drug" },
    ProcedureOccurrence: { label: "Procedure", cls: "proc" },
    Measurement: { label: "Measurement", cls: "meas" },
    Observation: { label: "Observation", cls: "obs" },
    VisitOccurrence: { label: "Visit", cls: "visit" },
    VisitDetail: { label: "Visit Detail", cls: "visit" },
    Death: { label: "Death", cls: "death" },
    ObservationPeriod: { label: "Observation Period", cls: "obs" },
    DeviceExposure: { label: "Device", cls: "proc" },
    Specimen: { label: "Specimen", cls: "meas" },
  };

  function fmtOp(op, val, ext) {
    const map = {
      gt: ">",
      gte: "≥",
      lt: "<",
      lte: "≤",
      eq: "=",
      bt: "between",
      "!bt": "not between",
    };
    const sym = map[op] || op || "";
    if (op === "bt" || op === "!bt") {
      return `${sym} ${val} and ${ext}`;
    }
    return `${sym} ${val}`;
  }

  function fmtBound(b) {
    if (!b || typeof b !== "object") return "all";
    const coeff = b.Coeff != null ? Number(b.Coeff) : 1;
    if (b.Days == null) {
      return coeff < 0 ? "−∞" : "+∞";
    }
    const d = Number(b.Days) * coeff;
    if (d === 0) return "0d";
    return d > 0 ? `+${d}d` : `−${Math.abs(d)}d`;
  }

  function fmtWindow(w) {
    if (!w || typeof w !== "object") return "";
    const s = fmtBound(w.Start);
    const e = fmtBound(w.End);
    const idx = w.UseIndexEnd ? " (from index end)" : "";
    const evt = w.UseEventEnd ? " (event end)" : "";
    return `[${s} .. ${e}]${idx}${evt}`;
  }

  function fmtOccurrence(occ) {
    if (!occ || typeof occ !== "object") return "";
    const t = Number(occ.Type);
    const c = occ.Count != null ? Number(occ.Count) : 0;
    const dist = occ.IsDistinct ? " distinct" : "";
    if (t === 0 && c === 0) return "Exactly 0 (exclude)";
    if (t === 0) return `Exactly ${c}${dist}`;
    if (t === 1) return `At most ${c}${dist}`;
    if (t === 2) return `At least ${c}${dist}`;
    return `${c}${dist}`;
  }

  function fmtGroupHeader(g) {
    if (!g) return "Criteria Group";
    const t = g.Type || "ALL";
    if (t === "ALL") return "Match ALL of the following";
    if (t === "ANY") return "Match ANY of the following";
    if (t === "AT_LEAST") return `Match AT LEAST ${g.Count || 1} of the following`;
    if (t === "AT_MOST") return `Match AT MOST ${g.Count || 0} of the following`;
    return `Match ${t}`;
  }

  function detectLookahead(expr) {
    const findings = [];
    const ow = expr && expr.PrimaryCriteria && expr.PrimaryCriteria.ObservationWindow;
    if (ow && Number(ow.PostDays || 0) > 0) {
      findings.push(`PostDays = +${ow.PostDays}d`);
    }
    function walk(obj, path) {
      if (!obj || typeof obj !== "object") return;
      if (Array.isArray(obj)) {
        obj.forEach((v, i) => walk(v, `${path}[${i}]`));
        return;
      }
      if (obj.StartWindow && typeof obj.StartWindow === "object") {
        const end = obj.StartWindow.End;
        if (end && typeof end === "object") {
          const coeff = end.Coeff != null ? Number(end.Coeff) : 1;
          const days = end.Days;
          const isPost = (days == null && coeff > 0) || (days != null && Number(days) * coeff > 0);
          if (isPost && !obj.RestrictVisit) {
            findings.push(`${path}: ${fmtWindow(obj.StartWindow)}`);
          }
        }
      }
      Object.keys(obj).forEach((k) => {
        if (k !== "ConceptSets") walk(obj[k], path ? `${path}.${k}` : k);
      });
    }
    if (expr) {
      walk(expr.AdditionalCriteria, "AdditionalCriteria");
      walk(expr.InclusionRules, "InclusionRules");
    }
    return findings;
  }

  function conceptListNames(arr) {
    if (!Array.isArray(arr) || !arr.length) return "";
    return arr.map((c) => c.CONCEPT_NAME || c.conceptName || `#${c.CONCEPT_ID || c.conceptId}`).join(", ");
  }

  function renderConceptSetChip(csId, csMap) {
    if (csId == null) return `<span class="ptc-cv-muted">Any concept</span>`;
    const cs = csMap.get(Number(csId));
    const name = cs ? cs.name : `Concept Set #${csId}`;
    const nItems = cs && cs.expression && Array.isArray(cs.expression.items) ? cs.expression.items.length : 0;
    return `<button type="button" class="ptc-cv-cs-chip" data-jump-cs="${esc(csId)}" title="Jump to Concept Set #${esc(csId)}">${esc(name)} <span class="ptc-cv-cs-count">#${esc(csId)} &middot; ${nItems}</span></button>`;
  }

  function renderCriterionCard(critObj, csMap, extraBadgesHtml) {
    const domKeys = Object.keys(critObj || {}).filter((k) => k !== "CorrelatedCriteria");
    const dom = domKeys[0] || "Criterion";
    const body = (critObj && critObj[dom]) || {};
    const meta = DOMAIN_META[dom] || { label: dom, cls: "obs" };

    const details = [];
    if (body.First) details.push(`<span class="ptc-cv-pill">First occurrence</span>`);
    if (body.Age) details.push(`<span class="ptc-cv-pill">Age ${esc(fmtOp(body.Age.Op, body.Age.Value, body.Age.Extent))}</span>`);
    if (body.Gender && body.Gender.length) details.push(`<span class="ptc-cv-pill">Sex: ${esc(conceptListNames(body.Gender))}</span>`);
    if (body.OccurrenceStartDate) {
      details.push(`<span class="ptc-cv-pill">Start date ${esc(fmtOp(body.OccurrenceStartDate.Op, body.OccurrenceStartDate.Value, body.OccurrenceStartDate.Extent))}</span>`);
    }
    if (body.OccurrenceEndDate) {
      details.push(`<span class="ptc-cv-pill">End date ${esc(fmtOp(body.OccurrenceEndDate.Op, body.OccurrenceEndDate.Value, body.OccurrenceEndDate.Extent))}</span>`);
    }
    if (body.UserDefinedPeriod) {
      const udp = body.UserDefinedPeriod;
      const parts = [udp.startDate || "any", udp.endDate || "any"];
      details.push(`<span class="ptc-cv-pill">Period: ${esc(parts.join(" → "))}</span>`);
    }
    if (body.ValueAsNumber) {
      const unitStr = body.Unit && body.Unit.length ? ` ${conceptListNames(body.Unit)}` : "";
      details.push(`<span class="ptc-cv-pill">Value ${esc(fmtOp(body.ValueAsNumber.Op, body.ValueAsNumber.Value, body.ValueAsNumber.Extent))}${esc(unitStr)}</span>`);
    }
    if (body.ValueAsConcept && body.ValueAsConcept.length) {
      details.push(`<span class="ptc-cv-pill">Value concept: ${esc(conceptListNames(body.ValueAsConcept))}</span>`);
    }
    if (body.VisitType && body.VisitType.length) {
      details.push(`<span class="ptc-cv-pill">Visit: ${esc(conceptListNames(body.VisitType))}</span>`);
    }
    if (body.ConditionSourceConcept != null) {
      details.push(`<span class="ptc-cv-pill">Source concept set: ${renderConceptSetChip(body.ConditionSourceConcept, csMap)}</span>`);
    }
    if (body.ConditionType && body.ConditionType.length) {
      details.push(`<span class="ptc-cv-pill">${body.ConditionTypeExclude ? "Excl. type: " : "Type: "}${esc(conceptListNames(body.ConditionType))}</span>`);
    }
    if (body.DrugType && body.DrugType.length) {
      details.push(`<span class="ptc-cv-pill">${body.DrugTypeExclude ? "Excl. type: " : "Type: "}${esc(conceptListNames(body.DrugType))}</span>`);
    }
    if (body.RouteConcept && body.RouteConcept.length) {
      details.push(`<span class="ptc-cv-pill">Route: ${esc(conceptListNames(body.RouteConcept))}</span>`);
    }
    if (body.ProviderSpecialty && body.ProviderSpecialty.length) {
      details.push(`<span class="ptc-cv-pill">Specialty: ${esc(conceptListNames(body.ProviderSpecialty))}</span>`);
    }
    if (body.DateAdjustment) {
      const da = body.DateAdjustment;
      details.push(`<span class="ptc-cv-pill">Date shift: start ${da.startOffset >= 0 ? "+" : ""}${da.startOffset}d (${esc(da.startWith)}), end ${da.endOffset >= 0 ? "+" : ""}${da.endOffset}d (${esc(da.endWith)})</span>`);
    }
    if (body.VisitLength) {
      details.push(`<span class="ptc-cv-pill">LOS ${esc(fmtOp(body.VisitLength.Op, body.VisitLength.Value, body.VisitLength.Extent))}d</span>`);
    }
    if (body.PeriodLength) {
      details.push(`<span class="ptc-cv-pill">Length ${esc(fmtOp(body.PeriodLength.Op, body.PeriodLength.Value, body.PeriodLength.Extent))}d</span>`);
    }
    if (body.StopReason) {
      const sr = typeof body.StopReason === "object" ? body.StopReason.Text || JSON.stringify(body.StopReason) : body.StopReason;
      details.push(`<span class="ptc-cv-pill">Stop reason: ${esc(sr)}</span>`);
    }

    const nestedHtml = body.CorrelatedCriteria
      ? `<div class="ptc-cv-nested">${renderGroup(body.CorrelatedCriteria, csMap)}</div>`
      : "";

    const csHtml = body.CodesetId != null
      ? renderConceptSetChip(body.CodesetId, csMap)
      : (dom === "ObservationPeriod" || dom === "Death" ? `<span class="ptc-cv-muted">Any ${esc(meta.label.toLowerCase())}</span>` : `<span class="ptc-cv-muted">Any ${esc(meta.label.toLowerCase())}</span>`);

    return `
      <div class="ptc-cv-crit">
        <div class="ptc-cv-crit-head">
          <span class="ptc-cv-dom ptc-cv-dom--${meta.cls}">${esc(meta.label)}</span>
          ${csHtml}
          ${extraBadgesHtml || ""}
        </div>
        ${details.length ? `<div class="ptc-cv-crit-pills">${details.join("")}</div>` : ""}
        ${nestedHtml}
      </div>
    `;
  }

  function renderDemographic(d) {
    const parts = [];
    if (d.Age) parts.push(`Age ${fmtOp(d.Age.Op, d.Age.Value, d.Age.Extent)}`);
    if (d.Gender && d.Gender.length) parts.push(`Sex: ${conceptListNames(d.Gender)}`);
    if (d.OccurrenceStartDate) parts.push(`Index date ${fmtOp(d.OccurrenceStartDate.Op, d.OccurrenceStartDate.Value, d.OccurrenceStartDate.Extent)}`);
    if (d.Race && d.Race.length) parts.push(`Race: ${conceptListNames(d.Race)}`);
    if (d.Ethnicity && d.Ethnicity.length) parts.push(`Ethnicity: ${conceptListNames(d.Ethnicity)}`);
    return `
      <div class="ptc-cv-crit">
        <div class="ptc-cv-crit-head">
          <span class="ptc-cv-dom ptc-cv-dom--demo">Demographic</span>
          <span class="ptc-cv-demo-text">${esc(parts.join(" · ") || JSON.stringify(d))}</span>
        </div>
      </div>
    `;
  }

  function renderGroup(group, csMap) {
    if (!group || typeof group !== "object") return "";
    const demos = group.DemographicCriteriaList || [];
    const crits = group.CriteriaList || [];
    const subs = group.Groups || [];
    if (!demos.length && !crits.length && !subs.length) return "";

    const items = [];
    demos.forEach((d) => items.push(renderDemographic(d)));
    crits.forEach((c) => {
      const occText = fmtOccurrence(c.Occurrence);
      const winText = fmtWindow(c.StartWindow);
      const endWinText = c.EndWindow ? ` · end ${fmtWindow(c.EndWindow)}` : "";
      const isExcl = c.Occurrence && Number(c.Occurrence.Type) === 0 && Number(c.Occurrence.Count || 0) === 0;
      const visitTag = c.RestrictVisit ? `<span class="ptc-cv-pill">Same visit</span>` : "";
      const badges = `
        <span class="ptc-cv-occ ${isExcl ? "ptc-cv-occ--excl" : ""}">${esc(occText)}</span>
        ${winText ? `<span class="ptc-cv-win">${esc(winText + endWinText)}</span>` : ""}
        ${visitTag}
      `;
      items.push(renderCriterionCard(c.Criteria || c, csMap, badges));
    });
    subs.forEach((sg) => {
      const subHtml = renderGroup(sg, csMap);
      if (subHtml) items.push(`<div class="ptc-cv-subgroup">${subHtml}</div>`);
    });

    return `
      <div class="ptc-cv-group">
        <div class="ptc-cv-group-head">${esc(fmtGroupHeader(group))}</div>
        <div class="ptc-cv-group-body">${items.join("")}</div>
      </div>
    `;
  }

  function renderEndStrategy(expr, csMap) {
    const parts = [];
    const es = expr.EndStrategy;
    if (es && es.DateOffset) {
      parts.push(`<strong>Cohort exit:</strong> Fixed offset <code>${esc(es.DateOffset.DateField || "StartDate")} + ${esc(es.DateOffset.Offset)} days</code>`);
    } else if (es && es.CustomEra) {
      const ce = es.CustomEra;
      parts.push(`<strong>Cohort exit:</strong> Continuous drug exposure era of ${renderConceptSetChip(ce.DrugCodesetId, csMap)} (gap ${esc(ce.GapDays || 0)}d, offset ${esc(ce.Offset || 0)}d)`);
    } else {
      parts.push(`<strong>Cohort exit:</strong> End of continuous observation period`);
    }

    const cens = expr.CensoringCriteria || [];
    if (cens.length) {
      parts.push(`<strong>Censoring events (${cens.length}):</strong><div class="ptc-cv-group-body">${cens.map((c) => renderCriterionCard(c, csMap, "")).join("")}</div>`);
    }

    const cw = expr.CensorWindow || {};
    if (cw.startDate || cw.endDate) {
      parts.push(`<strong>Censor window:</strong> <code>${esc(cw.startDate || "any")} .. ${esc(cw.endDate || "any")}</code>`);
    }

    const cs = expr.CollapseSettings;
    if (cs) {
      parts.push(`<strong>Era collapse:</strong> <code>${esc(cs.CollapseType || "ERA")}</code> (pad: ${esc(cs.EraPad || 0)}d)`);
    }
    return parts.map((p) => `<div class="ptc-cv-exit-row">${p}</div>`).join("");
  }

  function renderReadableCirce(expr) {
    if (!expr || typeof expr !== "object" || !expr.PrimaryCriteria) {
      return `<div class="ptc-cv-empty">This file is not a standard OHDSI Circe expression. Switch to the <strong>JSON</strong> tab to inspect its contents.</div>`;
    }

    const conceptSets = Array.isArray(expr.ConceptSets) ? expr.ConceptSets : [];
    const csMap = new Map(conceptSets.map((cs) => [Number(cs.id), cs]));
    const pc = expr.PrimaryCriteria || {};
    const ow = pc.ObservationWindow || { PriorDays: 0, PostDays: 0 };
    const inclRules = Array.isArray(expr.InclusionRules) ? expr.InclusionRules : [];
    const totalConcepts = conceptSets.reduce(
      (acc, cs) => acc + ((cs.expression && Array.isArray(cs.expression.items)) ? cs.expression.items.length : 0),
      0
    );
    const laFindings = detectLookahead(expr);

    const lookaheadBadge = laFindings.length
      ? `<span class="ptc-cv-stat ptc-cv-stat--warn" title="${esc(laFindings.join("; "))}">Post-index window (${laFindings.length})</span>`
      : `<span class="ptc-cv-stat ptc-cv-stat--ok">Zero post-index look-ahead</span>`;

    const primaryCrits = (pc.CriteriaList || []).map((c) => renderCriterionCard(c, csMap, "")).join("");
    const addHtml = expr.AdditionalCriteria ? renderGroup(expr.AdditionalCriteria, csMap) : "";

    const inclHtml = inclRules.length
      ? inclRules.map((rule, i) => `
          <div class="ptc-cv-rule">
            <div class="ptc-cv-rule-head">
              <span class="ptc-cv-rule-num">${i + 1}</span>
              <div>
                <div class="ptc-cv-rule-name">${esc(rule.name || `Rule ${i + 1}`)}</div>
                ${rule.description ? `<div class="ptc-cv-rule-desc">${esc(rule.description)}</div>` : ""}
              </div>
            </div>
            ${renderGroup(rule.expression, csMap)}
          </div>
        `).join("")
      : "";

    const autoOpenCs = totalConcepts <= 30;
    const csHtml = conceptSets.length
      ? conceptSets.map((cs) => {
          const items = (cs.expression && Array.isArray(cs.expression.items)) ? cs.expression.items : [];
          const nExcl = items.filter((it) => it.isExcluded).length;
          const rows = items.map((it) => {
            const c = it.concept || {};
            const cid = c.CONCEPT_ID != null ? c.CONCEPT_ID : "";
            const flags = [];
            if (it.includeDescendants) flags.push(`<span class="ptc-cv-flag ptc-cv-flag--desc">+Desc</span>`);
            if (it.includeMapped) flags.push(`<span class="ptc-cv-flag ptc-cv-flag--map">+Mapped</span>`);
            if (it.isExcluded) flags.push(`<span class="ptc-cv-flag ptc-cv-flag--excl">EXCLUDED</span>`);
            if (c.INVALID_REASON && c.INVALID_REASON !== "V") {
              flags.push(`<span class="ptc-cv-flag ptc-cv-flag--warn">${esc(c.INVALID_REASON_CAPTION || c.INVALID_REASON)}</span>`);
            }
            const hay = `${cid} ${c.CONCEPT_NAME || ""} ${c.VOCABULARY_ID || ""} ${c.CONCEPT_CODE || ""} ${c.DOMAIN_ID || ""}`.toLowerCase();
            return `
              <tr class="${it.isExcluded ? "ptc-cv-row-excl" : ""}" data-cs-hay="${esc(hay)}">
                <td class="ptc-cv-mono"><a href="${ATHENA_TERM}${esc(cid)}" target="_blank" rel="noopener">${esc(cid)}</a></td>
                <td>${esc(c.CONCEPT_NAME || "")}</td>
                <td class="ptc-cv-mono">${esc(c.VOCABULARY_ID || "")} ${esc(c.CONCEPT_CODE || "")}</td>
                <td>${esc(c.DOMAIN_ID || "")}</td>
                <td>${flags.join(" ") || `<span class="ptc-cv-muted">Exact</span>`}</td>
              </tr>
            `;
          }).join("");

          return `
            <details class="ptc-cv-cs" data-cs-id="${esc(cs.id)}" ${autoOpenCs ? "open" : ""}>
              <summary class="ptc-cv-cs-sum">
                <span class="ptc-cv-cs-title"><strong>#${esc(cs.id)}</strong> ${esc(cs.name || "Unnamed concept set")}</span>
                <span class="ptc-cv-cs-meta">${items.length} concept${items.length === 1 ? "" : "s"}${nExcl ? ` (${nExcl} excluded)` : ""}</span>
              </summary>
              <div class="ptc-cv-cs-table-wrap">
                <table class="ptc-cv-cs-table">
                  <thead>
                    <tr>
                      <th>Concept ID</th>
                      <th>Concept Name</th>
                      <th>Vocabulary &amp; Code</th>
                      <th>Domain</th>
                      <th>Scope</th>
                    </tr>
                  </thead>
                  <tbody>${rows}</tbody>
                </table>
              </div>
            </details>
          `;
        }).join("")
      : `<p class="ptc-cv-muted">No concept sets defined.</p>`;

    return `
      <div class="ptc-cv-readable">
        <div class="ptc-cv-stats">
          <span class="ptc-cv-stat">Prior obs: <strong>${esc(ow.PriorDays || 0)}d</strong></span>
          <span class="ptc-cv-stat">Post obs: <strong>${esc(ow.PostDays || 0)}d</strong></span>
          <span class="ptc-cv-stat">Limit: <strong>${esc((pc.PrimaryCriteriaLimit && pc.PrimaryCriteriaLimit.Type) || "All")}</strong> / Qualified: <strong>${esc((expr.QualifiedLimit && expr.QualifiedLimit.Type) || "First")}</strong></span>
          <span class="ptc-cv-stat">Concept sets: <strong>${conceptSets.length}</strong> (${totalConcepts} concepts)</span>
          ${lookaheadBadge}
        </div>

        <section class="ptc-cv-sec">
          <h3 class="ptc-cv-sec-title">1. Cohort Entry Events <span class="ptc-cv-sec-sub">PrimaryCriteria (${(pc.CriteriaList || []).length})</span></h3>
          <div class="ptc-cv-group-body">${primaryCrits || `<p class="ptc-cv-muted">None</p>`}</div>
        </section>

        ${addHtml ? `
          <section class="ptc-cv-sec">
            <h3 class="ptc-cv-sec-title">2. Additional Qualifying Criteria</h3>
            ${addHtml}
          </section>
        ` : ""}

        ${inclHtml ? `
          <section class="ptc-cv-sec">
            <h3 class="ptc-cv-sec-title">${addHtml ? "3" : "2"}. Inclusion Rules <span class="ptc-cv-sec-sub">${inclRules.length} rule${inclRules.length === 1 ? "" : "s"}</span></h3>
            <div class="ptc-cv-rules">${inclHtml}</div>
          </section>
        ` : ""}

        <section class="ptc-cv-sec">
          <h3 class="ptc-cv-sec-title">Cohort Exit &amp; Era Settings</h3>
          <div class="ptc-cv-exit-card">${renderEndStrategy(expr, csMap)}</div>
        </section>

        <section class="ptc-cv-sec" id="ptc-cv-cs-section">
          <div class="ptc-cv-sec-bar">
            <h3 class="ptc-cv-sec-title">Concept Sets <span class="ptc-cv-sec-sub">${conceptSets.length} sets &middot; ${totalConcepts} concepts (IDs link to Athena)</span></h3>
            ${totalConcepts > 8 ? `<input type="search" id="ptc-cv-cs-filter" class="ptc-cv-input" placeholder="Filter concepts by name, code, or ID..." aria-label="Filter concepts" />` : ""}
          </div>
          <div class="ptc-cv-cs-list">${csHtml}</div>
        </section>
      </div>
    `;
  }

  // ---------------------------------------------------------------------------
  // Interactive Collapsible JSON Tree + Syntax-Highlighted Pretty JSON
  // ---------------------------------------------------------------------------

  function jsonPreview(val) {
    if (Array.isArray(val)) return `[${val.length} item${val.length === 1 ? "" : "s"}]`;
    if (val && typeof val === "object") {
      if (val.CONCEPT_NAME) return `{ ${val.CONCEPT_ID}: ${val.CONCEPT_NAME} }`;
      if (val.name && val.id != null) return `{ #${val.id}: ${val.name} }`;
      const keys = Object.keys(val);
      return `{${keys.length} key${keys.length === 1 ? "" : "s"}}`;
    }
    return "";
  }

  function renderJsonTreeNode(key, val, depth, path) {
    const keyHtml = key !== null ? `<span class="ptc-j-key">"${esc(key)}"</span><span class="ptc-j-punct">: </span>` : "";

    if (val === null) {
      return `<div class="ptc-jt-leaf" data-j-path="${esc(path)}">${keyHtml}<span class="ptc-j-null">null</span></div>`;
    }
    if (typeof val === "boolean") {
      return `<div class="ptc-jt-leaf" data-j-path="${esc(path)}">${keyHtml}<span class="ptc-j-bool">${val}</span></div>`;
    }
    if (typeof val === "number") {
      return `<div class="ptc-jt-leaf" data-j-path="${esc(path)}">${keyHtml}<span class="ptc-j-num">${val}</span></div>`;
    }
    if (typeof val === "string") {
      return `<div class="ptc-jt-leaf" data-j-path="${esc(path)}">${keyHtml}<span class="ptc-j-str">"${esc(val)}"</span></div>`;
    }

    const isArr = Array.isArray(val);
    const entries = isArr ? val.map((v, i) => [i, v]) : Object.entries(val);
    if (entries.length === 0) {
      return `<div class="ptc-jt-leaf" data-j-path="${esc(path)}">${keyHtml}<span class="ptc-j-punct">${isArr ? "[]" : "{}"}</span></div>`;
    }

    // Auto-collapse ConceptSets items arrays and deep nodes so initial view is crisp and fast
    const isConceptItems = key === "items" && path.includes("ConceptSets");
    const openByDefault = !isConceptItems && depth < 2 && !(isArr && entries.length > 12);

    const openBrace = isArr ? "[" : "{";
    const closeBrace = isArr ? "]" : "}";
    const childrenHtml = entries
      .map(([k, v]) => renderJsonTreeNode(isArr ? null : k, v, depth + 1, `${path}.${k}`))
      .join("");

    return `
      <details class="ptc-jt-node" ${openByDefault ? "open" : ""} data-j-path="${esc(path)}">
        <summary class="ptc-jt-sum">
          ${keyHtml}<span class="ptc-j-punct">${openBrace}</span>
          <span class="ptc-jt-preview">${esc(jsonPreview(val))}</span>
          <span class="ptc-j-punct ptc-jt-closed-brace">${closeBrace}</span>
        </summary>
        <div class="ptc-jt-children">${childrenHtml}</div>
        <div class="ptc-jt-close"><span class="ptc-j-punct">${closeBrace}</span></div>
      </details>
    `;
  }

  function highlightPrettyJson(prettyText) {
    const escaped = esc(prettyText);
    return escaped.replace(
      /(&quot;(?:\\.|[^&]|&(?!quot;))*?&quot;)(\s*:)?|\b(true|false|null)\b|(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)/g,
      (m, str, colon, kw, num) => {
        if (str) {
          return colon
            ? `<span class="ptc-j-key">${str}</span>${colon}`
            : `<span class="ptc-j-str">${str}</span>`;
        }
        if (kw) return kw === "null" ? `<span class="ptc-j-null">${kw}</span>` : `<span class="ptc-j-bool">${kw}</span>`;
        if (num) return `<span class="ptc-j-num">${num}</span>`;
        return m;
      }
    );
  }

  // ---------------------------------------------------------------------------
  // Lightweight OHDSI SQL Syntax Highlighter
  // ---------------------------------------------------------------------------

  const SQL_TOKEN_RE = /(--[^\n]*)|('(?:''|[^'])*')|(@[a-zA-Z_][a-zA-Z0-9_]*)|\b(SELECT|DISTINCT|FROM|WHERE|JOIN|INNER|LEFT|RIGHT|OUTER|FULL|CROSS|ON|AND|OR|NOT|IN|EXISTS|AS|GROUP BY|ORDER BY|HAVING|UNION|ALL|INSERT|INTO|DELETE|CREATE|TABLE|TEMP|DROP|IF|WITH|CASE|WHEN|THEN|ELSE|END|IS|NULL|BETWEEN|DATEADD|DATEDIFF|CAST|COALESCE|OVER|PARTITION BY|ROW_NUMBER|MIN|MAX|COUNT|SUM|BIGINT|INT|VARCHAR|DATE)\b/gi;

  function highlightSql(sqlText) {
    let out = "";
    let last = 0;
    SQL_TOKEN_RE.lastIndex = 0;
    let m;
    while ((m = SQL_TOKEN_RE.exec(sqlText)) !== null) {
      if (m.index > last) out += esc(sqlText.slice(last, m.index));
      if (m[1]) out += `<span class="ptc-sql-comment">${esc(m[1])}</span>`;
      else if (m[2]) out += `<span class="ptc-j-str">${esc(m[2])}</span>`;
      else if (m[3]) out += `<span class="ptc-sql-param">${esc(m[3])}</span>`;
      else out += `<span class="ptc-sql-kw">${esc(m[4])}</span>`;
      last = SQL_TOKEN_RE.lastIndex;
    }
    if (last < sqlText.length) out += esc(sqlText.slice(last));
    return out;
  }

  // ---------------------------------------------------------------------------
  // Modal Lifecycle & Rendering
  // ---------------------------------------------------------------------------

  function ensureModal() {
    if (modalEl && document.body.contains(modalEl)) return modalEl;
    modalEl = document.createElement("div");
    modalEl.id = "ptc-cohort-modal";
    modalEl.className = "ptc-cv-backdrop";
    modalEl.setAttribute("role", "dialog");
    modalEl.setAttribute("aria-modal", "true");
    modalEl.setAttribute("aria-labelledby", "ptc-cv-title");
    modalEl.hidden = true;
    modalEl.innerHTML = `
      <div class="ptc-cv-dialog">
        <header class="ptc-cv-header">
          <div class="ptc-cv-title-wrap">
            <div class="ptc-cv-kicker" id="ptc-cv-kicker"></div>
            <h2 class="ptc-cv-title" id="ptc-cv-title"></h2>
          </div>
          <div class="ptc-cv-head-actions">
            <a id="ptc-cv-github" class="ptc-btn" href="#" target="_blank" rel="noopener">GitHub &nearr;</a>
            <button type="button" class="ptc-btn ptc-cv-close" id="ptc-cv-close" aria-label="Close cohort viewer">&times; Close</button>
          </div>
        </header>
        <div class="ptc-cv-tabbar" role="tablist" aria-label="Cohort view mode">
          <div class="ptc-cv-tabs">
            <button type="button" role="tab" class="ptc-cv-tab" data-cv-tab="readable">Readable</button>
            <button type="button" role="tab" class="ptc-cv-tab" data-cv-tab="json">JSON</button>
            <button type="button" role="tab" class="ptc-cv-tab" data-cv-tab="sql">SQL</button>
          </div>
          <div class="ptc-cv-actions" id="ptc-cv-actions"></div>
        </div>
        <div class="ptc-cv-body" id="ptc-cv-body"></div>
      </div>
    `;
    document.body.appendChild(modalEl);

    modalEl.addEventListener("click", (e) => {
      if (e.target === modalEl) closeModal();
    });
    modalEl.querySelector("#ptc-cv-close").addEventListener("click", closeModal);
    modalEl.querySelectorAll(".ptc-cv-tab").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (!currentState) return;
        currentState.tab = btn.dataset.cvTab;
        renderActiveTab();
      });
    });

    return modalEl;
  }

  function closeModal() {
    if (!modalEl || modalEl.hidden) return;
    modalEl.hidden = true;
    document.body.classList.remove("ptc-cv-locked");
    if (lastTriggerEl && typeof lastTriggerEl.focus === "function") {
      try { lastTriggerEl.focus(); } catch (_) { /* ignore */ }
    }
    lastTriggerEl = null;
  }

  function renderActiveTab() {
    if (!currentState || !modalEl) return;
    const st = currentState;
    const bodyEl = modalEl.querySelector("#ptc-cv-body");
    const actionsEl = modalEl.querySelector("#ptc-cv-actions");
    const ghEl = modalEl.querySelector("#ptc-cv-github");

    modalEl.querySelectorAll(".ptc-cv-tab").forEach((btn) => {
      const active = btn.dataset.cvTab === st.tab;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
    });

    if (ghEl) {
      ghEl.href = st.tab === "sql" ? st.githubSql : st.githubJson;
    }

    if (st.tab === "sql") {
      actionsEl.innerHTML = `
        <button type="button" class="ptc-btn" id="ptc-cv-copy">Copy SQL</button>
        <button type="button" class="ptc-btn" id="ptc-cv-dl">Download .sql</button>
      `;
      if (st.sqlText == null) {
        bodyEl.innerHTML = `<div class="ptc-cv-loading">Loading OHDSI SQL...</div>`;
        fetchWithFallback(st.sqlPath, st.rawSqlPath)
          .then((txt) => {
            if (currentState !== st) return;
            st.sqlText = txt;
            renderActiveTab();
          })
          .catch((err) => {
            if (currentState !== st) return;
            bodyEl.innerHTML = `<div class="ptc-cv-error">Could not load SQL (${esc(err.message)}). <a href="${esc(st.githubSql)}" target="_blank" rel="noopener">Open on GitHub &nearr;</a></div>`;
          });
        return;
      }
      const nLines = st.sqlText.split("\n").length;
      bodyEl.innerHTML = `
        <div class="ptc-cv-code-meta">${nLines.toLocaleString()} lines &middot; OHDSI multi-dialect SQL</div>
        <pre class="ptc-cv-pre ptc-cv-sql"><code>${highlightSql(st.sqlText)}</code></pre>
      `;
      actionsEl.querySelector("#ptc-cv-copy").addEventListener("click", (e) => copyText(st.sqlText, e.currentTarget));
      actionsEl.querySelector("#ptc-cv-dl").addEventListener("click", () => downloadText(`${st.fileStem}.sql`, st.sqlText, "text/sql;charset=utf-8"));
      return;
    }

    // Readable & JSON tabs both need the parsed JSON
    if (st.jsonRaw == null) {
      actionsEl.innerHTML = "";
      bodyEl.innerHTML = `<div class="ptc-cv-loading">Loading Circe JSON...</div>`;
      fetchWithFallback(st.jsonPath, st.rawJsonPath)
        .then((txt) => {
          if (currentState !== st) return;
          st.jsonRaw = txt;
          try {
            st.jsonObj = JSON.parse(txt);
            st.jsonPretty = JSON.stringify(st.jsonObj, null, 2);
          } catch (e) {
            st.jsonObj = null;
            st.jsonPretty = txt;
          }
          renderActiveTab();
        })
        .catch((err) => {
          if (currentState !== st) return;
          bodyEl.innerHTML = `<div class="ptc-cv-error">Could not load JSON (${esc(err.message)}). <a href="${esc(st.githubJson)}" target="_blank" rel="noopener">Open on GitHub &nearr;</a></div>`;
        });
      return;
    }

    if (st.tab === "readable") {
      actionsEl.innerHTML = `
        <button type="button" class="ptc-btn" id="ptc-cv-copy">Copy JSON</button>
        <button type="button" class="ptc-btn" id="ptc-cv-dl">Download .json</button>
      `;
      actionsEl.querySelector("#ptc-cv-copy").addEventListener("click", (e) => copyText(st.jsonPretty, e.currentTarget));
      actionsEl.querySelector("#ptc-cv-dl").addEventListener("click", () => downloadText(`${st.fileStem}.json`, st.jsonPretty, "application/json;charset=utf-8"));

      bodyEl.innerHTML = renderReadableCirce(st.jsonObj);
      bodyEl.scrollTop = 0;

      // Wire Concept Set jump chips
      bodyEl.querySelectorAll("[data-jump-cs]").forEach((chip) => {
        chip.addEventListener("click", () => {
          const target = bodyEl.querySelector(`details.ptc-cv-cs[data-cs-id="${CSS.escape(chip.dataset.jumpCs)}"]`);
          if (target) {
            target.open = true;
            target.scrollIntoView({ behavior: "smooth", block: "start" });
            target.classList.add("ptc-cv-flash");
            setTimeout(() => target.classList.remove("ptc-cv-flash"), 1200);
          }
        });
      });

      // Wire Concept Set live filter
      const filterInput = bodyEl.querySelector("#ptc-cv-cs-filter");
      if (filterInput) {
        filterInput.addEventListener("input", () => {
          const q = filterInput.value.trim().toLowerCase();
          bodyEl.querySelectorAll("details.ptc-cv-cs").forEach((det) => {
            let visible = 0;
            det.querySelectorAll("tbody tr").forEach((tr) => {
              const match = !q || (tr.dataset.csHay || "").includes(q);
              tr.hidden = !match;
              if (match) visible += 1;
            });
            det.hidden = Boolean(q && visible === 0);
            if (q && visible > 0) det.open = true;
          });
        });
      }
      return;
    }

    // Tab === "json"
    const mode = st.jsonMode || "tree";
    actionsEl.innerHTML = `
      <div class="ptc-cv-seg" role="group" aria-label="JSON display mode">
        <button type="button" class="ptc-cv-seg-btn ${mode === "tree" ? "active" : ""}" data-jmode="tree">Tree</button>
        <button type="button" class="ptc-cv-seg-btn ${mode === "pretty" ? "active" : ""}" data-jmode="pretty">Pretty</button>
      </div>
      ${mode === "tree" ? `<button type="button" class="ptc-btn" id="ptc-cv-expand">Expand all</button><button type="button" class="ptc-btn" id="ptc-cv-collapse">Collapse</button>` : ""}
      <button type="button" class="ptc-btn" id="ptc-cv-copy">Copy JSON</button>
      <button type="button" class="ptc-btn" id="ptc-cv-dl">Download .json</button>
    `;
    actionsEl.querySelectorAll("[data-jmode]").forEach((b) => {
      b.addEventListener("click", () => {
        st.jsonMode = b.dataset.jmode;
        renderActiveTab();
      });
    });
    actionsEl.querySelector("#ptc-cv-copy").addEventListener("click", (e) => copyText(st.jsonPretty, e.currentTarget));
    actionsEl.querySelector("#ptc-cv-dl").addEventListener("click", () => downloadText(`${st.fileStem}.json`, st.jsonPretty, "application/json;charset=utf-8"));

    if (mode === "tree" && st.jsonObj && typeof st.jsonObj === "object") {
      bodyEl.innerHTML = `
        <div class="ptc-cv-json-bar">
          <input type="search" id="ptc-cv-jsearch" class="ptc-cv-input" placeholder="Search keys or values in JSON..." aria-label="Search JSON" />
          <span class="ptc-cv-code-meta" id="ptc-cv-jcount">${st.jsonPretty.split("\n").length.toLocaleString()} lines formatted</span>
        </div>
        <div class="ptc-jt-root" id="ptc-jt-root">${renderJsonTreeNode(null, st.jsonObj, 0, "$")}</div>
      `;
      const jtRoot = bodyEl.querySelector("#ptc-jt-root");
      const expBtn = actionsEl.querySelector("#ptc-cv-expand");
      const colBtn = actionsEl.querySelector("#ptc-cv-collapse");
      if (expBtn) expBtn.addEventListener("click", () => jtRoot.querySelectorAll("details.ptc-jt-node").forEach((d) => { d.open = true; }));
      if (colBtn) colBtn.addEventListener("click", () => jtRoot.querySelectorAll("details.ptc-jt-node").forEach((d, idx) => { d.open = idx === 0; }));

      const searchInput = bodyEl.querySelector("#ptc-cv-jsearch");
      const countSpan = bodyEl.querySelector("#ptc-cv-jcount");
      if (searchInput) {
        let timer = null;
        searchInput.addEventListener("input", () => {
          clearTimeout(timer);
          timer = setTimeout(() => {
            const q = searchInput.value.trim().toLowerCase();
            let matches = 0;
            jtRoot.querySelectorAll(".ptc-jt-match").forEach((el) => el.classList.remove("ptc-jt-match"));
            if (!q) {
              countSpan.textContent = `${st.jsonPretty.split("\n").length.toLocaleString()} lines formatted`;
              return;
            }
            jtRoot.querySelectorAll(".ptc-jt-leaf").forEach((leaf) => {
              if (leaf.textContent.toLowerCase().includes(q)) {
                leaf.classList.add("ptc-jt-match");
                matches += 1;
                let p = leaf.parentElement;
                while (p && p !== jtRoot) {
                  if (p.tagName === "DETAILS") p.open = true;
                  p = p.parentElement;
                }
              }
            });
            countSpan.textContent = `${matches} match${matches === 1 ? "" : "es"}`;
            const first = jtRoot.querySelector(".ptc-jt-match");
            if (first) first.scrollIntoView({ behavior: "smooth", block: "center" });
          }, 120);
        });
      }
    } else {
      const nLines = st.jsonPretty.split("\n").length;
      bodyEl.innerHTML = `
        <div class="ptc-cv-code-meta">${nLines.toLocaleString()} lines &middot; 2-space pretty-printed Circe JSON</div>
        <pre class="ptc-cv-pre ptc-cv-json-pre"><code>${highlightPrettyJson(st.jsonPretty)}</code></pre>
      `;
    }
  }

  function openViewer(opts) {
    ensureModal();
    lastTriggerEl = document.activeElement;
    const id = String(opts.id || "");
    const study = opts.study || "";
    const fileStem = opts.fileStem || id;

    const jsonPath = opts.jsonPath || (study ? `assets/classic_studies/${study}/json/${fileStem}.json` : `assets/cohorts/json/${fileStem}.json`);
    const sqlPath = opts.sqlPath || (study ? `assets/classic_studies/${study}/sql/${fileStem}.sql` : `assets/cohorts/sql/${fileStem}.sql`);
    const rawJsonPath = opts.rawJsonPath || (study ? `classic_studies/${study}/cohorts/json/${fileStem}.json` : `cohorts/json/${fileStem}.json`);
    const rawSqlPath = opts.rawSqlPath || (study ? `classic_studies/${study}/cohorts/sql/${fileStem}.sql` : `cohorts/sql/${fileStem}.sql`);
    const githubJson = opts.githubJson || `${REPO_BLOB_BASE}/${rawJsonPath}`;
    const githubSql = opts.githubSql || `${REPO_BLOB_BASE}/${rawSqlPath}`;

    currentState = {
      id,
      fileStem,
      title: opts.title || `Cohort #${id}`,
      role: opts.role || "OHDSI Cohort Definition",
      provenance: opts.provenance || "",
      tab: opts.initialTab || "readable",
      jsonMode: "tree",
      jsonPath,
      sqlPath,
      rawJsonPath,
      rawSqlPath,
      githubJson,
      githubSql,
      jsonRaw: null,
      jsonObj: null,
      jsonPretty: null,
      sqlText: null,
    };

    modalEl.querySelector("#ptc-cv-kicker").textContent = [currentState.role, currentState.provenance].filter(Boolean).join(" · ");
    modalEl.querySelector("#ptc-cv-title").textContent = currentState.title;
    modalEl.hidden = false;
    document.body.classList.add("ptc-cv-locked");
    renderActiveTab();
    modalEl.querySelector("#ptc-cv-close").focus();
  }

  // Global keyboard & delegated click handlers (registered once across navigation.instant)
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && modalEl && !modalEl.hidden) {
      e.preventDefault();
      e.stopPropagation();
      closeModal();
    }
  }, true);

  document.addEventListener("click", (e) => {
    const trigger = e.target && e.target.closest ? e.target.closest("[data-ptc-cohort]") : null;
    if (!trigger) return;
    e.preventDefault();
    openViewer({
      id: trigger.dataset.ptcCohort,
      fileStem: trigger.dataset.ptcFile || trigger.dataset.ptcCohort,
      study: trigger.dataset.ptcStudy || "",
      title: trigger.dataset.ptcTitle || `Cohort #${trigger.dataset.ptcCohort}`,
      role: trigger.dataset.ptcRole || "Cohort Definition",
      provenance: trigger.dataset.ptcProv || "",
      initialTab: trigger.dataset.ptcTab || "readable",
    });
  });

  if (typeof window.document$ !== "undefined" && window.document$.subscribe) {
    window.document$.subscribe(() => closeModal());
  }

  window.PTCCohortViewer = { open: openViewer, close: closeModal };
})();
