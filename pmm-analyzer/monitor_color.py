# -*- coding: utf-8 -*-
"""
Farbfelder mit Monitorprofil darstellen (Lab D50 -> Monitor-RGB).

Einstellung: "" = automatisch (Windows-Monitorprofil), "srgb", oder Pfad einer ICC-Datei.
Umrechnung ueber Pillow/LittleCMS: relativ farbmetrisch mit Tiefenkompensierung.
Ist nichts verfuegbar oder schlaegt die Umrechnung fehl, liefert hex() None - der Aufrufer
nimmt dann die normale sRGB-Darstellung.
"""
import os


def _intent(ImageCms):
    it = getattr(ImageCms, "Intent", None)
    return it.RELATIVE_COLORIMETRIC if it is not None else ImageCms.INTENT_RELATIVE_COLORIMETRIC


def _bpc(ImageCms):
    fl = getattr(ImageCms, "Flags", None)
    return fl.BLACKPOINTCOMPENSATION if fl is not None else ImageCms.FLAGS["BLACKPOINTCOMPENSATION"]


class MonitorColor:
    def __init__(self, setting=""):
        self.set_setting(setting)

    def set_setting(self, setting):
        self.setting = setting or ""
        self._t = None
        self._built = False
        self._cache = {}
        self.name = ""

    # ------------------------------------------------------------------
    def _build(self):
        self._built = True
        try:
            from PIL import ImageCms
            dst, name = None, ""
            if self.setting == "srgb":
                dst, name = ImageCms.createProfile("sRGB"), "sRGB"
            elif self.setting and os.path.isfile(self.setting):
                dst = ImageCms.getOpenProfile(self.setting)
                name = (dst.profile.profile_description or "").strip() or os.path.basename(self.setting)
            else:
                try:
                    dst = ImageCms.get_display_profile()
                except Exception:
                    dst = None
                if dst is not None:
                    name = (dst.profile.profile_description or "").strip() or "Monitorprofil"
            if dst is None:
                return
            self._t = ImageCms.buildTransform(ImageCms.createProfile("LAB"), dst, "LAB", "RGB",
                                              _intent(ImageCms), _bpc(ImageCms))
            self.name = name
        except Exception:
            self._t = None

    @property
    def available(self):
        if not self._built:
            self._build()
        return self._t is not None

    def description(self):
        """Name des verwendeten Profils (leer, wenn keins verfuegbar ist)."""
        self.available
        return self.name

    # ------------------------------------------------------------------
    def hex(self, lab):
        """'#rrggbb' fuer Lab (D50) oder None."""
        if not self.available:
            return None
        key = tuple(round(float(v), 2) for v in lab)
        if key in self._cache:
            return self._cache[key]
        try:
            from PIL import Image, ImageCms
            L = min(255, max(0, int(round(key[0] * 255.0 / 100.0))))
            # Pillow-Modus "LAB": a und b als vorzeichenbehaftete Bytes (0 = neutral)
            a = int(round(min(127.0, max(-128.0, key[1])))) & 0xFF
            b = int(round(min(127.0, max(-128.0, key[2])))) & 0xFF
            im = Image.frombytes("LAB", (1, 1), bytes([L, a, b]))
            r, g, bl = ImageCms.applyTransform(im, self._t).getpixel((0, 0))
            out = "#%02x%02x%02x" % (r, g, bl)
        except Exception:
            out = None
        self._cache[key] = out
        return out
