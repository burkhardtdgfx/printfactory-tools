# Programme rund um PrintFactory

Privates Repository für die eigenen Werkzeuge. Jeder Ordner ist ein eigenes Programm mit `build.bat`
(PyInstaller + Inno Setup).

| Ordner | Programm |
|---|---|
| `pmm-analyzer/` | PMM-Analyzer – Analyse von PrintFactory-PMMs und Certify-Reports |
| `proofview/` | ProofView – PDF-Viewer mit Softproof und Preflight |
| `primeview/` | PrimeView (bis 1.7.14 PageView) – PDF-Bearbeitung und Produktionsvorbereitung |
| `argyllcal/` | ArgyllCal – Monitorkalibrierung mit ArgyllCMS |
| `spotpalette/` | SpotPalette – Farbpaletten in CorelDRAW-Volltonpaletten umwandeln |

Versionen: je Programm ein Tag `<programm>-<version>` (z. B. `primeview-1.16.31`), gesetzt erst nach Freigabe.
Gemeinsame Module (`pf_style.py`, `spotlib.py`, `spot_rating.py`) immer in allen Ordnern gleich ändern.
Versionshistorie und Regeln: `claude/VERSIONS.md` im claude.ai-Projekt „Printfactory RIP Software“.
