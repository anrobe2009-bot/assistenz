"""Assistenz - der IMAP-Kern.

PATCH-MARKE: mailkopien-13-august
Kopie von imap_core.py aus dem Mailprogramm unter start-gmail,
umbenannt und auf eine eigene Ablage gestellt. Das Original
bleibt dort und laeuft weiter.

Kopiert statt verwiesen, weil beim Verpacken als Anwendung nur
der eigene Ordner mitkommt. Wer im Mailprogramm etwas
verbessert, muss es hier nachziehen.
"""
# Gmail Studio - IMAP-Kern, lokaler Cache, Synchronisation

import imaplib
import smtplib
import email
import sqlite3
import json
import re
import time
import threading
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders

from assi_mailhilfen import (log, decode_hdr, strip_html,
                             text_taugt, to_ts, sender_name,
                             sender_addr, DB_FILE)

IMAP_HOST = "imap.gmail.com"
IMAP_PORT = 993
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465

imaplib._MAXLINE = 10_000_000

# Hochzaehlen, sobald sich die Aufbereitung der Mailtexte aendert.
TEXT_VERSION = 3


def friendly_error(err):
    """IMAP-Rohmeldungen in verständlichen Klartext übersetzen."""
    s = str(err)
    low = s.lower()
    if "too many arguments" in low:
        return ("Anmeldung abgelehnt: die Gmail-Adresse enthält ein Leerzeichen "
                "oder ein ungültiges Zeichen. Bitte unter Einstellungen prüfen.")
    if "application-specific password" in low:
        return "Google verlangt für dieses Konto ein App-Passwort."
    if "invalid credentials" in low or "authenticationfailed" in low \
            or "authentication failed" in low:
        return ("Anmeldung fehlgeschlagen: Adresse oder App-Passwort stimmt nicht. "
                "Das normale Kontopasswort funktioniert bei Google nicht.")
    if "imap access" in low or "imap is disabled" in low:
        return "IMAP ist für dieses Konto in den Gmail-Einstellungen abgeschaltet."
    if "lookup failed" in low or "getaddrinfo" in low or "11001" in low:
        return "Keine Netzwerkverbindung zu Google."
    if "timed out" in low or "timeout" in low:
        return "Zeitüberschreitung: Google antwortet nicht."
    if "too many simultaneous" in low:
        return "Zu viele gleichzeitige Verbindungen. Bitte kurz warten."
    return s


# ===========================================================================
# Lokaler Cache
# ===========================================================================
class MailStore:
    """SQLite-Cache. Liste und bereits gelesene Texte sind sofort verfügbar,
    auch direkt nach Programmstart und ohne Netz."""

    def __init__(self, path=DB_FILE):
        self.lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self._init()

    def _init(self):
        with self.lock:
            self.db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS messages(
                    acct TEXT NOT NULL,
                    uid INTEGER NOT NULL,
                    subject TEXT, sender TEXT, sender_addr TEXT,
                    ts INTEGER, size INTEGER,
                    unread INTEGER DEFAULT 1,
                    has_att INTEGER DEFAULT 0,
                    PRIMARY KEY(acct, uid));
                CREATE TABLE IF NOT EXISTS bodies(
                    acct TEXT NOT NULL,
                    uid INTEGER NOT NULL,
                    body TEXT, atts TEXT, fetched INTEGER, html TEXT,
                    PRIMARY KEY(acct, uid));
                CREATE INDEX IF NOT EXISTS idx_msg ON messages(acct, ts DESC);
            """)
            # Aendert sich die Art, wie Mailtexte aufbereitet werden, muessen
            # die alten Texte weg - sonst bleibt die Verbesserung unsichtbar.
            # Aeltere Datenbanken kennen die Spalte fuer HTML noch nicht
            spalten = [r[1] for r in
                       self.db.execute("PRAGMA table_info(bodies)").fetchall()]
            if "html" not in spalten:
                self.db.execute("ALTER TABLE bodies ADD COLUMN html TEXT")
            stand = self.db.execute("PRAGMA user_version").fetchone()[0]
            if stand < TEXT_VERSION:
                self.db.execute("DELETE FROM bodies")
                self.db.execute(f"PRAGMA user_version = {TEXT_VERSION}")
                if stand:
                    log.error(f"Textaufbereitung neu (Stand {stand} -> "
                              f"{TEXT_VERSION}), Zwischenspeicher geleert.")
            self.db.commit()

    # -- Kopfdaten --
    def known_uids(self, acct):
        with self.lock:
            rows = self.db.execute(
                "SELECT uid FROM messages WHERE acct=?", (acct,)).fetchall()
        return {r["uid"] for r in rows}

    def upsert_messages(self, acct, msgs):
        if not msgs:
            return
        with self.lock:
            self.db.executemany(
                "INSERT OR REPLACE INTO messages"
                "(acct,uid,subject,sender,sender_addr,ts,size,unread,has_att)"
                " VALUES(?,?,?,?,?,?,?,?,?)",
                [(acct, m["uid"], m["subject"], m["sender"], m["sender_addr"],
                  m["ts"], m["size"], int(m["unread"]), int(m["has_att"]))
                 for m in msgs])
            self.db.commit()

    def update_flags(self, acct, flags):
        if not flags:
            return
        with self.lock:
            self.db.executemany(
                "UPDATE messages SET unread=? WHERE acct=? AND uid=?",
                [(int(unread), acct, uid) for uid, unread in flags.items()])
            self.db.commit()

    def set_unread(self, acct, uid, unread):
        with self.lock:
            self.db.execute("UPDATE messages SET unread=? WHERE acct=? AND uid=?",
                            (int(unread), acct, uid))
            self.db.commit()

    def delete_uids(self, acct, uids):
        if not uids:
            return
        with self.lock:
            self.db.executemany("DELETE FROM messages WHERE acct=? AND uid=?",
                                [(acct, u) for u in uids])
            self.db.executemany("DELETE FROM bodies WHERE acct=? AND uid=?",
                                [(acct, u) for u in uids])
            self.db.commit()

    def list_messages(self, acct, filter_text="", only_unread=False, limit=500):
        sql = "SELECT * FROM messages WHERE acct=?"
        args = [acct]
        if only_unread:
            sql += " AND unread=1"
        if filter_text:
            sql += " AND (subject LIKE ? OR sender LIKE ? OR sender_addr LIKE ?)"
            like = f"%{filter_text}%"
            args += [like, like, like]
        sql += " ORDER BY ts DESC LIMIT ?"
        args.append(limit)
        with self.lock:
            rows = self.db.execute(sql, args).fetchall()
        return [dict(r) for r in rows]

    def count_unread(self, acct):
        with self.lock:
            r = self.db.execute(
                "SELECT COUNT(*) c FROM messages WHERE acct=? AND unread=1",
                (acct,)).fetchone()
        return r["c"] if r else 0

    # -- Texte --
    def get_body(self, acct, uid):
        with self.lock:
            r = self.db.execute(
                "SELECT body, atts, html FROM bodies WHERE acct=? AND uid=?",
                (acct, uid)).fetchone()
        if not r:
            return None
        try:
            atts = json.loads(r["atts"] or "[]")
        except Exception:
            atts = []
        return r["body"] or "", atts, (r["html"] or "")

    def put_body(self, acct, uid, body, atts, html=""):
        with self.lock:
            self.db.execute(
                "INSERT OR REPLACE INTO bodies"
                "(acct,uid,body,atts,fetched,html) VALUES(?,?,?,?,?,?)",
                (acct, uid, body, json.dumps(atts, ensure_ascii=False),
                 int(time.time()), html or ""))
            self.db.execute("UPDATE messages SET has_att=? WHERE acct=? AND uid=?",
                            (1 if atts else 0, acct, uid))
            self.db.commit()

    def has_body(self, acct, uid):
        with self.lock:
            r = self.db.execute(
                "SELECT 1 FROM bodies WHERE acct=? AND uid=?", (acct, uid)).fetchone()
        return r is not None

    def purge_account(self, acct):
        with self.lock:
            self.db.execute("DELETE FROM messages WHERE acct=?", (acct,))
            self.db.execute("DELETE FROM bodies WHERE acct=?", (acct,))
            self.db.commit()


# ===========================================================================
# Konto
# ===========================================================================
class Account:
    """Drei getrennte IMAP-Verbindungen je Konto:
       ui   - Mail öffnen, löschen (wird nie blockiert)
       list - Synchronisation
       bg   - Vorabladen, Flags setzen
    """

    SLOTS = ("ui", "list", "bg")

    def __init__(self, name, user, password):
        # imaplib setzt NUR das Passwort in Anführungszeichen, den Benutzer
        # nicht. Ein Leerzeichen in der Adresse erzeugt sonst
        # "LOGIN command error: BAD Too many arguments provided".
        # Google-App-Passwörter werden in Vierergruppen angezeigt, die
        # Leerzeichen gehören nicht dazu.
        self.user = re.sub(r"\s+", "", user or "")
        self.password = re.sub(r"\s+", "", password or "")
        self.name = name or self.user
        self.key = self.user.lower()
        self.conns = {s: None for s in self.SLOTS}
        self.locks = {s: threading.RLock() for s in self.SLOTS}
        self.unread = 0
        self.online = False
        self.parts = {}          # uid -> Liste der MIME-Teile der offenen Mail
        self.parts_lock = threading.Lock()

    # -- Verbindung --
    def _login(self, slot):
        c = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT, timeout=45)
        c.login(self.user, self.password)
        c.select("INBOX")
        self.conns[slot] = c
        self.online = True

    def _drop(self, slot):
        try:
            if self.conns[slot]:
                self.conns[slot].logout()
        except Exception:
            pass
        self.conns[slot] = None

    def _call(self, fn, slot="ui"):
        with self.locks[slot]:
            last = None
            for attempt in (1, 2):
                try:
                    if self.conns[slot] is None:
                        self._login(slot)
                    return fn(self.conns[slot])
                except Exception as e:
                    last = e
                    log.error(f"[{self.user}/{slot}] Versuch {attempt}: {e}")
                    self._drop(slot)
            self.online = False
            raise RuntimeError(friendly_error(last))

    def close(self):
        for s in self.SLOTS:
            with self.locks[s]:
                self._drop(s)
        self.online = False

    def keepalive(self):
        for s in self.SLOTS:
            with self.locks[s]:
                if self.conns[s] is None:
                    continue
                try:
                    self.conns[s].noop()
                except Exception:
                    self._drop(s)

    # -- Synchronisation --
    @staticmethod
    def _chunks(seq, n):
        for i in range(0, len(seq), n):
            yield seq[i:i + n]

    def _server_uids(self):
        def op(c):
            typ, data = c.uid("search", None, "ALL")
            return [int(x) for x in (data[0].split() if data and data[0] else [])]

        return self._call(op, "list")

    def _fetch_headers(self, uids):
        out = []
        for chunk in self._chunks(uids, 100):
            uid_set = ",".join(str(u) for u in chunk)

            def op(c, s=uid_set):
                typ, raw = c.uid("fetch", s,
                                 "(UID FLAGS RFC822.SIZE RFC822.HEADER)")
                return raw

            raw = self._call(op, "list")
            for item in raw or []:
                if not isinstance(item, tuple) or len(item) < 2:
                    continue
                prefix = item[0].decode("utf-8", "replace")
                mu = re.search(r"UID (\d+)", prefix)
                if not mu:
                    continue
                ms = re.search(r"RFC822\.SIZE (\d+)", prefix)
                mf = re.search(r"FLAGS \(([^)]*)\)", prefix)
                try:
                    msg = email.message_from_bytes(item[1])
                except Exception as e:
                    log.error(f"header parse: {e}")
                    continue
                frm = decode_hdr(msg.get("From", ""))
                ctype = (msg.get("Content-Type", "") or "").lower()
                out.append({
                    "uid": int(mu.group(1)),
                    "subject": decode_hdr(msg.get("Subject", "")) or "(kein Betreff)",
                    "sender": sender_name(msg.get("From", "")) or frm,
                    "sender_addr": sender_addr(msg.get("From", "")),
                    "ts": to_ts(msg.get("Date", "")),
                    "size": int(ms.group(1)) if ms else 0,
                    "unread": "\\Seen" not in (mf.group(1) if mf else ""),
                    "has_att": 1 if "multipart/mixed" in ctype else 0,
                })
        return out

    def _fetch_flags(self, uids):
        flags = {}
        for chunk in self._chunks(uids, 500):
            uid_set = ",".join(str(u) for u in chunk)

            def op(c, s=uid_set):
                typ, raw = c.uid("fetch", s, "(FLAGS)")
                return raw

            raw = self._call(op, "list")
            for item in raw or []:
                line = item[0] if isinstance(item, tuple) else item
                if isinstance(line, bytes):
                    line = line.decode("utf-8", "replace")
                mu = re.search(r"UID (\d+)", line or "")
                mf = re.search(r"FLAGS \(([^)]*)\)", line or "")
                if mu:
                    flags[int(mu.group(1))] = "\\Seen" not in (mf.group(1) if mf else "")
        return flags

    def sync(self, store, limit=300):
        """Nur Neues holen. Rückgabe: Anzahl neuer Nachrichten."""
        server = self._server_uids()
        keep = set(server[-limit:])
        known = store.known_uids(self.key)

        gone = known - set(server)
        if gone:
            store.delete_uids(self.key, gone)

        new = sorted(keep - known)
        if new:
            store.upsert_messages(self.key, self._fetch_headers(new))

        present = sorted(keep & (known | set(new)))
        if present:
            store.update_flags(self.key, self._fetch_flags(present))

        self.unread = store.count_unread(self.key)
        return len(new)

    # -- Inhalt --
    def fetch_body(self, uid, slot="ui", keep_parts=True):
        def op(c):
            typ, raw = c.uid("fetch", str(uid), "(BODY.PEEK[])")
            if not raw or not isinstance(raw[0], tuple):
                raise RuntimeError("E-Mail nicht mehr vorhanden")
            return email.message_from_bytes(raw[0][1])

        msg = self._call(op, slot)
        text, html, atts, parts = "", "", [], []
        for part in msg.walk():
            if part.get_content_maintype() == "multipart":
                continue
            ct = part.get_content_type()
            disp = part.get_content_disposition() or ""
            fname = part.get_filename()
            if fname or disp == "attachment":
                payload = part.get_payload(decode=True) or b""
                atts.append({"name": decode_hdr(fname) or "anhang.bin",
                             "size": len(payload), "type": ct})
                parts.append(part)
            elif ct == "text/plain" and not text:
                text = self._decode(part)
            elif ct == "text/html" and not html:
                html = self._decode(part)
        # Der Klartext-Teil hat Vorrang, aber nur wenn er etwas taugt.
        # Viele Newsletter erzeugen ihn schlampig: rohe Entitaeten, keine
        # Absaetze. Dann ist der HTML-Teil die bessere Quelle.
        if text_taugt(text):
            body = text
        elif html:
            body = strip_html(html)
        else:
            from html import unescape
            body = unescape(text or "")
        if keep_parts:
            with self.parts_lock:
                self.parts = {uid: parts}
        return body, atts, html

    @staticmethod
    def _decode(part):
        payload = part.get_payload(decode=True) or b""
        cs = part.get_content_charset() or "utf-8"
        try:
            return payload.decode(cs, errors="replace")
        except Exception:
            return payload.decode("utf-8", errors="replace")

    def attachment_bytes(self, uid, index):
        """Anhang liefern - aus dem Speicher, sonst neu vom Server."""
        with self.parts_lock:
            parts = self.parts.get(uid)
        if not parts or index >= len(parts):
            self.fetch_body(uid, slot="bg", keep_parts=True)
            with self.parts_lock:
                parts = self.parts.get(uid) or []
        if index >= len(parts):
            raise RuntimeError("Anhang nicht gefunden")
        return parts[index].get_payload(decode=True) or b""

    def mark_seen(self, uid, seen=True, slot="bg"):
        op = "+FLAGS" if seen else "-FLAGS"

        def fn(c):
            c.uid("store", str(uid), op, "\\Seen")
            return True

        try:
            return self._call(fn, slot)
        except Exception as e:
            log.error(f"mark_seen: {e}")
            return False

    def delete(self, uid, slot="ui"):
        def fn(c):
            c.uid("store", str(uid), "+FLAGS", "\\Deleted")
            c.expunge()
            return True

        return self._call(fn, slot)

    # -- Senden --
    def send(self, to, subject, body, cc="", bcc="", files=None):
        msg = MIMEMultipart()
        msg["From"] = self.user
        msg["To"] = to
        msg["Subject"] = subject
        if cc:
            msg["CC"] = cc
        msg.attach(MIMEText(body, "plain", "utf-8"))
        for path in (files or []):
            try:
                with open(path, "rb") as f:
                    data = f.read()
                part = MIMEBase("application", "octet-stream")
                part.set_payload(data)
                encoders.encode_base64(part)
                import os as _os
                part.add_header("Content-Disposition", "attachment",
                                filename=_os.path.basename(path))
                msg.attach(part)
            except Exception as e:
                log.error(f"attach {path}: {e}")
                raise
        rcpt = [x.strip() for x in
                (to + "," + cc + "," + bcc).split(",") if x.strip()]
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=45) as s:
            s.login(self.user, self.password)
            s.sendmail(self.user, rcpt, msg.as_string())
        return True
