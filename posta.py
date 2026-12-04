"""Lettura dei codici OTP di Argo dalla posta Gmail del dipendente (solo lettura).

Argo manda il codice per firmare i verbali da comunicazioni-scuola@portaleargo.it, con oggetto
«Invio OTP per Attivita: <attività> del <AAAA-MM-GG>» e nel testo «Codice: 123456».
SmartDesk si collega alla casella con Google (OAuth, permesso gmail.readonly), cerca solo queste mail
e abbina il codice all'attività di DidUP con lo stesso titolo e la stessa data. Il codice non viene salvato:
si rilegge dalla posta quando serve per firmare.

Configurazione: client OAuth di Google (tipo «Applicazione web», consenso «Interno») in dati/google-oauth.json
  {"client_id": "...", "client_secret": "..."}
con URI di reindirizzamento autorizzato = RITORNO (pagina su GitHub Pages che rimanda il codice a SmartDesk).
"""
import base64
import datetime as dt
import html
import json
import os
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = os.environ.get("SMARTDESK_GOOGLE_TOKEN", "https://oauth2.googleapis.com/token")
GMAIL_API = os.environ.get("SMARTDESK_GMAIL_API", "https://gmail.googleapis.com/gmail/v1/users/me/")
RITORNO = os.environ.get("SMARTDESK_GOOGLE_RITORNO", "https://comprensivoalmese.github.io/smartdesk/google.html")
SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
MITTENTE = "comunicazioni-scuola@portaleargo.it"
RICERCA = f'from:{MITTENTE} subject:"Invio OTP" newer_than:60d'

_ACCESSI = {}  # refresh token -> (access token, scadenza): solo in memoria


class ErrorePosta(Exception):
    pass


def configurazione(cartella_dati):
    """Le credenziali del client OAuth: dati/google-oauth.json o variabili d'ambiente. None se manca."""
    cid, segreto = os.environ.get("SMARTDESK_GOOGLE_CLIENT_ID"), os.environ.get("SMARTDESK_GOOGLE_CLIENT_SECRET")
    f = os.path.join(cartella_dati, "google-oauth.json")
    if not cid and os.path.exists(f):
        try:
            with open(f, encoding="utf-8") as fh:
                d = json.load(fh)
            d = d.get("web") or d.get("installed") or d  # va bene anche il file scaricato da Google Cloud
            cid, segreto = d.get("client_id"), d.get("client_secret")
        except (OSError, ValueError):
            return None
    return {"client_id": cid, "client_secret": segreto} if cid and segreto else None


def url_collegamento(conf, stato, email=""):
    q = {"client_id": conf["client_id"], "redirect_uri": RITORNO, "response_type": "code", "scope": SCOPE,
         "access_type": "offline", "prompt": "consent", "state": stato, "include_granted_scopes": "true"}
    if email:
        q["login_hint"] = email
    return AUTH_URL + "?" + urllib.parse.urlencode(q)


def _post(url, campi):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(campi).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            d = json.loads(e.read().decode() or "{}")
        except ValueError:
            d = {}
        if d.get("error") == "invalid_grant":
            raise ErrorePosta("il collegamento con la posta non è più valido: collegala di nuovo")
        raise ErrorePosta(f"Google ha risposto {e.code}" + (f" ({d.get('error_description') or d.get('error')})" if d else ""))
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ErrorePosta("Google non è raggiungibile")


def _get(url, accesso):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + accesso})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise ErrorePosta("Google non permette di leggere la posta: collegala di nuovo")
        raise ErrorePosta(f"Gmail ha risposto {e.code}")
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ErrorePosta("Gmail non è raggiungibile")


def scambia_codice(conf, codice):
    """Dal codice del ritorno di Google al refresh token (che resta nel database di SmartDesk)."""
    t = _post(TOKEN_URL, {"code": codice, "client_id": conf["client_id"], "client_secret": conf["client_secret"],
                          "redirect_uri": RITORNO, "grant_type": "authorization_code"})
    if not t.get("refresh_token"):
        raise ErrorePosta("Google non ha dato il permesso permanente: riprova il collegamento")
    if SCOPE not in (t.get("scope") or SCOPE):
        raise ErrorePosta("serve il permesso di leggere la posta: riprova e lascia la casella spuntata")
    _ACCESSI[t["refresh_token"]] = (t.get("access_token"), time.time() + int(t.get("expires_in") or 3000) - 60)
    email = ""
    try:
        email = _get(GMAIL_API + "profile", t["access_token"]).get("emailAddress") or ""
    except ErrorePosta:
        pass
    return t["refresh_token"], email


def _accesso(conf, refresh):
    a = _ACCESSI.get(refresh)
    if a and a[0] and a[1] > time.time():
        return a[0]
    t = _post(TOKEN_URL, {"refresh_token": refresh, "client_id": conf["client_id"],
                          "client_secret": conf["client_secret"], "grant_type": "refresh_token"})
    _ACCESSI[refresh] = (t.get("access_token"), time.time() + int(t.get("expires_in") or 3000) - 60)
    return t["access_token"]


def revoca(refresh):
    _ACCESSI.pop(refresh, None)
    try:
        _post("https://oauth2.googleapis.com/revoke", {"token": refresh})
    except ErrorePosta:
        pass


# ---------------------------------------------------------------- riconoscimento della mail
_OGGETTO = re.compile(r"Invio OTP per Attivit[aà']*\s*:\s*(.+?)\s+del\s+(\d{4}-\d{2}-\d{2})\s*$", re.I)
_CODICE = re.compile(r"Codice\s*:?\s*(\d{6})\b", re.I)
_ATTIVITA = re.compile(r"attivit[aà] scolastica\s*:\s*\n?\s*(.+)", re.I)
_GENTILE = re.compile(r"Gentile\s+([^\n,]+)", re.I)


def normalizza(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", t).strip()


def leggi_mail(oggetto, testo):
    """Riconosce la mail OTP di Argo: restituisce {titolo, data, codice, destinatario} oppure None."""
    m = _OGGETTO.search(oggetto or "")
    c = _CODICE.search(testo or "")
    if not m or not c:
        return None
    a = _ATTIVITA.search(testo or "")
    g = _GENTILE.search(testo or "")
    return {"titolo": (a.group(1).strip() if a else m.group(1).strip()), "titolo_oggetto": m.group(1).strip(),
            "data": m.group(2), "codice": c.group(1), "destinatario": g.group(1).strip() if g else ""}


def _testo_parte(p):
    """Il testo di una mail Gmail (format=full): preferisce text/plain, se no ripulisce l'HTML."""
    tipo = p.get("mimeType", "")
    if p.get("parts"):
        testi = [_testo_parte(x) for x in p["parts"]]
        piani = [t for x, t in zip(p["parts"], testi) if x.get("mimeType") == "text/plain" and t]
        return piani[0] if piani else "\n".join(t for t in testi if t)
    dati = (p.get("body") or {}).get("data")
    if not dati:
        return ""
    t = base64.urlsafe_b64decode(dati + "=" * (-len(dati) % 4)).decode("utf-8", "replace")
    if tipo == "text/html":
        t = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>", "\n", t)
        t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    return re.sub(r"[ \t\xa0]+", " ", t)


def codici_otp(conf, refresh, quanti=25):
    """Le mail OTP di Argo più recenti nella casella: [{titolo, data, codice, destinatario, ricevuta}], dalla più nuova."""
    accesso = _accesso(conf, refresh)
    elenco = _get(GMAIL_API + "messages?" + urllib.parse.urlencode({"q": RICERCA, "maxResults": quanti}), accesso)
    out = []
    for m in elenco.get("messages") or []:
        msg = _get(GMAIL_API + f"messages/{urllib.parse.quote(m['id'])}?format=full", accesso)
        intest = {h.get("name", "").lower(): h.get("value", "") for h in (msg.get("payload") or {}).get("headers") or []}
        if MITTENTE not in intest.get("from", "").lower():
            continue  # solo le mail vere di Argo
        x = leggi_mail(intest.get("subject", ""), _testo_parte(msg.get("payload") or {}))
        if x:
            x["ricevuta"] = dt.datetime.fromtimestamp(int(msg.get("internalDate") or 0) / 1000).isoformat(timespec="minutes")
            out.append(x)
    out.sort(key=lambda x: x["ricevuta"], reverse=True)
    return out


def abbina(documento, codici, nome_utente=""):
    """Il codice più recente arrivato per questa attività (stesso titolo e stessa data), o None.
    Se la mail è indirizzata a un'altra persona («Gentile ...») non si usa."""
    titolo, data = normalizza(documento.get("titolo")), documento.get("data")
    persona = set(normalizza(nome_utente).split())
    for c in codici:  # già dal più recente
        if c["data"] != data or titolo not in (normalizza(c["titolo"]), normalizza(c["titolo_oggetto"])):
            continue
        if persona and c.get("destinatario") and not persona <= set(normalizza(c["destinatario"]).split()):
            continue
        if documento.get("richiesta_il") and c["ricevuta"][:10] < documento["richiesta_il"]:
            continue  # mail di una richiesta precedente: il codice non vale più
        return c
    return None
