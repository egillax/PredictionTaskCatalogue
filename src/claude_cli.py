"""Call Claude through Claude Code's non-interactive mode (claude -p), which runs on a Claude subscription.

Each call is isolated: replaced system prompt, no tools, no MCP servers, no settings files, empty working directory.
"""
import json
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
CWD = ROOT / "data" / "cache" / "claude_cwd"


def record_text(r):
    return (f"PMID: {r['pmid']}\nTitle: {r['title']}\nJournal: {r['journal']} ({r['year']})\n"
            f"Publication types: {', '.join(r['publication_types'])}\n\nAbstract:\n{r['abstract'] or '(no abstract)'}")


def call(model, effort, prompt, schema, text, attempts=2, timeout=900):
    """Return the result envelope; its structured_output holds the schema-valid answer."""
    CWD.mkdir(parents=True, exist_ok=True)
    cmd = ["claude", "-p", "--model", model, "--effort", effort, "--system-prompt", prompt, "--tools", "",
           "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence",
           "--output-format", "json", "--json-schema", schema]
    error = None
    for _ in range(attempts):
        proc = subprocess.run(cmd, input=text, capture_output=True, text=True, cwd=CWD, timeout=timeout)
        try:
            envelope = json.loads(proc.stdout)
        except json.JSONDecodeError:
            error = (proc.stderr or proc.stdout)[-500:]
            continue
        if proc.returncode == 0 and not envelope.get("is_error") and envelope.get("structured_output"):
            return envelope
        error = json.dumps({k: envelope.get(k) for k in ("subtype", "api_error_status", "result")})[:500]
    raise RuntimeError(error)
