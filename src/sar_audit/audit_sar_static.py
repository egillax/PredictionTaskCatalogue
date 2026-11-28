"""Static Circe JSON + OMOP Vocabulary Structural Audit for all 60 non-benchmark SAR tasks.

Inspects all 105 unique target/outcome Circe JSON definitions (93 custom 200001..200093.json + PL cohorts) for:
  1. Look-ahead leakage in InclusionRules / AdditionalCriteria (End.Coeff == +1 and End.Days > 0 or unbounded future)
  2. First=TRUE inside PrimaryCriteria combined with ObservationWindow.PriorDays > 0 (drops pre-washout lifetime-first)
  3. Missing EndStrategy on multi-entry cohorts (QualifiedLimit/ExpressionLimit == 'All' -> era collapse)
  4. Drug route-of-administration leaks (ATC/Ingredient drug sets with includeDescendants=true covering topicals/eye drops/injectables)
  5. Visit-restriction mismatches (task requires hospital/ED care vs outcome cohort has no visit restriction, or vice versa)
  6. Vocabulary hygiene via OMOP concept table (non-standard concepts, invalid/deprecated concepts, missing includeDescendants on high-level classes, ConceptSet sizes)

Outputs:
  data/sar_audit/sar_static_structural_audit.csv
"""
import csv
import json
import pathlib
import re
import subprocess

META_PATH = pathlib.Path("/tmp/sar_60_meta.json")
OUT_CSV = pathlib.Path("/home/egill/github/PredictionTaskCatalogue/data/sar_audit/sar_static_structural_audit.csv")

# Known drug classes/ingredients whose OMOP descendants include non-systemic routes (eye drops, creams, inhalers, parenteral)
ROUTE_RISK_PATTERNS = [
    (r"corticosteroid|prednis|methylprednis|dexamethasone|hydrocortisone|betamethasone|triamcinolone|fluticasone|budesonide|h02ab", "steroid-route-risk(topical/injectable/inhaled)"),
    (r"beta blocking|timolol|metoprolol|propranolol|carvedilol|bisoprolol|atenolol|sotalol|betaxolol|carteolol|c07", "betablocker-route-risk(ophthalmic-timolol)"),
    (r"opioid|morphine|oxycodone|fentanyl|tramadol|codeine|hydromorphone|methadone|buprenorphine|n02a", "opioid-route-risk(cough/antidiarrheal/anesthetic)"),
    (r"fluoroquinolone|ciprofloxacin|levofloxacin|moxifloxacin|ofloxacin|j01ma", "abx-route-risk(ophthalmic/otic-drops)"),
    (r"direct thrombin|b01ae|heparin|enoxaparin|antithrombotic", "anticoag-route-risk(parenteral-vs-oral)"),
]


def inspect_circe(jtxt, role, desc_text):
    flags = []
    details = []
    try:
        expr = json.loads(jtxt)
    except Exception as e:
        return [f"json-parse-error:{e}"], ""

    pc = expr.get("PrimaryCriteria") or {}
    clist = pc.get("CriteriaList") or []
    ow = pc.get("ObservationWindow") or {}
    prior_days = ow.get("PriorDays") or 0
    post_days = ow.get("PostDays") or 0
    prim_limit = (pc.get("PrimaryCriteriaLimit") or {}).get("Type", "")
    qual_limit = (expr.get("QualifiedLimit") or {}).get("Type", "")
    expr_limit = (expr.get("ExpressionLimit") or {}).get("Type", "")
    end_strat = expr.get("EndStrategy")
    csets = expr.get("ConceptSets") or []
    cs_by_id = {cs.get("id"): cs for cs in csets}

    # 1. Primary criteria domains, First=True trap, Visit restriction in PrimaryCriteria
    prim_domains = []
    has_first_in_prim = False
    has_visit_filter = False
    prim_cs_ids = set()
    for crit in clist:
        for dom, body in crit.items():
            prim_domains.append(dom)
            if isinstance(body, dict):
                if body.get("First") is True:
                    has_first_in_prim = True
                if body.get("CodesetId") is not None:
                    prim_cs_ids.add(body.get("CodesetId"))
                if body.get("VisitType") or dom == "VisitOccurrence":
                    has_visit_filter = True
                if body.get("CorrelatedCriteria"):
                    # inspect correlated criteria for visit or lookahead
                    pass

    if has_first_in_prim and prior_days > 0:
        flags.append(f"first-before-washout({prior_days}d)")

    # 2. Missing EndStrategy on All-limit cohort
    if end_strat is None and (expr_limit == "All" or qual_limit == "All"):
        flags.append("missing-EndStrategy(era-collapse-risk)")

    # 3. Inspect AdditionalCriteria & InclusionRules for look-ahead bias & visit restrictions
    def scan_group(grp, ctx_name):
        nonlocal has_visit_filter
        if not isinstance(grp, dict):
            return
        for item in grp.get("CriteriaList") or []:
            crit = item.get("Criteria") or {}
            for dom in crit.keys():
                if dom == "VisitOccurrence":
                    has_visit_filter = True
            occ = item.get("Occurrence") or {}
            occ_type = occ.get("Type")  # 2 = at least, 0 = exactly 0, 1 = at most
            sw = item.get("StartWindow") or {}
            end_w = sw.get("End") or {}
            start_w = sw.get("Start") or {}
            end_coeff = end_w.get("Coeff")
            end_days = end_w.get("Days")
            # Future window check on TARGET cohorts (requiring or excluding future events after Day 0!)
            if role == "target" and end_coeff == 1:
                if end_days is None:
                    flags.append(f"LOOKAHEAD-UNBOUNDED({ctx_name})")
                elif end_days > 0:
                    # Note: 0..+1d visit overlap is minor; >1d is real look-ahead!
                    if end_days > 1:
                        flags.append(f"LOOKAHEAD-+{end_days}d({ctx_name})")
                    else:
                        details.append(f"+1d window in {ctx_name}")
            if role == "target" and start_w.get("Coeff") == 1 and (start_w.get("Days") or 0) > 0:
                flags.append(f"FUTURE-START-+{start_w.get('Days')}d({ctx_name})")
        for sub in grp.get("Groups") or []:
            scan_group(sub, ctx_name)

    if expr.get("AdditionalCriteria"):
        scan_group(expr["AdditionalCriteria"], "AdditionalCriteria")
    for idx, ir in enumerate(expr.get("InclusionRules") or []):
        ir_name = (ir.get("name") or f"IR{idx}")[:28]
        scan_group(ir.get("expression"), f"IR:{ir_name}")
        # Also check CorrelatedCriteria nested inside PrimaryCriteria
    for crit in clist:
        for dom, body in crit.items():
            if isinstance(body, dict) and body.get("CorrelatedCriteria"):
                scan_group(body["CorrelatedCriteria"], "PrimCorr")

    # 4. Inspect ConceptSets for drug route risks, empty sets, missing descendants
    n_items_total = 0
    n_no_desc = 0
    n_excl = 0
    route_hits = set()
    for csid in prim_cs_ids:
        cs = cs_by_id.get(csid) or {}
        cs_name = cs.get("name") or ""
        items = (cs.get("expression") or {}).get("items") or []
        if not items:
            flags.append(f"empty-concept-set({csid})")
        for it in items:
            n_items_total += 1
            con = it.get("concept") or {}
            cname = str(con.get("CONCEPT_NAME") or "")
            dom_id = str(con.get("DOMAIN_ID") or "")
            cclass = str(con.get("CONCEPT_CLASS_ID") or "")
            inc_d = bool(it.get("includeDescendants"))
            is_ex = bool(it.get("isExcluded"))
            if is_ex:
                n_excl += 1
            if not inc_d and cclass in ("Clinical Finding", "Ingredient", "ATC 4th", "ATC 3rd", "ATC 5th", "Disorder"):
                n_no_desc += 1
            if dom_id == "Drug" and inc_d and not is_ex and cclass in ("Ingredient", "ATC 4th", "ATC 3rd", "ATC 5th", "ATC 2nd", "ATC 1st"):
                combo = f"{cs_name} {cname}".lower()
                for pat, rtag in ROUTE_RISK_PATTERNS:
                    if re.search(pat, combo):
                        route_hits.add(rtag)

    for rh in sorted(route_hits):
        if n_excl == 0:
            flags.append(rh)

    if n_no_desc > 0:
        flags.append(f"missing-descendants({n_no_desc}/{n_items_total})")

    # 5. Visit-restriction vs task description check
    dl = (desc_text or "").lower()
    wants_hosp = bool(re.search(r"hospitali[sz]|requiring hospital|admitted to hospital|discharged after|emergency department|ed visit|inpatient|hospital admission", dl))
    if wants_hosp and not has_visit_filter:
        flags.append("missing-hospital/ED-visit-restriction")

    details.append(f"dom={','.join(sorted(set(prim_domains)))};items={n_items_total}(excl={n_excl});prior={prior_days}d;lim={prim_limit}/{qual_limit}/{expr_limit};end={'yes' if end_strat else 'none'};visitF={has_visit_filter}")
    return flags, " | ".join(details)


def main():
    data = json.load(META_PATH.open(encoding="utf-8"))
    tasks = data["tasks"]
    cohorts = data["cohorts"]

    # Check non-standard / invalid concepts via duckyS.duckdb concept table in one batch R/Python call
    all_cids = set()
    for c in cohorts.values():
        for it in c.get("concept_items") or []:
            all_cids.add(int(it["concept_id"]))

    # Query duckyS.duckdb vocab via Rscript (wrapped in systemd-run) to flag non-standard or invalid concepts
    cid_list = ",".join(str(x) for x in sorted(all_cids))
    r_code = f"""
    library(DBI); library(duckdb); library(jsonlite)
    con <- dbConnect(duckdb(), '/home/egill/database/duckyS.duckdb', read_only=TRUE, config=list(memory_limit='1500MB', threads='2'))
    df <- dbGetQuery(con, "SELECT concept_id, concept_name, vocabulary_id, domain_id, concept_class_id, standard_concept, invalid_reason FROM concept WHERE concept_id IN ({cid_list})")
    dbDisconnect(con, shutdown=TRUE)
    cat(toJSON(df, auto_unbox=TRUE))
    """
    proc = subprocess.run(
        ["systemd-run", "--user", "--scope", "-p", "MemoryMax=2500M", "-p", "MemorySwapMax=0", "Rscript", "-e", r_code],
        capture_output=True, text=True, check=True,
    )
    # stdout may have duckdb notices before JSON '['
    raw_out = proc.stdout
    jstart = raw_out.find("[")
    vocab_rows = json.loads(raw_out[jstart:]) if jstart >= 0 else []
    vocab = {int(r["concept_id"]): r for r in vocab_rows}

    out_rows = []
    flag_counts = {}
    for t in tasks:
        tc = cohorts[str(t["target_cid"])]
        oc = cohorts[str(t["outcome_cid"])]
        t_flags, t_det = inspect_circe(tc["json"], "target", t["target_desc"])
        o_flags, o_det = inspect_circe(oc["json"], "outcome", t["outcome_desc"])

        # Check vocabulary validity on target & outcome primary concept items
        for side, coh, flist in [("target", tc, t_flags), ("outcome", oc, o_flags)]:
            if coh["error"]:
                flist.append(f"circe-compile-error:{coh['error'][:40]}")
            non_std = 0
            inv = 0
            for it in coh.get("concept_items") or []:
                vr = vocab.get(int(it["concept_id"]))
                if not vr:
                    continue
                if vr.get("standard_concept") not in ("S", "C"):
                    non_std += 1
                if vr.get("invalid_reason"):
                    inv += 1
            if non_std:
                flist.append(f"non-standard-concepts({non_std})")
            if inv:
                flist.append(f"invalid-deprecated-concepts({inv})")

        all_f = [f"T:{x}" for x in t_flags] + [f"O:{x}" for x in o_flags]
        for x in t_flags + o_flags:
            k = x.split("(")[0]
            flag_counts[k] = flag_counts.get(k, 0) + 1

        out_rows.append({
            "priority": t["priority"],
            "task_id": t["task_id"],
            "group": t["group"],
            "target_cid": t["target_cid"],
            "outcome_cid": t["outcome_cid"],
            "tar": f"{t['tar_start']}..{t['tar_end']}",
            "outcome_kind": t["outcome_kind"],
            "target_source": t["target_source"],
            "outcome_source": t["outcome_source"],
            "target_desc": t["target_desc"],
            "outcome_desc": t["outcome_desc"],
            "n_static_flags": len(all_f),
            "static_flags": "; ".join(all_f),
            "target_structure": t_det,
            "outcome_structure": o_det,
            "sar_existing_notes": t["notes"],
        })

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out_rows[0].keys()))
        w.writeheader()
        w.writerows(out_rows)

    print(f"Wrote static audit for {len(out_rows)} SAR tasks -> {OUT_CSV}")
    print("Static flag counts across 60 SAR tasks:")
    for k, v in sorted(flag_counts.items(), key=lambda x: -x[1]):
        print(f"  {k:45s}: {v}")
    print("\n=== TASKS WITH HIGH-SEVERITY STATIC FLAGS (LOOKAHEAD / ROUTE / MISSING-HOSP / FIRST-WASHOUT / NON-STD / INVALID) ===")
    for r in out_rows:
        sf = r["static_flags"]
        if any(k in sf for k in ("LOOKAHEAD", "FUTURE", "route-risk", "missing-hospital", "first-before-washout", "non-standard", "invalid-deprecated", "missing-descendants", "empty-concept", "compile-error")):
            print(f"  [{r['priority'][:10]}] {r['task_id']:10s} | {r['target_desc'][:32]:32s} -> {r['outcome_desc'][:28]:28s} | {sf}")


if __name__ == "__main__":
    main()
