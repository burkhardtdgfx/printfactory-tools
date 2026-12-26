"""Einstellungen (JSON unter %APPDATA%\\PrimeView)."""
from dataclasses import dataclass, field, asdict
import json
import os
import sys


def app_dir():
    """Ordner der .exe bzw. des Projekts."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


OLD_NAME = "PageView"          # bis 1.7.14 hieß das Programm PageView


def config_path():
    base = os.environ.get("APPDATA") or os.path.expanduser("~/.config")
    d = os.path.join(base, "PrimeView")
    if not os.path.isdir(d):
        # erster Start nach der Umbenennung: Einstellungen und Farbzuordnungen aus PageView
        # übernehmen (kopieren – der alte Ordner bleibt unverändert)
        old = os.path.join(base, OLD_NAME)
        if os.path.isdir(old):
            try:
                import shutil
                shutil.copytree(old, d)
            except Exception:
                pass
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "settings.json")


@dataclass
class Settings:
    theme: str = "auto"                 # "auto" | "light" | "dark"
    cmyk_profile: str = ""              # "" = ISO Coated v2 automatisch suchen
    prefer_output_intent: bool = False  # Output Intent der PDF statt ISO Coated v2
    monitor_profile: str = ""           # "" = Windows-Monitorprofil
    view_mode: str = "continuous"       # single | continuous | spread | compare
    cover_single: bool = True           # Doppelseite: Titelseite einzeln
    link_outline: bool = True           # Vergleich, Kette: Umrisse mitkoppeln
    sel_cut_mm: float = 2.0             # Objekte auswählen: Abstand der Schneidekontur in mm
    sel_cut_holes: bool = False         # … Schneidekontur auch an inneren Konturen (Löcher, Punzen)
    sel_cut_round: bool = True          # Schneidekontur mit Abstand: Ecken abrunden
    sel_cut_form: str = "obj"           # Form der Schneidekontur: "obj" Objektkontur | "rect" Rechteck (seit 1.8.38)
    sel_cut_points: bool = False        # Rechteck danach mit bearbeitbaren Punkten
    cut_spot: str = "CutPath"           # Spotfarbe für neue Schneidekonturen (seit 1.8.39; PrintFactory Layout erkennt CutPath)
    cut_flex_spot: str = "Thru-cut"     # Spotfarbe für Flex-cut-Konturen (seit 1.16.0, Punkt 259; Editor legt Flex-cut-Ebene an)
    tool_preview: bool = True           # 270: Vorschau in Ecken/Rundungen schärfen/Glätten
    flex_off_mm: float = 3.0            # 269: Abstand der gekoppelten Flex-cut-Kontur zur Kiss-cut-Kontur
    flex_round: bool = True             # … Ecken abrunden
    cut_ask: bool = True                # beim Öffnen nach fremden Schneide-Spotfarben fragen (umwandeln in cut_spot)
    cut_dedup: bool = True             # Umwandeln: doppelte Schnittkonturen entfernen (seit 1.9.0, Punkt 100)
    cut_close_tol: float = 0.5         # Umwandeln: offene Linien schließen/verketten bis … mm (0 = aus, seit 1.9.12)
    cut_highlight: bool = True          # Schneidekonturen in der Normalansicht magenta hervorheben (nur Anzeige)
    win_geom: str = ""                  # 327: Größe/Lage/Maximiert des Fensters (Qt saveGeometry, Base64)
    panel_w: int = 0                    # 327: Breite der Seitenleiste in px (0 = aus der Miniaturgröße)
    objmgr_w: int = 0                   # 327: Breite des Objektmanagers in px (0 = 420)
    shortcuts: dict = field(default_factory=dict)    # 332: eigene Tastenkürzel {Befehls-ID: "Strg+…; …"}
    presets: list = field(default_factory=list)      # 330: Vorgaben [{"name", "steps": [{"kind", …}]}]
    check_on: bool = True               # 331: Produktionscheck beim Öffnen (still, Ampel in der Statuszeile)
    check_hair_mm: float = 0.1          # 331: Linien dünner als … mm gelten als Haarlinie
    check_off: list = field(default_factory=list)    # 331: ausgeschaltete Prüfungen (Kennungen)
    weed_spot: str = "WeedLine"         # 333: Spotfarbe für Entgitterrahmen und -linien
    weed_frame_mm: float = 5.0          # 333: Abstand des Rahmens zu den Konturen
    weed_gap_mm: float = 3.0            # 333: Mindestabstand der Trennlinien zu den Konturen
    weed_lines: bool = True             # 333: Trennlinien zwischen den Teilen
    rulers_on: bool = False             # 320: Lineale an der Seitenansicht (Hilfslinien gelten nur bis zum Schließen)
    cut_map: dict = field(default_factory=dict)   # Merkliste je Spotfarbname: "always" umwandeln | "never"
    sel_cut_bleed: float = 2.0          # Überfüllung (mm) für Objekte an Schneidekonturen ohne Abstand
    fit_bleed: float = 2.0              # Überfüllung in „Zuschneiden und skalieren“ / „In Einzelobjekte zerlegen“
    fit_bleed_on: bool = False          # … Häkchen „Überfüllung“ in diesen Dialogen
    image_ppi: float = 120.0            # Bilder (JPG/PNG/TIFF) öffnen: Seitengröße aus Pixelmaß und dieser Auflösung
    img_bleed: str = "edges"            # Überfüllung für Bilder: "edges" Kantenpixel verlängern | "mirror" spiegeln
    sel_spot_target: str = "both"       # … Spotfarbe zuordnen: fill | stroke | both
    sel_spot_last: str = ""             # … zuletzt gewählte Spotfarbe
    fit_crop: bool = True               # Zuschneiden und skalieren: auf Inhalt zuschneiden
    fit_bg: bool = True                 # … Hintergrund in Seitengröße ignorieren
    fit_mode: str = "none"              # … none | percent | width | height
    fit_value: float = 100.0            # … Prozent bzw. mm
    fit_margins: list = field(default_factory=lambda: [0.0, 0.0, 0.0, 0.0])   # oben, unten, links, rechts
    fit_link: bool = True               # … alle Ränder gleich
    fit_white: bool = False             # … weißer Rand (Inhalt am Motiv abschneiden)
    fit_fmt_keep: bool = True           # … Endformat: Ausgangsformat beibehalten
    fit_fmt_w: float = 594.0            # … Endformat Breite (mm)
    fit_fmt_h: float = 420.0            # … Endformat Höhe (mm)
    fit_fill: str = ""                  # … Endformat: "" Einpassen | "shrink" Rand schmaler | "crop" Motiv beschneiden
    fit_align: int = 4                  # … Ausrichtung im Endformat (0–8, 4 = Mitte)
    split_gap: float = 3.0              # In Einzelobjekte zerlegen: Abstand zum Zusammenfassen (mm)
    split_bg: bool = True               # … Hintergrund in Seitengröße ignorieren
    split_inner: bool = False           # … Schneidekonturen innerhalb eines Elements mitnehmen (seit 1.9.0)
    pf_invisible: bool = True           # Übergabe an PrintFactory: unsichtbare Elemente entfernen
    bleed_grow_media: bool = True       # Überfüllung über den Seitenrand: Seite beim Speichern/Übergeben erweitern (1.9.10)
    thumb_size: int = 120
    print_scale: str = "shrink"         # shrink | fit | actual
    print_autorotate: bool = True
    page_box: str = "trim"              # Anzeige: trim (Endformat) | media (ganze Seite)
    page_bg: str = "white"              # Seitenhintergrund der Anzeige: white | gray | checker (1.9.12)
    print_box: str = "trim"             # Druck: trim | media
    touch_keyboard: bool = True         # Bildschirmtastatur bei Touch in Eingabefeldern
    spot_library: bool = True           # Spotfarben mit Bibliothekswerten (wie ProofView)
    recolor_alt: str = "lab"            # Farben ersetzen – Alternativfarbe: lab | orig
    recolor_dir: str = ""               # Ordner für Farbzuordnungen ("" = %APPDATA%\\PrimeView\\Farbzuordnungen)
    recolor_tol: float = 0.5            # Toleranz beim Laden von Zuordnungen (Prozentpunkte je Kanal)
    corel_strokes: bool = False         # In CorelDRAW öffnen: Linien in Objekte umwandeln
    corel_flatten: bool = False         # In CorelDRAW öffnen: Form-XObjects auflösen
    corel_doubles: bool = False         # In CorelDRAW öffnen: Doppelkonturen kennzeichnen
    corel_weld: bool = False            # In CorelDRAW öffnen: gleichfarbige Objekte verschmelzen
    corel_hidden: bool = False          # In CorelDRAW öffnen: verdeckte/doppelte Objekte entfernen
    corel_white: bool = False           # In CorelDRAW öffnen: weiße Flächen aussparen und weglassen
    corel_smooth: bool = False          # In CorelDRAW öffnen: Kurven glätten
    cocut_dir: str = ""                 # Ordner für „An CoCut übergeben“ ("" = Dokumente\PrimeView-CoCut bzw. PageView-CoCut)
    cocut_exe: str = ""                 # CoCut-Programm, mit der Datei starten ("" = nicht starten)
    cocut_text: bool = True
    cocut_strokes: bool = True
    cocut_flatten: bool = False
    cocut_weld: bool = True
    cocut_hidden: bool = True
    cocut_white: bool = True
    cocut_smooth: bool = True
    corel_text: bool = True             # In CorelDRAW öffnen: Text in Kurven umwandeln
    pfe_text: bool = False              # In PrintFactory Editor öffnen: Text in Kurven (Aufbereitung erzwingt es)
    pfe_strokes: bool = True            # … Linien in Objekte umwandeln
    pfe_flatten: bool = False
    pfe_weld: bool = True               # … gleichfarbige Objekte verschmelzen
    pfe_hidden: bool = True             # … doppelte und verdeckte Objekte entfernen
    pfe_white: bool = False             # … weiße Flächen aussparen (nur für opake Medien)
    pfe_smooth: bool = True             # … Kurven glätten
    pfe_hair: bool = True               # … Haarlinien auf Mindestbreite setzen
    pfe_hair_mm: float = 0.1            # Mindestbreite in mm
    pfe_hair_all: bool = False          # False = nur Linien mit Breite 0, True = alle dünneren Linien
    corel_exe: str = ""                 # "" = CorelDRW.exe automatisch suchen
    esrgan_exe: str = ""                # Bild hochrechnen (seit 1.9.0): realesrgan-ncnn-vulkan.exe, "" = suchen
    up_ppi: float = 150.0               # … Ziel-Auflösung
    up_method: str = "classic"          # … classic | ai
    up_model: str = "realesrgan-x4plus" # … KI-Modell
    up_sharpen: int = 1                 # … Schärfen 0 aus | 1 leicht | 2 mittel (klassisch)
    up_jpeg: str = "jpeg"               # … JPEG-Bilder: jpeg (Qualität 95) | flate (verlustfrei)
    up_crop: bool = True                # … nur den sichtbaren Ausschnitt beschnittener Bilder (seit 1.9.10)
    up_tile: int = 0                    # … Kachelgröße für Real-ESRGAN (0 = automatisch)
    low_ppi: float = 100.0              # Hinweis in der Statuszeile bei Bildern unter dieser Auflösung (0 = aus)
    rembg_exe: str = ""                 # Bild freistellen mit KI (seit 1.9.6): rembg.exe, "" = suchen
    rembg_model: str = "birefnet-general"   # … rembg-Modell
    cut_small_mm: float = 3.0           # „Kleine Schneidekonturen markieren“: Grenze in mm (seit 1.9.10)
    cutout_method: str = "flood"        # … flood (einfarbiger Hintergrund) | ai (rembg)
    flood_tol: float = 12.0             # … Toleranz in % je Kanal
    flood_soft: float = 1.0             # … Kante weich (Pixel)
    cutout_contour: bool = False        # … danach Schneidekontur aus dem Bildumriss
    cutout_brush: float = 3.0           # … Pinselgröße in % der längeren Bildseite (seit 1.9.7)
    cutout_hard: int = 80               # … Pinselhärte in %
    cutout_defringe: bool = False       # … „Farbsaum entfernen“ (seit 1.9.10)
    cutout_area_model: str = "birefnet-general"   # … Modell für „Lasso mit Modell“ (seit 1.9.10)
    cutout_show_strokes: bool = True    # … Striche in der Vorschau zeigen
    cutout_loupe: bool = True           # … Lupe am Mauszeiger (seit 1.9.10)
    cutout_loupe_zoom: float = 4.0      # … Vergrößerung der Lupe
    cutout_view: str = "result"         # … Ansicht: result / white / black / grey / ghost / red / orig
    grain_amt: float = 2.5              # Körnung (seit 1.9.8): Stärke in % (Vorgabe beim Einschalten)
    grain_mm: float = 0.35              # … Korngröße in mm im Druck
    grain_struct: int = 0               # … Struktur des Originals in % (nur nach „Bild hochrechnen“)
    grain_auto: bool = True             # … nur glatte Flächen
    grain_view_m: float = 0.5           # … Vorschau: Betrachtungsabstand in m
    adjust_loupe: bool = True           # Bild bearbeiten: Lupe über den Vorschaubildern (seit 1.9.11)
    adjust_geom: str = ""               # 351: Größe/Lage des Fensters „Bild bearbeiten“ (Qt saveGeometry, Base64)
    retouch_size: float = 3.0           # Retusche/Kopierstempel: Pinseldurchmesser in % (seit 1.10.1)
    retouch_hard: int = 60              # Retusche: Härte in %
    retouch_opacity: int = 100          # Retusche: Deckkraft in %
    bleed_raster: str = "auto"                     # 235: Überfüllung „auto“ | „vector“ | „raster“
    cocut_frame: bool = False                      # 237: Seitenumriss als Schneidekontur
    cocut_combine: bool = True                     # 237: je Seite und Farbe kombinieren
    weld_gap: float = 0.01                         # 236: Fugen schließen beim Verschmelzen (mm)
    vec_std: dict = field(default_factory=dict)    # 230: eigener Standard (Farbanzahl, Modus, Schwelle)
    vec_visible: bool = True                       # 229: nur sichtbaren Ausschnitt vektorisieren
    vec_opts: dict = field(default_factory=dict)   # Bild vektorisieren (seit 1.11.0): zuletzt gewählte Optionen
    align_page: bool = False            # Ausrichten (seit 1.12.0): an der Seite statt am zuletzt angeklickten Objekt
    shape_keep: bool = False            # Formen (seit 1.12.0): Ausgangsobjekte behalten
    fin_uses: list = field(default_factory=lambda: ["w"])   # 310: „Weiß / Lack …“ – zuletzt angehakte Kanäle
    box_fit: str = "keep"               # Behälter (210, seit 1.15.4): keep | fit | fill | center beim Hineinlegen
    box_drop: bool = False              # Behälter (215, seit 1.15.6): Behälterform entfernen, nur Beschneidung
    clean_covered: bool = False         # „Weggeschnittene Objekte entfernen“ (220): auch verdeckte Objekte
    snap_on: bool = True                # Fang (seit 1.13.0)
    snap_dyn: bool = True               # 336: dynamische Hilfslinien beim Verschieben/Skalieren
    nudge_mm: float = 0.1               # Pfeiltasten: Schrittweite in mm (Umschalt ×10, Strg ×0,1)
    scale_lines: bool = True            # Skalieren: Linienbreiten mitskalieren
    xf_ratio: bool = True               # Leiste: Seitenverhältnis beibehalten
    draw_fill: list = field(default_factory=list)          # Zeichnen: Fläche [] = keine, ["cmyk", [c,m,y,k]], ["spot", Name, Lab, Tonwert]
    draw_stroke: list = field(default_factory=lambda: ["cmyk", [0.0, 0.0, 0.0, 1.0]])
    draw_lw_mm: float = 0.25            # Zeichnen: Konturbreite in mm
    draw_radius_mm: float = 0.0         # Zeichnen: Eckenradius Rechteck
    draw_cut: bool = False              # Zeichnen: als Schneidekontur
    xf_anchor: list = field(default_factory=lambda: [0.0, 0.0])     # Bezugspunkt der Auswahl (seit 1.13.1)
    crop_anchor: list = field(default_factory=lambda: [0.0, 0.0])   # Bezugspunkt beim Beschneiden (seit 1.13.1)
    sel_color_mode: str = "spot"        # Farbe zuordnen (seit 1.13.1): spot | cmyk | rgb | gray
    outline_lw_mm: float = 0.25         # Umriss: Linienstärke (seit 1.14.0)
    color_recent: list = field(default_factory=list)   # Farbe zuordnen: zuletzt verwendet [[Farbart, Werte]] (1.14.0)
    rep_h: list = field(default_factory=lambda: [1, "gap", 5.0, 1])   # Kopieren in Reihe (1.15.2): Anzahl, Art, mm, ±1
    rep_v: list = field(default_factory=lambda: [0, "gap", 5.0, 1])
    objmgr_on: bool = False             # Objektmanager (1.15.2) sichtbar
    retouch_aligned: bool = True        # Retusche: ausgerichtet
    retouch_overlay: bool = False       # Retusche: Quelle als Überlagerung (338)
    adjust_loupe_zoom: float = 4.0      # … Vergrößerung
    screen_dist_m: float = 0.5          # … Abstand Auge–Monitor in m
    screen_pxmm: dict = field(default_factory=dict)   # … abgeglichene Pixel je mm je Monitor (Name → Wert)
    cut_img_thr: int = 50               # Schneidekontur aus Bildumriss: Schwelle in %
    cut_img_min: float = 1.0            # … kleinste Fläche (Inseln/Löcher) in mm²
    cut_img_smooth: int = 1             # … Glätten 0 aus | 1 leicht | 2 mittel | 3 stark
    recent_files: list = field(default_factory=list)
    last_dir: str = ""
    last_save_dir: str = ""             # zuletzt zum Speichern benutzter Ordner (alle Speicherdialoge)
    panel_visible: bool = True
    proofview_exe: str = ""
    last_printer: str = ""
    finish_last: dict = field(default_factory=dict)   # 284: zuletzt benutzte Methode/Deckkraft/… je Kanal (w/g)
    holes: dict = field(default_factory=dict)        # 302: Bohrmarken – zuletzt benutzte Werte
    finish_dpi: int = 300               # 284: Auflösung der Weiß/Lack-Graustufenbilder (Bilder/Verläufe)
    pf_layout_exe: str = ""             # "" = C:\Program Files\PrintFactory\Layout.exe
    pf_editor_exe: str = ""             # "" = C:\Program Files\PrintFactory\Editor.exe              # zuletzt benutzter Drucker (eigener Druckdialog)             # "" = ProofView automatisch suchen

    @classmethod
    def load(cls):
        s = cls()
        try:
            with open(config_path(), "r", encoding="utf-8") as f:
                data = json.load(f)
            for k, v in data.items():
                if hasattr(s, k):
                    setattr(s, k, v)
        except (OSError, ValueError):
            pass
        return s

    def save(self):
        try:
            with open(config_path(), "w", encoding="utf-8") as f:
                json.dump(asdict(self), f, indent=2, ensure_ascii=False)
        except OSError:
            pass
