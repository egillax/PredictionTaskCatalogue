---
hide:
  - navigation
  - toc
---

# Task Explorer

<p class="ptc-explorer-intro">
Filter all 170 OMOP CDM prediction tasks by care setting, clinical domain, time-at-risk horizon, or cohort provenance. Select a task to inspect its target and outcome definitions, documented deviations from the cited paper, empirical validation results, and Python, CLI, or R code.
</p>

<div id="ptc-explorer-root">
  <div class="ptc-toolbar">
    <div class="ptc-controls">
      <input id="ptc-search" type="search" aria-label="Filter tasks" placeholder="Filter by task, disease, score, or PMID" />
      <select id="ptc-setting" aria-label="Filter by care setting">
        <option value="">All Care Settings</option>
        <option value="general_practice">General Practice</option>
        <option value="hospital_icu">Hospital &amp; ICU</option>
        <option value="claims">Claims</option>
        <option value="hospital_ehr">Hospital EHR</option>
      </select>
      <button type="button" id="ptc-filter-toggle" class="ptc-btn ptc-filter-toggle" aria-expanded="false">Filters</button>
      <div id="ptc-secondary-filters" class="ptc-secondary-filters">
        <select id="ptc-domain" aria-label="Filter by clinical domain">
          <option value="">All Domains</option>
        </select>
        <select id="ptc-horizon" aria-label="Filter by time horizon">
          <option value="">All Horizons</option>
          <option value="short">Short (&le; 180d)</option>
          <option value="medium">Medium (181&ndash;460d / ~1y)</option>
          <option value="long">Long (&gt; 460d / 2&ndash;5y)</option>
        </select>
        <select id="ptc-prov" aria-label="Filter by cohort provenance">
          <option value="">All Provenance</option>
          <option value="stock_both">100% Stock PhenotypeLibrary</option>
          <option value="stock_any">Uses Stock PhenotypeLibrary</option>
          <option value="pure_circe">Pure Circe JSON</option>
        </select>
      </div>
      <button type="button" id="ptc-reset" class="ptc-btn">Reset</button>
    </div>
    <div class="ptc-status-bar">
      <span id="ptc-count" class="ptc-count">Loading tasks...</span>
      <div id="ptc-chips" class="ptc-chips" aria-label="Active filters"></div>
      <span class="ptc-kbd-hint">Keys: <kbd>/</kbd> search &middot; <kbd>&uarr;</kbd><kbd>&darr;</kbd> navigate</span>
    </div>
  </div>

  <div class="ptc-workspace">
    <div class="ptc-master">
      <div class="ptc-table-wrap">
        <table class="ptc-table">
          <colgroup>
            <col class="ptc-col-task" />
            <col class="ptc-col-setting" />
            <col class="ptc-col-domain" />
            <col class="ptc-col-tar" />
          </colgroup>
          <thead>
            <tr>
              <th class="ptc-sortable" data-sort="task_id" aria-sort="none" title="Sort by task ID">Task <span class="ptc-sort-icon">&updownarrow;</span></th>
              <th>Setting</th>
              <th class="ptc-sortable" data-sort="domain" aria-sort="none" title="Sort by clinical domain">Domain <span class="ptc-sort-icon">&updownarrow;</span></th>
              <th class="ptc-sortable ptc-col-num" data-sort="horizon" aria-sort="none" title="Sort by horizon">TAR (d) <span class="ptc-sort-icon">&updownarrow;</span></th>
            </tr>
          </thead>
          <tbody id="ptc-tbody"></tbody>
        </table>
      </div>
      <div id="ptc-cards" class="ptc-card-list" role="list"></div>
    </div>

    <aside id="ptc-detail" class="ptc-detail" aria-live="polite"></aside>
  </div>
</div>
