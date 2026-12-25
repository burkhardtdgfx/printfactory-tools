"""HTML-Preflight-Bericht."""
import base64
import datetime
import html
import io
import os

from .preflight import CATEGORIES, ERROR, WARN, INFO, OK, sort_findings

LEVEL_TXT = {ERROR: "Fehler", WARN: "Warnung", INFO: "Info", OK: "OK"}


def build_html(pdf_path, findings, summary, profile_label, settings, previews=None):
    """previews: {page_no: PIL.Image} (optional, klein)"""
    findings = sort_findings(findings)
    n_err = sum(f.level == ERROR for f in findings)
    n_warn = sum(f.level == WARN for f in findings)
    status = "Fehler gefunden" if n_err else ("Warnungen" if n_warn else "Keine Probleme")
    status_cls = "error" if n_err else ("warning" if n_warn else "ok")
    now = datetime.datetime.now().strftime("%d.%m.%Y %H:%M")
    e = html.escape

    rows = []
    for cat in CATEGORIES:
        items = [f for f in findings if f.category == cat]
        if not items:
            continue
        rows.append(f'<tr class="cat"><td colspan="3">{e(cat)}</td></tr>')
        for f in items:
            detail = e(f.detail).replace("\n", "<br>")
            rows.append(
                f'<tr><td><span class="pill {f.level}">{LEVEL_TXT[f.level]}</span></td>'
                f'<td>{e(f.title)}</td><td class="d">{detail}</td></tr>')

    prev_html = ""
    if previews:
        parts = []
        for pno in sorted(previews):
            buf = io.BytesIO()
            previews[pno].save(buf, "JPEG", quality=85)
            b64 = base64.b64encode(buf.getvalue()).decode()
            parts.append(f'<figure><img src="data:image/jpeg;base64,{b64}">'
                         f'<figcaption>Seite {pno} – Softproof</figcaption></figure>')
        prev_html = '<h2>Vorschau</h2><div class="prev">' + "".join(parts) + "</div>"

    spots = ", ".join(summary.get("spots") or []) or "keine"
    return f"""<!doctype html>
<html lang="de"><head><meta charset="utf-8">
<title>Preflight – {e(os.path.basename(pdf_path))}</title>
<style>
:root {{ --fg:#1d1f23; --muted:#646b75; --line:#e2e5ea; --bg:#fff; --err:#c62839; --warn:#b97800; --ok:#1f8a4c; --info:#4a6fa5; }}
body {{ font: 14px/1.45 "Segoe UI", system-ui, sans-serif; color:var(--fg); background:var(--bg); margin:32px auto; max-width:1000px; padding:0 16px; }}
h1 {{ font-size:22px; margin:0 0 4px; }} h2 {{ font-size:16px; margin:28px 0 8px; }}
.meta {{ color:var(--muted); }}
.status {{ display:inline-block; margin:14px 0; padding:6px 12px; border-radius:6px; font-weight:600; color:#fff; }}
.status.error {{ background:var(--err); }} .status.warning {{ background:var(--warn); }} .status.ok {{ background:var(--ok); }}
table {{ border-collapse:collapse; width:100%; }}
td {{ border-top:1px solid var(--line); padding:6px 8px; vertical-align:top; }}
td.d {{ color:var(--muted); font-size:13px; }}
tr.cat td {{ font-weight:600; background:#f4f6f8; border-top:2px solid var(--line); }}
.pill {{ font-size:12px; font-weight:600; padding:1px 7px; border-radius:10px; color:#fff; white-space:nowrap; }}
.pill.error {{ background:var(--err); }} .pill.warning {{ background:var(--warn); }}
.pill.ok {{ background:var(--ok); }} .pill.info {{ background:var(--info); }}
dl {{ display:grid; grid-template-columns:max-content 1fr; gap:2px 16px; }} dt {{ color:var(--muted); }}
.prev {{ display:flex; flex-wrap:wrap; gap:16px; }} .prev img {{ max-width:300px; max-height:300px; border:1px solid var(--line); }}
figcaption {{ color:var(--muted); font-size:12px; }}
</style></head><body>
<h1>Preflight-Bericht</h1>
<div class="meta">{e(os.path.basename(pdf_path))} · {now} · ProofView</div>
<div class="status {status_cls}">{status}: {n_err} Fehler, {n_warn} Warnungen</div>
<dl>
<dt>Datei</dt><dd>{e(pdf_path)}</dd>
<dt>Seiten</dt><dd>{summary.get('pages', '?')}</dd>
<dt>PDF/X</dt><dd>{e(summary.get('pdfx') or '–')}</dd>
<dt>Spotfarben</dt><dd>{e(spots)}</dd>
<dt>Softproof-Profil</dt><dd>{e(profile_label or '–')}</dd>
<dt>Grenzwerte</dt><dd>Bilder Warnung &lt; {settings.img_ppi_warn:.0f} ppi, Fehler &lt; {settings.img_ppi_error:.0f} ppi ·
 Farbauftrag {settings.tac_limit:.0f} % · Haarlinie &lt; {settings.hairline_mm:g} mm · Beschnitt ≥ {settings.bleed_min_mm:g} mm</dd>
</dl>
<h2>Prüfergebnisse</h2>
<table>{''.join(rows)}</table>
{prev_html}
</body></html>"""
