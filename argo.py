"""Verifica di nome utente e password sul portale Argo (accesso OIDC come quello del sito).

Stesso percorso usato da Documents\\assenze-argo, riscritto con la sola libreria standard.
La password viene usata solo per questa verifica: non si salva e non si scrive nei log.
Si fa un solo tentativo: Argo blocca l'account dopo troppi errori.
"""
import base64
import hashlib
import http.cookiejar
import json
import os
import re
import secrets
import urllib.error
import urllib.parse
import urllib.request
from html import unescape

AUTH = "https://auth.portaleargo.it"
PORTALE = "https://www.portaleargo.it"
CLIENT_ID = "963ed11e-33b2-41b4-8911-f4f1907bd208"
RITORNO = PORTALE + "/voti/oidc-callback.html?classic"
# programma Personale (assenze registrate dalla segreteria), letto in sola consultazione
PERSONALE_CLIENT = "ad175860-1847-4b12-8f0f-54041ebca714"
PERSONALE_RITORNO = PORTALE + "/argopersonale/oidc-callback.html"
PERSONALE_API = "https://personale.portaleargo.it/personale/rest/"
PERSONALE_VERSIONE = "1.50.3"  # si aggiorna da sola se Argo risponde 410 (vedi aggiorna_versioni)
AGENTE = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"


class ErroreArgo(Exception):
    pass


class _SenzaRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _apri(op, url, dati=None):
    corpo = urllib.parse.urlencode(dati).encode() if dati is not None else None
    req = urllib.request.Request(url, data=corpo, headers={"User-Agent": AGENTE, "Accept-Language": "it-IT,it"})
    try:
        with op.open(req, timeout=25) as r:
            return r.status, r.headers, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308):
            return e.code, e.headers, ""
        raise ErroreArgo(f"Argo ha risposto con un errore ({e.code}). Riprova tra poco.")
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ErroreArgo("Argo non è raggiungibile: controlla la connessione a internet del server.")


def _segui(op, url, dati=None, ritorno=None):
    """Segue i reindirizzamenti. Restituisce ("codice", code) se si arriva al ritorno OIDC,
    altrimenti ("pagina", html)."""
    base_ritorno = (ritorno or RITORNO).split("?")[0]
    for _ in range(15):
        op.ultimo_url = url.split("?")[0]
        stato, intest, corpo = _apri(op, url, dati)
        if stato not in (301, 302, 303, 307, 308):
            return "pagina", corpo
        url = urllib.parse.urljoin(url, intest.get("Location", ""))
        dati = None
        if url.startswith(base_ritorno):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            codice = q.get("code", [None])[0]
            if codice:
                return "codice", codice
            if q.get("error"):
                raise ErroreArgo("Argo ha rifiutato l'accesso: " + q["error"][0][:60]
                                 + (" – " + q["error_description"][0][:160] if q.get("error_description") else ""))
    raise ErroreArgo("Troppi reindirizzamenti durante l'accesso ad Argo.")


def _campi_modulo(html, id_modulo):
    modulo = re.search(rf'<form\b[^>]*id="{id_modulo}".*?</form>', html, re.S)
    if not modulo:
        raise ErroreArgo("La pagina di accesso di Argo è cambiata: avvisa l'amministratore di SmartDesk.")
    campi = {}
    for campo in re.findall(r"<input\b[^>]*>", modulo.group(0)):
        nome = re.search(r'name="([^"]*)"', campo)
        valore = re.search(r'value="([^"]*)"', campo)
        if nome:
            campi[nome.group(1)] = unescape(valore.group(1)) if valore else ""
    return campi


def _motivo(html):
    if 'id="otpForm"' in html:
        return ("Il tuo account Argo chiede il secondo codice (OTP): SmartDesk non lo gestisce ancora. "
                "Entra con l'account di SmartDesk.")
    if 'id="selectForm"' in html:
        return "Argo chiede di scegliere tra più profili: SmartDesk non lo gestisce ancora."
    if 'id="consentForm"' in html:
        return "Argo chiede di accettare un consenso: entra una volta su portaleargo.it e accettalo."
    if 'id="loginForm"' in html:
        return "Nome utente o password di Argo non corretti."
    return "Argo ha risposto in modo inatteso."


def _descrivi_pagina(op, html):
    """Per la diagnosi: indirizzo (senza parametri), titolo e moduli della pagina. Nessun dato personale."""
    titolo = re.search(r"<title[^>]*>(.*?)</title>", html or "", re.S | re.I)
    moduli = re.findall(r'<form\b[^>]*id="([^"]+)"', html or "")
    return (f"pagina {getattr(op, 'ultimo_url', '?')}"
            + (f", titolo «{unescape(titolo.group(1)).strip()[:60]}»" if titolo else "")
            + (f", moduli {', '.join(moduli[:5])}" if moduli else ", nessun modulo"))


def _jwt(token):
    try:
        parte = token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(parte + "=" * (-len(parte) % 4)))
    except (IndexError, ValueError, AttributeError):
        return {}


def _pkce():
    verificatore = secrets.token_urlsafe(48)
    sfida = base64.urlsafe_b64encode(hashlib.sha256(verificatore.encode()).digest()).rstrip(b"=").decode()
    return verificatore, sfida


def _gettone(op, client_id, ritorno, codice, verificatore):
    _, _, corpo = _apri(op, AUTH + "/oauth2/token", {
        "grant_type": "authorization_code", "client_id": client_id, "redirect_uri": ritorno,
        "code": codice, "code_verifier": verificatore})
    try:
        token = json.loads(corpo)
    except ValueError:
        raise ErroreArgo("Argo non ha rilasciato il gettone di accesso.")
    if "access_token" not in token:
        raise ErroreArgo("Argo non ha rilasciato il gettone di accesso.")
    return token


def accedi(utente, password, assenze=False):
    """Verifica le credenziali su Argo. Restituisce i dati dell'identità (claims dei token).
    Con assenze=True restituisce (claims, dati_personale): il secondo viene da leggi_personale()
    oppure è {"errore": ...} se la lettura non è riuscita (l'accesso vale comunque)."""
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()), _SenzaRedirect)
    verificatore, sfida = _pkce()
    tipo, pagina = _segui(op, AUTH + "/oauth2/auth?" + urllib.parse.urlencode({
        "client_id": CLIENT_ID, "redirect_uri": RITORNO, "response_type": "code",
        "scope": "openid profile user.roles argo", "state": secrets.token_urlsafe(16),
        "code_challenge": sfida, "code_challenge_method": "S256"}))
    if tipo != "pagina":
        raise ErroreArgo("Argo ha risposto in modo inatteso.")
    campi = _campi_modulo(pagina, "loginForm")
    campi.update(username=utente, password=password, login="true")
    if assenze and "remember_me" in campi:
        # "Ricordami" vale solo per questa sessione temporanea del server (cookie in memoria, poi buttati):
        # serve perché il programma Personale riconosca l'accesso senza chiedere di nuovo la password
        campi["remember_me"] = "true"
    tipo, valore = _segui(op, PORTALE + "/auth/sso/login", campi)
    if tipo != "codice":
        raise ErroreArgo(_motivo(valore))
    token = _gettone(op, CLIENT_ID, RITORNO, valore, verificatore)
    claims = {}
    claims.update(_jwt(token.get("access_token")))
    claims.update(_jwt(token.get("id_token")))
    if assenze:
        try:
            dati = leggi_personale(op, utente, password)
        except ErroreArgo as e:
            dati = {"errore": str(e)}
        except Exception as e:  # la lettura delle assenze non deve mai impedire l'accesso
            dati = {"errore": f"errore imprevisto ({type(e).__name__})"}
        try:  # sessione della bacheca DidUP, tenuta solo in memoria per le prese visione
            dati["didup"] = apri_didup(token["access_token"])
        except ErroreArgo as e:
            dati["didup_errore"] = str(e)
        except Exception as e:
            dati["didup_errore"] = f"errore imprevisto ({type(e).__name__})"
        return claims, dati
    return claims


# ---------------------------------------------------------------- programma Personale (sola lettura)
def _motivo_argo(e):
    """Il messaggio che Argo mette nella risposta di errore (es. {"success": false, "msg": "..."}), se c'è."""
    try:
        t = e.read().decode("utf-8", "replace").strip()
    except Exception:
        return ""
    try:
        o = json.loads(t)
    except ValueError:
        return "" if t.startswith("<") else t[:200]
    if not isinstance(o, dict):
        return ""
    m = o.get("msg") or o.get("message") or o.get("messaggio") or o.get("error_description") or o.get("error") \
        or (json.dumps(o["errors"], ensure_ascii=False) if o.get("errors") else "")
    return re.sub(r"\s+", " ", re.sub(r"<[^>]*>", " ", str(m))).strip()[:200]


def _json(url, corpo=None, intestazioni=None, chi="il programma Personale", referer="/argopersonale/", metodo="POST",
          riprova=True):
    """POST (o PUT) JSON a un servizio Argo (programma Personale o DidUP)."""
    h = {"User-Agent": AGENTE, "Accept": "application/json", "Origin": PORTALE, "Referer": PORTALE + referer}
    if corpo is not None:
        h["Content-Type"] = "application/json"
    h.update(intestazioni or {})
    h = _con_versione(url, h)
    dati = json.dumps(corpo).encode() if corpo is not None else b""
    req = urllib.request.Request(url, data=dati, headers=h, method=metodo)
    servizio = url.rsplit("/rest/", 1)[-1].split("?")[0]
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.loads(r.read().decode("utf-8", "replace") or "{}")
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise ErroreArgo(f"{chi}: sessione scaduta, rientra con le credenziali Argo")
        if e.code == 410 and riprova:  # versione del programma non più accettata: si aggiorna e si riprova
            if _versione_nuova(url, h):
                return _json(url, corpo, intestazioni, chi, referer, metodo, riprova=False)
        spiega = _motivo_argo(e)
        raise ErroreArgo(f"{chi}: {spiega}" if spiega else f"{chi} ha risposto {e.code} a «{servizio}»")
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ErroreArgo(f"{chi} non è raggiungibile")
    except ValueError:
        raise ErroreArgo(f"risposta non leggibile da «{servizio}»")


# ---------------------------------------------------------------- bacheca DidUP (prese visione e adesioni)
DIDUP_API = "https://didattica.portaleargo.it/wsxrest/api/rest/"
DIDUP_VERSIONE, DIDUP_SMART, DIDUP_BUILD = "4.55.0", "2.6.0", "(build:20251209)"


def aggiorna_versioni(quale):
    """Argo risponde 410 quando il programma si presenta con una versione vecchia: si legge quella attuale
    dal codice pubblico del portale (argopersonale/app.js o voti/classic/app.js). True se è cambiata."""
    global PERSONALE_VERSIONE, DIDUP_VERSIONE, DIDUP_SMART, DIDUP_BUILD
    url = PORTALE + ("/argopersonale/app.js" if quale == "personale" else "/voti/classic/app.js")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": AGENTE})
        with urllib.request.urlopen(req, timeout=60) as r:
            t = r.read().decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, OSError):
        return False
    if quale == "personale":
        m = re.search(r"\bVERSIONE:'([\d.]+)'", t)
        if not m or m.group(1) == PERSONALE_VERSIONE:
            return False
        PERSONALE_VERSIONE = m.group(1)
        return True
    m = re.search(r"\bVERSIONE:'([\d.]+)',\s*VERSIONEMODERN:'([\d.]+)',\s*BUILD:'([^']*)'", t)
    if not m or (m.group(1), m.group(2), m.group(3)) == (DIDUP_VERSIONE, DIDUP_SMART, DIDUP_BUILD):
        return False
    DIDUP_VERSIONE, DIDUP_SMART, DIDUP_BUILD = m.group(1), m.group(2), m.group(3)
    return True


def _con_versione(url, h):
    """Le intestazioni con la versione attuale (anche se sono state preparate prima di un aggiornamento)."""
    if "argo-client-version" not in h:
        return h
    if url.startswith(PERSONALE_API):
        return dict(h, **{"argo-client-version": PERSONALE_VERSIONE})
    if url.startswith(DIDUP_API):
        return dict(h, **{"argo-client-version": DIDUP_VERSIONE, "argo-smart-version": DIDUP_SMART, "x-build": DIDUP_BUILD})
    return h


def _versione_nuova(url, h):
    """Dopo un 410: True se la versione è stata aggiornata (allora si riprova)."""
    if "argo-client-version" not in h:
        return False
    return aggiorna_versioni("personale" if url.startswith(PERSONALE_API) else "didup") \
        if url.startswith((PERSONALE_API, DIDUP_API)) else False


def _didup_h(token, uid=None, anno=None):
    h = {"Authorization": "Bearer " + token, "argo-client-version": DIDUP_VERSIONE, "argo-smart-version": DIDUP_SMART,
         "cod-prodotto": "WSX", "x-toolkit": "classic", "x-build": DIDUP_BUILD}
    if uid:
        h["x-auth-token"] = uid
    if anno is not None:
        h["anno-scolastico"] = str(anno)
    return h


def apri_didup(token):
    """Apre la sessione applicativa DidUP con il gettone dell'accesso. Restituisce i dati da tenere in memoria."""
    r = _json(DIDUP_API + "login", intestazioni=_didup_h(token), chi="DidUP", referer="/voti/")
    if not r.get("success", True) or not r.get("uid"):
        raise ErroreArgo("DidUP non ha aperto la sessione" + (f" ({r.get('msg')})" if r.get("msg") else ""))
    anno = r.get("annoScolastico")
    if isinstance(anno, dict):
        anno = anno.get("numAnno") or anno.get("anno")
    scade = _jwt(token).get("exp")
    return {"token": token, "uid": r["uid"], "anno": anno, "scade": scade or 0}


def _didup(s, servizio, corpo):
    r = _json(DIDUP_API + servizio, corpo, _didup_h(s["token"], s["uid"], s["anno"]), chi="DidUP", referer="/voti/")
    if r.get("success") is False:
        raise ErroreArgo("DidUP: " + (r.get("msg") or f"operazione «{servizio}» non riuscita"))
    return r.get("data", r)


def bacheca_didup(s):
    """Messaggi della bacheca DidUP visibili al dipendente, con lo stato di presa visione e adesione."""
    return _didup(s, "bachecanuova/listamessaggibachecadocente", {"anno": s["anno"]}).get("listaMessaggi") or []


def scarica_allegati_didup(s, pk):
    """Apre davvero gli allegati del messaggio (come il pulsante di DidUP): chiede il link firmato e scarica il file.
    Restituisce [(nome, contenuto)]."""
    dettaglio = _didup(s, "bachecanuova/loaddatidettagliomessaggiobacheca", {"pk": pk})
    file = []
    for al in dettaglio.get("listaAllegati") or []:
        nome = al.get("desFile") or "allegato"
        url = _didup(s, "bachecanuova/richiediurlallegato", {"pk": al.get("pk"), "nomeFile": nome}).get("url")
        if not url:
            raise ErroreArgo(f"DidUP non ha dato il link dell'allegato «{nome}»")
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENTE}), timeout=60) as r:
                file.append((nome, r.read(30 * 1024 * 1024)))
        except (urllib.error.URLError, TimeoutError, OSError):
            raise ErroreArgo(f"download dell'allegato «{nome}» non riuscito")
    return file


def conferma_didup(s, messaggio, adesione=None):
    """Presa visione (adesione=None) o adesione ('A' aderisco, 'N' non aderisco, 'X' non ho deciso).
    Prima scarica davvero gli allegati, così DidUP registra un'apertura reale. Restituisce gli allegati scaricati."""
    file = scarica_allegati_didup(s, messaggio["pk"]) if (messaggio.get("numAllegati") or 0) > 0 else []
    _didup(s, "bachecanuova/confermapresavisioneadesione", {
        "pk": messaggio["pk"], "presaVisione": adesione is None,
        "flgAdesione": adesione if adesione is not None else messaggio.get("flgAdesione"),
        "downloadEffettuato": True})
    return file


# ---------------------------------------------------------------- firma OTP dei verbali (PEI, PDP, organi collegiali)
# Come DidUP > Documenti da firmare: la scuola manda per e-mail (o SMS) un codice OTP di 6 cifre; il dipendente
# lo inserisce e firma il verbale dell'attività con tutti gli allegati.
DOC_TIPO = {"H": "PEI", "D": "PDP"}
DOC_STATI_PEI = {"P": "PEI provvisorio", "R": "Prima sottoscrizione", "F": "Verifica intermedia", "X": "Verifica finale"}
DOC_STATI_PDP = {"B": "Stesura preliminare (bozza)", "P": "Approvazione del PDP", "F": "Verifica intermedia",
                 "X": "Verifica finale"}


def _didup_grezzo(s, servizio, corpo, testo=False, riprova=True):
    """Chiamata DidUP che risponde con una lista JSON (o con un testo, es. un link di download)."""
    h = {"User-Agent": AGENTE, "Accept": "application/json, text/plain", "Origin": PORTALE, "Referer": PORTALE + "/voti/",
         "Content-Type": "application/json"}
    h.update(_didup_h(s["token"], s["uid"], s["anno"]))
    req = urllib.request.Request(DIDUP_API + servizio, data=json.dumps(corpo).encode(), headers=h, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            t = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise ErroreArgo("DidUP: sessione scaduta, rientra con le credenziali Argo")
        if e.code == 410 and riprova and aggiorna_versioni("didup"):
            return _didup_grezzo(s, servizio, corpo, testo, riprova=False)
        spiega = _motivo_argo(e)
        raise ErroreArgo(f"DidUP: {spiega}" if spiega else f"DidUP ha risposto {e.code} a «{servizio}»")
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ErroreArgo("DidUP non è raggiungibile")
    if testo:
        t = t.strip()
        return json.loads(t) if t[:1] in ('"', "{") else t
    try:
        return json.loads(t or "null")
    except ValueError:
        raise ErroreArgo(f"risposta non leggibile da «{servizio}»")


def stato_firma(d):
    """Lo stato della firma di un'attività, come lo scrive DidUP: firmato, da_firmare (codice inviato),
    in_attesa (codice non ancora inviato), non_richiesta, votazione."""
    if d.get("flgPei") == "V" and d.get("flgStato") == "A":
        return "votazione"
    if d.get("datFirmaVerbale"):
        return "firmato"
    f = d.get("flgRichiestaFirma")
    if f in ("S", "M"):
        return "da_firmare"
    if f == "N":
        return "non_richiesta"
    return "in_attesa"


def documenti_da_firmare(s, stato=True):
    """Le attività di DidUP > Documenti da firmare (verbali di consigli, GLO, PEI, PDP...) con lo stato della firma.
    Lo stato si legge per ogni attività non ancora firmata (comunicazioni/stato-partecipante), come fa DidUP
    aprendo il dettaglio."""
    elenco = _didup_grezzo(s, "comunicazioni/attivita-per-anagrafe", {"numAnno": s["anno"]}) or []
    out = []
    for d in elenco if isinstance(elenco, list) else []:
        if not isinstance(d, dict) or not d.get("pk"):
            continue
        if stato and not d.get("datFirmaVerbale"):
            try:
                extra = _didup_grezzo(s, "comunicazioni/stato-partecipante", {"pkAttivita": d["pk"]}) or {}
                if isinstance(extra, dict):
                    d.update({k: v for k, v in extra.items() if k != "pk"})
            except ErroreArgo:
                pass
        al = d.get("alunno") or {}
        tipo = DOC_TIPO.get(d.get("flgPei") or "")
        categoria = (DOC_STATI_PEI if d.get("flgPei") == "H" else DOC_STATI_PDP if d.get("flgPei") == "D" else {}).get(
            d.get("flgStatoPei") or "") or ((d.get("twsxMeetCategorie") or {}).get("desCategoria") or "")
        out.append({
            "pk": str(d["pk"]), "titolo": d.get("desDescrizione") or "", "data": str(d.get("datAttivita") or "")[:10],
            "ora_inizio": d.get("oraInizio") or "", "ora_fine": d.get("oraFine") or "", "tipo": tipo or "",
            "categoria": categoria, "classe": (d.get("tscuClassiInterne") or {}).get("desClasseFull") or "",
            "iniziali": ((al.get("desNome") or " ")[:1] + "." + (al.get("desCognome") or " ")[:1] + ".") if al else "",
            "stato": stato_firma(d), "canale": {"S": "SMS", "M": "e-mail"}.get(d.get("flgRichiestaFirma") or "", ""),
            "richiesta_il": str(d.get("datRichiestaFirma") or "")[:10],
            "firmato_il": str(d.get("datFirmaVerbale") or "")[:10],
            "verbale": d.get("desFilePdf") or "", "nome_verbale": d.get("desVerbale") or "",
            "pei_pdp": d.get("desFilePei") or ""})
    return out


def allegati_attivita(s, pk):
    """Documenti da leggere prima della firma: verbale, PEI/PDP dell'alunno e altri allegati dell'attività."""
    d = next((x for x in documenti_da_firmare(s, stato=False) if x["pk"] == str(pk)), None)
    if not d:
        raise ErroreArgo("attività non trovata tra i documenti da firmare di DidUP")
    out = []
    if d["verbale"]:
        out.append({"nome": d["nome_verbale"] or "Verbale", "file": d["verbale"], "tipo": "V", "pk": d["pk"]})
    if d["tipo"]:
        out.append({"nome": d["tipo"] + (" " + d["iniziali"] if d["iniziali"] else ""), "file": d["pei_pdp"] or d["tipo"],
                    "tipo": "PEI", "pk": d["pk"]})
    allegati = _didup_grezzo(s, "comunicazioni/allegati-meet", {"pkAttivita": d["pk"]}) or []
    for a in allegati if isinstance(allegati, list) else []:
        if isinstance(a, dict) and a.get("pk"):
            out.append({"nome": a.get("desAllegato") or a.get("desFile") or "allegato", "file": a.get("desFile") or "",
                        "tipo": "F", "pk": str(a["pk"])})
    return out


def scarica_documento_attivita(s, pk_attivita, allegato):
    """Scarica un documento dell'attività come il pulsante di DidUP: chiede il link e scarica il file.
    Restituisce (nome, contenuto)."""
    if allegato["tipo"] == "PEI":
        url = _didup_grezzo(s, "comunicazioni/download-pei", {"pkAttivita": pk_attivita}, testo=True)
    else:
        url = _didup_grezzo(s, "comunicazioni/download-file",
                            {"pkAllegato": allegato["pk"], "tipoAllegato": allegato["tipo"]}, testo=True)
    if isinstance(url, dict):
        url = url.get("url") or url.get("data") or ""
    if not isinstance(url, str) or not url.startswith("http"):
        raise ErroreArgo(f"DidUP non ha dato il link di «{allegato['nome']}»")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENTE}), timeout=60) as r:
            dati = r.read(30 * 1024 * 1024)
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ErroreArgo(f"download di «{allegato['nome']}» non riuscito")
    nome = os.path.basename(allegato.get("file") or allegato["nome"]) or "documento"
    if "." not in nome[-6:] and dati[:4] == b"%PDF":
        nome += ".pdf"
    return nome, dati


def firma_otp(s, pk_attivita, otp):
    """Firma il verbale dell'attività (e i suoi allegati) con il codice OTP, come «Firma documento» di DidUP."""
    otp = re.sub(r"\D", "", str(otp or ""))
    if len(otp) != 6:
        raise ErroreArgo("il codice OTP deve avere 6 cifre")
    r = _didup_grezzo(s, "comunicazioni/firma-otp", {"pkAttivita": str(pk_attivita), "otp": otp}) or {}
    if not isinstance(r, dict) or not r.get("success"):
        spiega = (r.get("message") or r.get("msg")) if isinstance(r, dict) else ""
        raise ErroreArgo("DidUP non ha accettato la firma" + (f": {spiega}" if spiega else ""))
    return r.get("message") or "Documento firmato"


def leggi_personale(op, utente, password):
    """Con la sessione Argo appena aperta (op) entra nel programma Personale e legge, in sola lettura,
    le assenze registrate e le richieste del dipendente nell'anno scolastico in corso."""
    verificatore, sfida = _pkce()
    url = AUTH + "/oauth2/auth?" + urllib.parse.urlencode({
        "client_id": PERSONALE_CLIENT, "redirect_uri": PERSONALE_RITORNO, "response_type": "code",
        "scope": "openid profile", "state": secrets.token_urlsafe(16),
        "code_challenge": sfida, "code_challenge_method": "S256"})
    tipo, valore = _segui(op, url, ritorno=PERSONALE_RITORNO)
    if tipo != "codice" and 'id="loginForm"' in valore:
        # di solito basta la sessione appena aperta; se no si ripresentano le stesse credenziali, già verificate
        campi = _campi_modulo(valore, "loginForm")
        campi.update(username=utente, password=password, login="true")
        tipo, valore = _segui(op, PORTALE + "/auth/sso/login", campi, ritorno=PERSONALE_RITORNO)
    if tipo != "codice":
        raise ErroreArgo("accesso al programma Personale non riuscito: " + _motivo(valore).rstrip(".")
                         + " (" + _descrivi_pagina(op, valore) + ")")
    token = _gettone(op, PERSONALE_CLIENT, PERSONALE_RITORNO, valore, verificatore)["access_token"]
    sessione = _json(PERSONALE_API + "login", intestazioni={"Authorization": "Bearer " + token, "appCode": "WWP"})
    if not sessione.get("uid") or not sessione.get("uidSubAnagrafe"):
        raise ErroreArgo("il programma Personale non ha riconosciuto il dipendente"
                         + (f" ({sessione.get('msg')})" if sessione.get("msg") else ""))
    h = {"Authorization": "Bearer " + token, "x-auth-token": sessione["uid"],
         "argo-client-version": PERSONALE_VERSIONE, "argo-client-type": "wwp.web"}
    anno = sessione.get("annoScolastico") or {}
    dal, al = anno.get("datInizio"), anno.get("datFine")
    if not dal or not al:
        raise ErroreArgo("il programma Personale non ha indicato l'anno scolastico")
    filtro = {"dal": dal, "al": al, "uidSubAnagrafe": sessione["uidSubAnagrafe"], "page": 1, "start": 0, "limit": 500}
    registrate = _json(PERSONALE_API + "assenza/search", {"orarioGiornaliera": ""} | filtro, h)
    try:
        richieste = _json(PERSONALE_API + "richiestascodip/search", {"stato": "-1"} | filtro, h)
    except ErroreArgo:
        richieste = {"data": []}
    # la sessione serve (solo in memoria) per chiedere l'annullamento come fa Unica
    out = {"dal": dal, "al": al, "assenze": [], "richieste": [],
           "sessione": {"token": token, "uid": sessione["uid"], "scade": _jwt(token).get("exp") or 0}}
    for a in registrate.get("data") or []:
        t = a.get("tipoAssenza") or {}
        out["assenze"].append({
            "inizio": a.get("datInizio") or "", "fine": a.get("datFine") or a.get("datInizio") or "",
            "giorni": a.get("numGiorni") or 0,
            "ore": round((a.get("numOre") or 0) + (a.get("numMinuti") or 0) / 60, 2),
            "particolarita": t.get("codParticolarita") or "", "codice": t.get("uid") or a.get("uidTipoAssenza") or "",
            "descrizione": t.get("desDescrizione") or "", "oraria": t.get("codOrariaGiorn") == "O"})
    for r in richieste.get("data") or []:
        out["richieste"].append({
            "inizio": r.get("datInizio") or "", "fine": r.get("datFine") or r.get("datInizio") or "",
            "stato": r.get("codStato") or "", "particolarita": r.get("codParticolarita") or "",
            "codice": r.get("uidTipoAssenza") or "", "descrizione": r.get("desDescrizione") or "",
            "oraria": r.get("desOrariaGiorn") == "O",
            "ora_dal": r.get("datPermOraDal") or "", "ora_al": r.get("datPermOraAl") or "",
            # i dati che Unica rimanda indietro per annullare la richiesta
            "rif": {"uid": r.get("uid"), "desNote": r.get("desNote"),
                    "uidAssenzaDef": r.get("uidAssenzaDef")} if r.get("uid") else None})
    return out


def _personale_h(s):
    return {"Authorization": "Bearer " + s["token"], "x-auth-token": s["uid"],
            "argo-client-version": PERSONALE_VERSIONE, "argo-client-type": "wwp.web"}


def annulla_bozza_personale(s, rif):
    """Annulla una richiesta rimasta in bozza (mai inoltrata), come Argo Personale: PUT richiestascodip/annulla/new/<uid>,
    senza motivo, perché la segreteria non l'ha mai vista."""
    r = _json(PERSONALE_API + "richiestascodip/annulla/new/" + urllib.parse.quote(str(rif["uid"]), safe=""), None,
              _personale_h(s), metodo="PUT")
    if r.get("success") is False:
        raise ErroreArgo("il programma Personale non ha annullato la bozza" + (f": {r.get('msg')}" if r.get("msg") else ""))
    return r.get("msg") or ""


def annulla_richiesta_personale(s, rif, motivo):
    """Chiede l'annullamento di una richiesta di assenza già inoltrata o formalizzata, come il pulsante
    «Annulla» di Unica / Argo Personale (PUT richiestascodip/annulla/fwd con il motivo, max 250 caratteri)."""
    corpo = {"uid": rif["uid"], "desNote": rif.get("desNote"),
             "uidAssenzaDef": rif.get("uidAssenzaDef"), "desNoteAnnullamento": motivo[:250]}
    r = _json(PERSONALE_API + "richiestascodip/annulla/fwd", corpo, _personale_h(s), metodo="PUT")
    if r.get("success") is False:
        raise ErroreArgo("il programma Personale non ha accettato l'annullamento"
                         + (f": {r.get('msg')}" if r.get("msg") else ""))
    return r.get("msg") or ""


def allega_richiesta_personale(s, uid_richiesta, nome, dati, mime="application/octet-stream"):
    """Aggiunge un allegato del dipendente alla richiesta (come il caricamento di Argo Personale)."""
    confine = "----SmartDesk" + secrets.token_hex(12)
    sicuro = re.sub(r'[\r\n"]', "_", nome)
    testa = (f"--{confine}\r\nContent-Disposition: form-data; name=\"{sicuro}\"; filename=\"{sicuro}\"\r\n"
             f"Content-Type: {mime}\r\n\r\n")
    corpo = testa.encode() + dati + f"\r\n--{confine}--\r\n".encode()
    h = _personale_h(s) | {"User-Agent": AGENTE, "Accept": "text/plain", "Origin": PORTALE,
                           "Referer": PORTALE + "/argopersonale/", "Content-Type": f"multipart/form-data; boundary={confine}",
                           "X-File-Name": base64.b64encode(nome.encode()).decode(), "X-Filename-Encoder": "base64",
                           "X-File-Size": str(len(dati)), "X-File-Type": mime}
    url = PERSONALE_API + "richiestasco/uploadallegato?" + urllib.parse.urlencode({"uidRichiesta": uid_richiesta, "autore": "DIP"})
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=corpo, headers=h, method="POST"), timeout=60) as r:
            testo = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raise ErroreArgo(f"allegato «{nome}» non caricato (il programma Personale ha risposto {e.code})")
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ErroreArgo("il programma Personale non è raggiungibile")
    try:
        if json.loads(testo or "{}").get("success") is False:
            raise ErroreArgo(f"allegato «{nome}» non accettato dal programma Personale")
    except ValueError:
        pass


# ---------------------------------------------------------------- lettura dei dati dell'identità
def _testi(valore):
    if isinstance(valore, str):
        yield valore
    elif isinstance(valore, dict):
        for v in valore.values():
            yield from _testi(v)
    elif isinstance(valore, list):
        for v in valore:
            yield from _testi(v)


def identita(claims, utente):
    """Nome, cognome e codici utili dai claims (i nomi dei campi di Argo non sono documentati)."""
    def primo(*chiavi):
        for k in chiavi:
            v = claims.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()
        return ""
    nome = primo("given_name", "nome", "firstName")
    cognome = primo("family_name", "cognome", "lastName")
    completo = primo("name", "full_name", "nominativo")
    if (not nome or not cognome) and completo:
        parti = completo.split()
        if len(parti) >= 2:
            cognome, nome = cognome or parti[0], nome or " ".join(parti[1:])
    # nome utente Argo del personale: nome.cognome.SC12345 (es. anco.marzio.SC15290)
    m = re.fullmatch(r"([^.]+)\.(.+)\.(sc\w+)", utente.strip(), re.I)
    if m and (not nome or not cognome):
        nome = nome or m.group(1).replace("_", " ").replace("-", " ").title()
        cognome = cognome or m.group(2).replace(".", " ").replace("_", " ").title()
    return {
        "nome": nome.title() if nome.isupper() else nome,
        "cognome": cognome.title() if cognome.isupper() else cognome,
        "username": (primo("preferred_username", "username") or utente).lower(),
        "sub": primo("sub"),
        "testi": [t.upper() for t in _testi(claims)] + [utente.upper()],
        "codice_da_utente": m.group(3).upper() if m else "",
    }


def descrivi_claims(claims):
    """Per i log: nomi dei campi e lunghezza dei valori, senza i valori."""
    return {k: (type(v).__name__, len(v) if hasattr(v, "__len__") else None) for k, v in claims.items()}
