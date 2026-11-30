# Task Explorer

Search and filter all **170 curated OMOP CDM prediction tasks** by care setting, clinical domain, Time-at-Risk (`TAR`) horizon, or cohort provenance (`T → O` = Target → Outcome cohort IDs). Click any row (or press `Enter`) to inspect cohort definitions, GitHub links to the Circe JSON & OHDSI SQL, empirical validation metrics, PubMed links, and one-click copyable **Python**, **CLI**, and **R** snippets.

<div id="ptc-explorer-root">
  <div class="ptc-controls">
    <input id="ptc-search" type="search" aria-label="Search tasks" placeholder="Search task ID, disease, score, PMID, or cohort ID..." />
    <select id="ptc-setting" aria-label="Filter by care setting">
      <option value="">All Care Settings</option>
      <option value="general_practice">General Practice</option>
      <option value="hospital_icu">Hospital &amp; ICU</option>
      <option value="claims">Claims</option>
      <option value="hospital_ehr">Hospital EHR</option>
    </select>
    <select id="ptc-domain" aria-label="Filter by clinical domain">
      <option value="">All Domains</option>
    </select>
    <select id="ptc-horizon" aria-label="Filter by time horizon">
      <option value="">All Horizons</option>
      <option value="short">Short (&le; 180d)</option>
      <option value="medium">Medium (181–460d / ~1y)</option>
      <option value="long">Long (&gt; 460d / 2–5y)</option>
    </select>
    <select id="ptc-prov" aria-label="Filter by cohort provenance">
      <option value="">All Provenance</option>
      <option value="stock_both">100% Stock PhenotypeLibrary</option>
      <option value="stock_any">Uses Stock PhenotypeLibrary</option>
      <option value="pure_circe">Pure Circe JSON</option>
    </select>
    <button type="button" id="ptc-reset" class="ptc-btn">Reset</button>
    <span id="ptc-count" class="ptc-count">Loading tasks...</span>
  </div>

  <div class="ptc-table-wrap">
    <table class="ptc-table">
      <thead>
        <tr>
          <th class="ptc-sortable" data-sort="task_id" title="Sort by task ID">Task ID &#x21C5;</th>
          <th>Care Setting(s)</th>
          <th class="ptc-sortable" data-sort="domain" title="Sort by domain">Domain &#x21C5;</th>
          <th class="ptc-sortable" data-sort="horizon" title="Sort by horizon">TAR (d) &#x21C5;</th>
          <th>Cohorts (T &rarr; O)</th>
          <th>Validated On</th>
          <th>Summary / Score</th>
        </tr>
      </thead>
      <tbody id="ptc-tbody"></tbody>
    </table>
  </div>

  <div id="ptc-detail" class="ptc-detail" style="display:none;"></div>
</div>
