"""Assistenz - Hilfsfunktionen fuer das Postfach.

PATCH-MARKE: mailkopien-13-august
Kopie von common.py aus dem Mailprogramm unter start-gmail.
Benutzt nur Bordmittel von Python, keine Fremdpakete.
"""
# Gmail Studio - gemeinsame Hilfsfunktionen

import os
import sys
import json
import re
import time
import logging
import threading
from email.header import decode_header
from email.utils import parsedate_to_datetime, parseaddr
from html import escape, unescape
from html.parser import HTMLParser

try:
    import winsound
except Exception:
    winsound = None

APP_NAME = "Assistenz Post"
VERSION = "3.0"

if getattr(sys, "frozen", False):
    BASE = os.path.dirname(sys.executable)
else:
    BASE = os.path.dirname(os.path.abspath(__file__))

CONFIG_FILE = os.path.join(BASE, "gmail_client_config.json")
DB_FILE = os.path.join(BASE, "mail_vorrat.db")
LOG_FILE = os.path.join(BASE, "gmail_client_error.log")
DOWNLOAD_DEFAULT = os.path.join(os.path.expanduser("~"), "Downloads", "Gmail-Anhänge")

logging.basicConfig(
    filename=LOG_FILE, level=logging.ERROR,
    format="%(asctime)s %(levelname)s %(message)s"
)
log = logging.getLogger("gmail")

DEFAULTS = {
    "accounts": [],
    "active": 0,
    "theme": "dark",
    "high_contrast": False,
    "font_pt": 12,
    "download_dir": DOWNLOAD_DEFAULT,
    "fetch_count": 300,
    "prefetch": True,
    "sounds": True,
    "auto_refresh_min": 5,
    "compact_list": False,
    "auto_font": True,
    "html_view": True,
    "tts_engine": "neuronal",
    "tts_voice": "",
    "tts_voice_win": "",
    "tts_rate": 0,
    "tts_volume": 90,
    "tts_auto": False,
    "geometry": "",
    "split_ratio": 0.34,
}


def load_config():
    cfg = {}
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                cfg = json.load(f)
        except Exception as e:
            log.error(f"load_config: {e}")
    # Migration aus aelteren Versionen
    if "accounts" not in cfg:
        accs = []
        if cfg.get("user") and cfg.get("password"):
            accs.append({
                "name": cfg["user"].split("@")[0],
                "user": cfg["user"],
                "password": cfg["password"],
            })
        cfg["accounts"] = accs
    cfg.pop("user", None)
    cfg.pop("password", None)
    cfg.pop("font_size", None)
    for k, v in DEFAULTS.items():
        cfg.setdefault(k, v)
    return cfg


def save_config(cfg):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    except Exception as e:
        log.error(f"save_config: {e}")


# -- Akustische Rückmeldung ------------------------------------------------
_TONES = {
    "ok": [(880, 70)],
    "cache": [(1500, 25)],
    "load": [(1150, 40)],
    "switch": [(660, 55), (990, 55)],
    "sent": [(700, 70), (1050, 70), (1400, 90)],
    "error": [(320, 220)],
    "new_mail": [(1320, 60), (1320, 60)],
}


def beep(kind="ok", enabled=True):
    if not enabled:
        return
    seq = _TONES.get(kind, _TONES["ok"])
    if not winsound:
        # Ohne winsound (Linux) laeuft der Ton ueber den Tondienst der
        # Assistenz, der die Toene in die Warteschlange stellt.
        try:
            from assi_ton import DIENST
            for f, d in seq:
                DIENST.beep(f, d)
        except Exception as e:
            log.error(f"beep: {e}")
        return

    def _run():
        try:
            for f, d in seq:
                winsound.Beep(f, d)
        except Exception:
            pass

    threading.Thread(target=_run, daemon=True).start()


# -- Text -------------------------------------------------------------------
def decode_hdr(raw):
    if not raw:
        return ""
    try:
        parts = decode_header(raw)
    except Exception:
        return str(raw)
    out = []
    for b, charset in parts:
        if isinstance(b, bytes):
            try:
                out.append(b.decode(charset or "utf-8", errors="replace"))
            except Exception:
                out.append(b.decode("latin-1", errors="replace"))
        else:
            out.append(str(b))
    return "".join(out).strip()


class _Stripper(HTMLParser):
    """Wandelt HTML in gut lesbaren Fliesstext um.
    Absaetze bleiben Absaetze, Listen bekommen Striche, Links werden mit
    ihrer Adresse in Klammern angehaengt."""

    # meta und link haben kein Ende-Tag: Sie duerfen den Zaehler nicht
    # erhoehen, sonst bleibt er haengen und der ganze Text faellt weg.
    SKIP = {"script", "style", "head", "title", "noscript"}
    LEER = {"meta", "link", "br", "hr", "img", "input", "wbr", "col",
            "area", "base", "source", "embed"}
    UMBRUCH = {"br", "p", "div", "tr", "li", "h1", "h2", "h3", "h4", "h5",
               "h6", "blockquote", "section", "article", "header", "footer",
               "table", "ul", "ol", "hr", "form", "pre"}

    def __init__(self, zitat_weg=False):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.skip = 0
        self.href = None
        self.linktext = []
        self.zitat_weg = zitat_weg
        self.zitat = 0      # Tiefe innerhalb eines Zitatblocks

    def _zitat_start(self, tag, attrs):
        if tag == "blockquote":
            return True
        klasse = (dict(attrs).get("class") or "").lower()
        return tag == "div" and "gmail_quote" in klasse

    def handle_starttag(self, tag, attrs):
        if self.zitat_weg:
            if self.zitat:
                if tag not in self.LEER:
                    self.zitat += 1
                return
            if self._zitat_start(tag, attrs):
                self.zitat = 1
                return
        if tag in self.LEER and tag in ("meta", "link"):
            return
        if tag in self.SKIP:
            self.skip += 1
            return
        if self.skip:
            return
        if tag == "a":
            self.href = dict(attrs).get("href")
            self.linktext = []
            return
        if tag == "li":
            self.out.append("\n- ")
        elif tag == "td":
            self.out.append("   ")
        elif tag in self.UMBRUCH:
            self.out.append("\n")

    def handle_startendtag(self, tag, attrs):
        if self.zitat:
            return
        if tag == "br" and not self.skip:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if self.zitat:
            if tag not in self.LEER:
                self.zitat -= 1
                if not self.zitat:
                    self.out.append("\n")
            return
        if tag in self.SKIP:
            if self.skip:
                self.skip -= 1
            return
        if self.skip:
            return
        if tag == "a":
            txt = "".join(self.linktext).strip()
            adr = (self.href or "").strip()
            gueltig = (adr and not adr.startswith(("javascript:", "#", "data:")))
            if txt:
                self.out.append(txt)
                if gueltig and adr not in txt:
                    self.out.append(" (" + adr + ")")
            elif gueltig:
                self.out.append(adr + " ")
            self.href = None
            self.linktext = []
            return
        if tag == "li":
            return          # der naechste Punkt bringt seinen Umbruch mit
        if tag in self.UMBRUCH:
            self.out.append("\n")

    def handle_data(self, data):
        if self.skip or self.zitat:
            return
        # HTML wertet jede Folge von Leerraum - auch Zeilenumbrueche im
        # Quelltext - als ein einzelnes Leerzeichen. Echte Absaetze
        # entstehen nur durch Tags.
        d = re.sub(r"\s+", " ", data)
        if not d:
            return
        if self.href is not None:
            self.linktext.append(d)
        else:
            self.out.append(d)

    def text(self):
        t = "".join(self.out).replace("\xa0", " ").replace("\u200b", "")
        t = re.sub(r"[ \t]+", " ", t)
        t = re.sub(r" *\n *", "\n", t)
        t = re.sub(r"\n{3,}", "\n\n", t)
        return t.strip()


def strip_html(html_text, zitat_weg=False):
    """HTML zu Text. Mit zitat_weg fallen gmail_quote und blockquote
    heraus; bliebe dann nichts uebrig, gilt der ungekuerzte Text."""
    p = _Stripper(zitat_weg=zitat_weg)
    try:
        p.feed(html_text)
        p.close()
        ergebnis = p.text()
        if zitat_weg and not ergebnis:
            return strip_html(html_text)
        return ergebnis
    except Exception as e:
        log.error(f"strip_html: {e}")
        roh = re.sub(r"<[^>]+>", " ", html_text)
        return unescape(re.sub(r"[ \t]+", " ", roh)).strip()


def text_taugt(t):
    """Prueft, ob der Klartext-Teil einer Mail brauchbar ist.
    Manche Absender erzeugen ihn, indem sie nur die Tags entfernen -
    dann stehen dort rohe Entitaeten und alle Absaetze sind weg."""
    if not t or not t.strip():
        return False
    if re.search(r"&(?:[a-zA-Z]{2,10}|#\d{2,5});", t):
        return False          # rohe Entitaeten wie &ouml; oder &nbsp;
    if re.search(r"<(?:br|p|div|table|td|a)\b", t, re.I):
        return False          # uebrig gebliebene Tags
    zeilen = t.count("\n") + 1
    if len(t) > 400 and len(t) / zeilen > 200:
        return False          # eine einzige Bleiwueste
    return True


def to_ts(raw):
    try:
        return int(parsedate_to_datetime(raw).timestamp())
    except Exception:
        return 0


def fmt_ts(ts):
    if not ts:
        return ""
    now = time.localtime()
    t = time.localtime(ts)
    if (t.tm_year, t.tm_yday) == (now.tm_year, now.tm_yday):
        return time.strftime("Heute %H:%M", t)
    if t.tm_year == now.tm_year:
        return time.strftime("%d.%m. %H:%M", t)
    return time.strftime("%d.%m.%Y", t)


def fmt_size(n):
    if not n:
        return ""
    if n >= 1048576:
        return f"{n / 1048576:.1f} MB"
    if n >= 1024:
        return f"{n // 1024} KB"
    return f"{n} B"


def sender_name(raw):
    name, addr = parseaddr(raw or "")
    name = decode_hdr(name)
    return name or addr or (raw or "")


def sender_addr(raw):
    _, addr = parseaddr(raw or "")
    return addr


def safe_filename(name):
    s = re.sub(r'[\\/:*?"<>|\r\n\t]', "_", name or "").strip()
    return s or "anhang.bin"


def unique_path(folder, name):
    path = os.path.join(folder, safe_filename(name))
    base, ext = os.path.splitext(path)
    n = 1
    while os.path.exists(path):
        path = f"{base}_{n}{ext}"
        n += 1
    return path

class _Saeuberer(HTMLParser):
    """Macht aus fremdem Mail-HTML etwas, das gefahrlos angezeigt werden
    kann: Skripte, Stile und Nachladen aus dem Netz fliegen raus, die
    Gliederung bleibt. Farben und Schriften bestimmt hinterher das
    Farbschema der Anwendung - so stimmt der Kontrast immer."""

    ERLAUBT = {
        "p", "br", "div", "span", "b", "strong", "i", "em", "u", "s",
        "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "dl", "dt", "dd",
        "blockquote", "a", "table", "thead", "tbody", "tfoot", "tr", "td",
        "th", "hr", "pre", "code", "small", "sub", "sup", "center", "caption",
    }
    RAUS = {"script", "style", "head", "title", "meta", "link", "iframe",
            "object", "embed", "applet", "form", "input", "button", "select",
            "textarea", "noscript", "svg", "canvas", "map", "area", "base"}
    LEER = {"br", "hr"}
    ATTRIBUTE = {"href", "title", "colspan", "rowspan", "alt"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.skip = 0
        self.offen = []

    def handle_starttag(self, tag, attrs):
        if tag in self.RAUS:
            self.skip += 1
            return
        if self.skip:
            return
        if tag == "img":
            d = dict(attrs)
            quelle = (d.get("src") or "").lower()
            if quelle.startswith(("http://", "https://")):
                # Nichts aus dem Netz nachladen - das waeren auch die
                # Zaehlpixel, mit denen Absender das Lesen verfolgen.
                beschr = escape(d.get("alt") or "Bild")
                self.out.append('<span class="bild">[' + beschr + ']</span>')
            return
        if tag not in self.ERLAUBT:
            return
        teile = [tag]
        for k, v in attrs:
            k = k.lower()
            if k not in self.ATTRIBUTE or v is None:
                continue
            if k == "href" and not v.lower().startswith(
                    ("http://", "https://", "mailto:")):
                continue
            teile.append(k + '="' + escape(v, quote=True) + '"')
        self.out.append("<" + " ".join(teile) + ">")
        if tag not in self.LEER:
            self.offen.append(tag)

    def handle_startendtag(self, tag, attrs):
        if tag in ("br", "hr") and not self.skip:
            self.out.append("<" + tag + ">")
        elif tag == "img":
            self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag in self.RAUS:
            if self.skip:
                self.skip -= 1
            return
        if self.skip or tag not in self.ERLAUBT or tag in self.LEER:
            return
        if tag in self.offen:
            while self.offen:
                offen = self.offen.pop()
                self.out.append("</" + offen + ">")
                if offen == tag:
                    break

    def handle_data(self, data):
        if not self.skip:
            self.out.append(escape(data))

    def ergebnis(self):
        rest = "".join("</" + t + ">" for t in reversed(self.offen))
        return "".join(self.out) + rest


def bereinige_html(html_text):
    """Liefert ein anzeigbares HTML-Bruchstueck ohne Skripte, ohne
    Nachladen aus dem Netz und ohne fremde Farbvorgaben."""
    if not html_text or not html_text.strip():
        return ""
    p = _Saeuberer()
    try:
        p.feed(html_text)
        p.close()
        h = p.ergebnis()
    except Exception as e:
        log.error("bereinige_html: %s" % e)
        return ""
    h = re.sub(r"(?:\s*<br\s*/?>\s*){3,}", "<br><br>", h)
    h = re.sub(r"(<p>\s*</p>\s*){2,}", "<p></p>", h)
    return h.strip()


def hat_struktur(html_text):
    """Lohnt sich die formatierte Anzeige ueberhaupt?"""
    if not html_text:
        return False
    return bool(re.search(r"<(?:h[1-6]|ul|ol|li|table|strong|b|a|blockquote)\b",
                          html_text, re.I))


def entschaerfe_html(html_text):
    """Nimmt dem Mail-HTML die gefaehrlichen Teile, laesst die Gestaltung
    des Absenders aber unangetastet - Farben, Schaltflaechen und Aufbau
    bleiben so, wie er sie gemeint hat.

    Das Nachladen aus dem Netz und die Skriptausfuehrung unterbindet
    zusaetzlich die Anzeige selbst. Das hier ist der Guertel zum
    Hosentraeger."""
    if not html_text:
        return ""
    h = html_text
    h = re.sub(r"<\s*(script|iframe|object|embed|applet|frameset|frame)\b"
               r"[^>]*>.*?<\s*/\s*\1\s*>", "", h, flags=re.I | re.S)
    h = re.sub(r"<\s*(script|iframe|object|embed|applet|link|base|meta)\b"
               r"[^>]*/?>", "", h, flags=re.I)
    h = re.sub(r"\son\w+\s*=\s*\"[^\"]*\"", "", h, flags=re.I)
    h = re.sub(r"\son\w+\s*=\s*'[^']*'", "", h, flags=re.I)
    h = re.sub(r"\son\w+\s*=\s*[^\s>]+", "", h, flags=re.I)
    h = re.sub(r"(href|src|action)\s*=\s*([\"']?)\s*javascript:[^\"'>]*\2",
               r"\1=\2#\2", h, flags=re.I)
    # Rumpf herausloesen, damit unser Rahmen die Schrift bestimmt
    m = re.search(r"<body[^>]*>(.*)</body>", h, flags=re.I | re.S)
    if m:
        h = m.group(1)
    return h.strip()

