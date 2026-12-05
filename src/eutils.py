"""Minimal NCBI E-utilities client for PubMed (standard library only)."""
import json
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
IDCONV = "https://pmc.ncbi.nlm.nih.gov/tools/idconv/api/v1/articles/"
TOOL = "prediction-task-catalogue"
MAX_IDS = 9999  # esearch cannot page past 10,000 records
_last_call = 0.0


def _post(url, params, retries=3, method="POST"):
    """Request with NCBI's limit of 3 requests per second without an API key."""
    global _last_call
    query = urllib.parse.urlencode({**params, "tool": TOOL})
    request = urllib.request.Request(url, data=query.encode()) if method == "POST" else urllib.request.Request(f"{url}?{query}")
    for attempt in range(retries):
        wait = 0.4 - (time.monotonic() - _last_call)
        if wait > 0:
            time.sleep(wait)
        _last_call = time.monotonic()
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return response.read()
        except OSError:
            if attempt == retries - 1:
                raise
            time.sleep(2 * (attempt + 1))


def _esearch(term, **extra):
    params = {"db": "pubmed", "term": term, "retmode": "json", **extra}
    return json.loads(_post(BASE + "esearch.fcgi", params))["esearchresult"]


def count(term, mindate=None, maxdate=None):
    extra = {"retmax": 0}
    if mindate:
        extra.update(datetype="pdat", mindate=mindate, maxdate=maxdate)
    return int(_esearch(term, **extra)["count"])


def _month(index):
    return f"{index // 12}/{index % 12 + 1:02d}"


def search_ids(term, lo=1800 * 12, hi=2030 * 12 + 11):
    """All PMIDs for a term, halving the publication-date range (in months) until each part fits."""
    n = count(term, _month(lo), _month(hi))
    if n == 0:
        return []
    if n <= MAX_IDS:
        found = _esearch(term, retmax=MAX_IDS, datetype="pdat", mindate=_month(lo), maxdate=_month(hi))
        return found["idlist"]
    if lo == hi:
        raise RuntimeError(f"More than {MAX_IDS} records in {_month(lo)}")
    mid = (lo + hi) // 2
    return search_ids(term, lo, mid) + search_ids(term, mid + 1, hi)


def pmid_for_doi(doi):
    found = _esearch(f"{doi}[doi]", retmax=5)["idlist"]
    return found[0] if len(found) == 1 else None


def pmid_for_pmcid(pmcid):
    raw = _post(IDCONV, {"ids": pmcid, "format": "json"}, method="GET")
    records = json.loads(raw).get("records", [])
    pmid = records[0].get("pmid") if records else None
    return str(pmid) if pmid else None


def _text(element):
    return "".join(element.itertext()).strip() if element is not None else ""


def _parse(article):
    citation = article.find("MedlineCitation")
    art = citation.find("Article")
    parts = []
    for block in art.findall("Abstract/AbstractText"):
        label = block.get("Label")
        parts.append((f"{label}: " if label else "") + _text(block))
    date = art.find("Journal/JournalIssue/PubDate")
    year = _text(date.find("Year")) if date is not None else ""
    if not year and date is not None:
        year = _text(date.find("MedlineDate"))[:4]
    ids = article.findall("PubmedData/ArticleIdList/ArticleId")
    return {
        "pmid": _text(citation.find("PMID")),
        "title": _text(art.find("ArticleTitle")),
        "abstract": "\n".join(parts),
        "journal": _text(art.find("Journal/Title")),
        "year": year,
        "doi": next((_text(x) for x in ids if x.get("IdType") == "doi"), ""),
        "publication_types": [_text(p) for p in art.findall("PublicationTypeList/PublicationType")],
    }


def fetch(pmids, batch=200):
    """Titles, abstracts and metadata for PMIDs; book records are skipped."""
    records = []
    for i in range(0, len(pmids), batch):
        raw = _post(BASE + "efetch.fcgi", {"db": "pubmed", "id": ",".join(pmids[i:i + batch]), "retmode": "xml"})
        records += [_parse(a) for a in ET.fromstring(raw).iter("PubmedArticle")]
    return records
