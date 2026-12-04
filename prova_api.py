"""Collaudo automatico delle API dello Sportello Personale (solo libreria standard).

Uso:  python prova_api.py
Avvia il server su una porta libera con dati di prova in una cartella temporanea e prova
il giro completo: richiesta -> verifica -> autorizzazione, limiti, bacheca, timbrature, documenti.
"""
import base64
import datetime as dt
import http.cookiejar
import json
import os
import re
import sys
import tempfile
import threading
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402

ERRORI = []


def mp_att_id(cl):
    return next(x for x in cl.chiama("/api/contatori")[1]["segreteria"]["assenze"] if x["stato"] == "richiesta")["id"]


def controlla(cond, msg):
    print(("  ok  " if cond else "  NO  ") + msg)
    if not cond:
        ERRORI.append(msg)


class Client:
    def __init__(self, base):
        self.base = base
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def chiama(self, path, dati=None):
        req = urllib.request.Request(self.base + path, method="POST" if dati is not None else "GET")
        if dati is not None:
            req.data = json.dumps(dati).encode()
            req.add_header("Content-Type", "application/json")
        try:
            with self.op.open(req) as r:
                corpo = r.read()
                return r.status, (json.loads(corpo) if r.headers.get_content_type() == "application/json" else corpo)
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")


def avvia_finto_argo():
    """Server che imita auth.portaleargo.it / www.portaleargo.it nei passaggi usati da argo.py."""
    import argo
    from http.server import BaseHTTPRequestHandler
    from urllib.parse import parse_qs, urlparse

    persone = {
        "giulia.r": {"given_name": "GIULIA", "family_name": "RINALDI", "argo": {"codMin": "SC99999"}},
        "nuovo.doc": {"given_name": "Luca", "family_name": "Verdi", "scuole": ["SC99999"]},
        "altra.scuola": {"given_name": "Anna", "family_name": "Neri", "scuole": ["SC11111"]},
        "stefano.argo": {"name": "CONTI STEFANO", "scuole": ["SC99999"]},
        "anco.marzio.sc99999": {},
        "tullo.ostilio.sc999990": {},
    }

    a0 = server.inizio_anno().year
    lun = dt.date.today() + dt.timedelta(days=7 - dt.date.today().weekday())  # prossimo lunedì
    lunedi = lun.isoformat() if lun <= dt.date(a0 + 1, 6, 1) else f"{a0 + 1}-05-03"

    def jwt(d):
        b = lambda x: base64.urlsafe_b64encode(json.dumps(x).encode()).rstrip(b"=").decode()
        return f"{b({'alg': 'none'})}.{b(d)}.firma"

    class Finto(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def manda(self, codice, corpo="", loc=None, tipo="text/html", biscotto=None):
            self.send_response(codice)
            if loc:
                self.send_header("Location", loc)
            if biscotto:
                self.send_header("Set-Cookie", biscotto + "; Path=/")
            self.send_header("Content-Type", tipo)
            self.end_headers()
            self.wfile.write(corpo.encode())

        def modulo(self):
            return ('<html><form id="loginForm" action="/auth/sso/login" method="post">'
                    '<input type="hidden" name="challenge" value="abc&amp;1"><input type="hidden" name="remember_me" value="false"><input name="username">'
                    '<input type="password" name="password"><button name="login" value="true">Entra</button></form></html>')

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/oauth2/auth":
                q = parse_qs(u.query)
                sso = re.search(r"sso=([^;]+)", self.headers.get("Cookie") or "")
                if q.get("client_id") == [argo.PERSONALE_CLIENT] and q.get("code_challenge_method") == ["S256"]:
                    if q.get("scope") != ["openid profile"]:  # come Argo: questo client non può chiedere "argo"
                        return self.manda(302, loc=argo.PERSONALE_RITORNO + "?error=invalid_scope")
                    if sso:  # sessione già aperta: si torna subito con il codice
                        return self.manda(302, loc=argo.PERSONALE_RITORNO + "?code=PCOD-" + sso.group(1) + "&scope=openid")
                    return self.manda(302, loc="/login?challenge=abc")
                ok = q.get("client_id") == [argo.CLIENT_ID] and q.get("code_challenge_method") == ["S256"]
                return self.manda(302, loc="/login?challenge=abc" if ok else "/errore")
            if u.path.startswith("/firmato/"):
                srv.scaricati.add(int(u.path.rsplit("/", 1)[1]))
                return self.manda(200, "%PDF-1.4 circolare di prova", tipo="application/pdf")
            if u.path == "/login":
                return self.manda(200, self.modulo())
            if u.path.startswith("/doc/"):
                srv.documenti_scaricati.append(u.path.rsplit("/", 1)[1])
                return self.manda(200, "%PDF-1.4 documento da firmare", tipo="application/pdf")
            if u.path.startswith("/gmail/"):
                if self.headers.get("Authorization") != "Bearer GACC":
                    return self.manda(401)
                def mail(oggetto, testo, mittente, ore_fa):
                    return {"internalDate": str(int((dt.datetime.now() - dt.timedelta(hours=ore_fa)).timestamp() * 1000)),
                            "payload": {"mimeType": "multipart/alternative", "headers": [
                                {"name": "From", "value": mittente}, {"name": "Subject", "value": oggetto}],
                                "parts": [{"mimeType": "text/plain", "body": {"data": base64.urlsafe_b64encode(
                                    testo.encode()).decode().rstrip("=")}}]}}
                testo = ("Gentile RINALDI GIULIA\nti inviamo il codice OTP per firmare il verbale (e tutti gli eventuali allegati) "
                         "relativi alla seguente attività scolastica:\nPDP T.F.\nCodice: {}\n® ARGO Software")
                ogg = f"Invio OTP per Attivita: PDP T.F. del {a0}-10-30"
                posta = {"m1": mail(ogg, testo.format("482913"), "comunicazioni-scuola@portaleargo.it", 1),
                         "m2": mail(ogg, testo.format("111111"), "comunicazioni-scuola@portaleargo.it", 60),
                         "m3": mail(ogg, testo.format("999999"), "truffa@esempio.it", 0)}
                if u.path == "/gmail/profile":
                    return self.manda(200, json.dumps({"emailAddress": "giulia@scuola.it"}), tipo="application/json")
                if u.path == "/gmail/messages":
                    srv.ricerche_gmail.append(parse_qs(u.query).get("q", [""])[0])
                    return self.manda(200, json.dumps({"messages": [{"id": k} for k in posta]}), tipo="application/json")
                k = u.path.rsplit("/", 1)[1]
                return self.manda(200, json.dumps(posta[k]), tipo="application/json") if k in posta else self.manda(404)
            if u.path == "/consenso-ok":
                q = parse_qs(u.query)
                un = q["u"][0]  # come Argo: la sessione resta solo con "Ricordami"
                return self.manda(302, loc=argo.RITORNO + "&code=COD-" + un,
                                  biscotto=("sso=" + un) if q.get("r") == ["true"] else None)
            self.manda(404)

        def didup(self, grezzo):
            """Imita la bacheca DidUP: elenco, dettaglio, link firmato dell'allegato, conferma."""
            tok = (self.headers.get("Authorization") or "").removeprefix("Bearer ")
            try:
                un = json.loads(base64.urlsafe_b64decode(tok.split(".")[1] + "==")).get("u", "")
            except (IndexError, ValueError):
                return None
            servizio = self.path.removeprefix("/wsxrest/api/rest/")
            if self.headers.get("cod-prodotto") != "WSX":
                return None
            if servizio == "login":
                return {"success": True, "uid": "didup-" + un, "annoScolastico": a0, "user": un}
            if self.headers.get("x-auth-token") != "didup-" + un or self.headers.get("anno-scolastico") != str(a0):
                return None
            corpo = json.loads(grezzo or "{}")
            stato = srv.conferme.setdefault(un, {})
            if servizio == "bachecanuova/listamessaggibachecadocente":
                if un != "giulia.r" or corpo.get("anno") != a0:
                    return {"success": True, "data": {"listaMessaggi": []}}
                return {"success": True, "data": {"listaMessaggi": [
                    {"pk": 11, "desMessaggio": "Circolare 48 - Collegio docenti", "desCategoria": "Circolari",
                     "datGiorno": f"{a0}-11-10", "numAllegati": 1, "docentiPv": True,
                     "docentiPvConfermata": 11 in stato, "flgAdesione": None},
                    {"pk": "12AB9F", "desMessaggio": "Sciopero del 20 novembre", "datGiorno": f"{a0}-11-12", "numAllegati": 0,
                     "docentiPv": False, "docentiAd": True, "datScadenzaAdesione": f"{a0 + 1}-08-30",
                     "docentiAdConfermata": "12AB9F" in stato, "flgAdesione": stato.get("12AB9F", (None,))[0],
                     "adesioneModificabile": True},
                    {"pk": 13, "desMessaggio": "Vecchia circolare", "datGiorno": f"{a0}-09-10", "numAllegati": 0,
                     "docentiPv": True, "docentiPvConfermata": True, "dataConfermaPv": "11/09/2026"}]}}
            if servizio == "bachecanuova/loaddatidettagliomessaggiobacheca":
                return {"success": True, "data": {"listaAllegati": [{"pk": 900 + corpo["pk"], "desFile": "Circolare n 074 Permessi studio anno 2026- Riapertura termini TFA Sostegno -ottobre_dicembre 2026 con un nome davvero molto lungo.docx (1).pdf"}]
                                                  if corpo.get("pk") == 11 else []}}
            if servizio == "bachecanuova/richiediurlallegato":
                return {"success": True, "data": {"url": f"{base}/firmato/{corpo['pk']}?firma=abc"}}
            if servizio == "comunicazioni/attivita-per-anagrafe":
                if un != "giulia.r" or corpo.get("numAnno") != a0:
                    return []
                return [
                    {"pk": "AT1", "desDescrizione": "PDP T.F.", "datAttivita": f"{a0}-10-30", "flgPei": "D", "flgStatoPei": "P",
                     "alunno": {"pk": "AL9", "desNome": "Tommaso", "desCognome": "Fabbri"}, "desFilePdf": "verbale-glo.pdf",
                     "desVerbale": "Verbale GLO", "desFilePei": "pdp.pdf",
                     "tscuClassiInterne": {"desClasseFull": "2B secondaria"}},
                    {"pk": "AT2", "desDescrizione": "Consiglio di classe 2B", "datAttivita": f"{a0}-11-05", "flgPei": None},
                    {"pk": "AT3", "desDescrizione": "PEI M.R.", "datAttivita": f"{a0}-10-20", "flgPei": "H", "flgStatoPei": "R",
                     "datFirmaVerbale": f"{a0}-10-25", "datRichiestaFirma": f"{a0}-10-21", "flgRichiestaFirma": "M"}]
            if servizio == "comunicazioni/stato-partecipante":
                if corpo.get("pkAttivita") == "AT1":
                    return {"pk": "AT1", "flgRichiestaFirma": "M", "datRichiestaFirma": dt.date.today().isoformat(),
                            "datFirmaVerbale": srv.firmati.get("AT1")}
                return {"pk": corpo.get("pkAttivita"), "flgRichiestaFirma": None}
            if servizio == "comunicazioni/allegati-meet":
                return [{"pk": "ALL1", "desAllegato": "Relazione clinica", "desFile": "relazione.pdf"}] \
                    if corpo.get("pkAttivita") == "AT1" else []
            if servizio == "comunicazioni/download-pei":
                return ("TESTO", f"{base}/doc/pei-{corpo.get('pkAttivita')}")
            if servizio == "comunicazioni/download-file":
                return ("TESTO", f"{base}/doc/{corpo.get('tipoAllegato')}-{corpo.get('pkAllegato')}")
            if servizio == "comunicazioni/firma-otp":
                srv.tentativi_firma.append((corpo.get("pkAttivita"), corpo.get("otp")))
                if corpo.get("pkAttivita") == "AT1" and corpo.get("otp") == "482913":
                    srv.firmati["AT1"] = dt.date.today().isoformat()
                    return {"success": True, "message": "Firma apposta correttamente"}
                return {"success": False, "message": "Codice OTP errato"}
            if servizio == "bachecanuova/confermapresavisioneadesione":
                if corpo.get("pk") == 11 and 911 not in srv.scaricati:
                    return {"success": False, "msg": "Scaricare prima l'allegato"}
                stato[corpo["pk"]] = (corpo.get("flgAdesione"), corpo.get("presaVisione"), corpo.get("downloadEffettuato"))
                return {"success": True, "data": {"docentiAdConfermata": True}}
            return None

        def personale(self, grezzo):
            """Imita il programma Personale: login e ricerche (solo per giulia.r ci sono assenze)."""
            tok = (self.headers.get("Authorization") or "").removeprefix("Bearer PTOK-")
            servizio = self.path.removeprefix("/personale/rest/")
            if servizio == "login":
                if tok == "nuovo.doc":
                    return {"success": False, "msg": "Utente non abilitato"}
                return {"uid": "sess-" + tok, "uidSubAnagrafe": "sub-" + tok,
                        "annoScolastico": {"datInizio": f"{a0}-09-01", "datFine": f"{a0 + 1}-08-31"}}
            if self.headers.get("x-auth-token") != "sess-" + tok or self.headers.get("argo-client-type") != "wwp.web":
                return None
            filtro = json.loads(grezzo)
            if filtro.get("uidSubAnagrafe") != "sub-giulia.r":
                return {"data": []}
            mp = {"codParticolarita": "MOTPERS", "desDescrizione": "Permesso per motivi personali o familiari",
                  "codOrariaGiorn": "G", "uid": "S_90_I"}
            if servizio == "assenza/search":
                return {"data": [
                    {"datInizio": f"{a0}-10-13", "datFine": f"{a0}-10-14", "numGiorni": 2, "tipoAssenza": mp},
                    {"datInizio": f"{a0}-10-20", "datFine": f"{a0}-10-20", "numGiorni": 1,
                     "tipoAssenza": {"codParticolarita": "FERIE", "desDescrizione": "Ferie", "codOrariaGiorn": "G"}}]}
            if servizio == "richiestascodip/search":
                return {"data": [
                    {"uid": "R-1314", "desNote": "", "prgReferente": 1, "uidAssenzaDef": "A-1314",
                     "datInizio": f"{a0}-10-13", "datFine": f"{a0}-10-14", "codStato": "DEF", "codParticolarita": "MOTPERS",
                     "desDescrizione": "Permesso per motivi personali o familiari", "desOrariaGiorn": "G"},
                    {"uid": "R-FWD", "datInizio": lunedi, "datFine": lunedi, "codStato": "FWD", "codParticolarita": "MOTPERS",
                     "desDescrizione": "Permesso per motivi personali o familiari", "desOrariaGiorn": "G"},
                    {"datInizio": lunedi, "datFine": lunedi, "codStato": "NUL", "codParticolarita": "MOTPERS",
                     "desDescrizione": "Permesso per motivi personali o familiari", "desOrariaGiorn": "G"}]
                    + ([] if "R-NEW" in srv.bozze_annullate else [
                        {"uid": "R-NEW", "datInizio": f"{a0}-11-20", "datFine": f"{a0}-11-20", "codStato": "NEW",
                         "codParticolarita": "MOTPERS", "desDescrizione": "Permesso per motivi personali o familiari",
                         "desOrariaGiorn": "G"}])}
            return None

        def personale_ok(self):
            tok = (self.headers.get("Authorization") or "").removeprefix("Bearer PTOK-")
            return self.headers.get("x-auth-token") == "sess-" + tok and self.headers.get("argo-client-type") == "wwp.web"

        def do_PUT(self):
            grezzo = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
            if self.path == "/personale/rest/richiestascodip/annulla/fwd" and self.personale_ok():
                c = json.loads(grezzo)
                if "prgReferente" in c:  # come Argo vero: campo sconosciuto -> 400
                    return self.manda(400, json.dumps({"success": False, "msg": 'Unrecognized field "prgReferente"'}),
                                      tipo="application/json")
                if not c.get("desNoteAnnullamento") or len(c["desNoteAnnullamento"]) > 250 or c.get("uidAssenzaDef") != "A-1314":
                    return self.manda(200, json.dumps({"success": False, "msg": "Dati non validi"}), tipo="application/json")
                srv.annullate[c["uid"]] = c["desNoteAnnullamento"]
                return self.manda(200, json.dumps({"success": True, "msg": "Richiesta annullata"}), tipo="application/json")
            if self.path.startswith("/personale/rest/richiestascodip/annulla/new/") and self.personale_ok() and not grezzo:
                srv.bozze_annullate.append(self.path.rsplit("/", 1)[-1])
                return self.manda(200, json.dumps({"success": True, "msg": "Richiesta annullata"}), tipo="application/json")
            return self.manda(401)

        def do_POST(self):
            if self.path == "/google/token":
                q = parse_qs(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode())
                if q.get("client_id") != ["cid-prova"] or q.get("client_secret") != ["segreto-prova"]:
                    return self.manda(401)
                if q.get("grant_type") == ["authorization_code"] and q.get("code") == ["GCOD"]:
                    return self.manda(200, json.dumps({"access_token": "GACC", "refresh_token": "GREF", "expires_in": 3600,
                                                       "scope": "https://www.googleapis.com/auth/gmail.readonly"}),
                                      tipo="application/json")
                if q.get("grant_type") == ["refresh_token"] and q.get("refresh_token") == ["GREF"]:
                    return self.manda(200, json.dumps({"access_token": "GACC", "expires_in": 3600}), tipo="application/json")
                return self.manda(400, json.dumps({"error": "invalid_grant"}), tipo="application/json")
            if self.path.startswith("/personale/rest/richiestasco/uploadallegato?"):
                corpo = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                q = parse_qs(urlparse(self.path).query)
                if not self.personale_ok() or q.get("autore") != ["DIP"] or b"filename=" not in corpo:
                    return self.manda(401)
                nome = base64.b64decode(self.headers.get("X-File-Name") or "").decode()
                srv.allegati_argo.append((q["uidRichiesta"][0], nome, int(self.headers.get("X-File-Size") or 0)))
                return self.manda(200, json.dumps({"success": True}), tipo="application/json")
            grezzo = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
            if self.path.startswith("/wsxrest/api/rest/"):
                r = self.didup(grezzo)
                if isinstance(r, tuple):  # risposta di solo testo (link di download)
                    return self.manda(200, r[1], tipo="text/plain")
                return self.manda(200, json.dumps(r), tipo="application/json") if r is not None else self.manda(401)
            if self.path.startswith("/personale/rest/"):
                r = self.personale(grezzo)
                return self.manda(200, json.dumps(r), tipo="application/json") if r is not None else self.manda(401)
            corpo = parse_qs(grezzo)
            v = {k: x[0] for k, x in corpo.items()}
            if self.path == "/auth/sso/login":
                if v.get("challenge") != "abc&1" or v.get("login") != "true":
                    return self.manda(400)
                un = v["username"].lower()
                srv.tentativi[un] = srv.tentativi.get(un, 0) + 1
                if un == "con.otp":
                    return self.manda(200, '<form id="otpForm"></form>')
                if un in persone and v["password"] == "giusta":
                    return self.manda(302, loc=f"/consenso-ok?u={un}&r={v.get('remember_me')}")
                return self.manda(200, self.modulo())
            if self.path == "/oauth2/token":
                if v.get("grant_type") != "authorization_code" or not v.get("code_verifier"):
                    return self.manda(400)
                if v["code"].startswith("PCOD-"):
                    if v.get("client_id") != argo.PERSONALE_CLIENT:
                        return self.manda(400)
                    return self.manda(200, json.dumps({"access_token": "PTOK-" + v["code"][5:]}), tipo="application/json")
                un = v["code"].removeprefix("COD-")
                d = {"sub": "id-" + un, "preferred_username": un} | persone[un]
                return self.manda(200, json.dumps({"access_token": jwt({"scope": "argo", "u": un}), "id_token": jwt(d)}),
                                  tipo="application/json")
            self.manda(404)

    srv = server.ThreadingHTTPServer(("127.0.0.1", 0), Finto)
    srv.tentativi = {}
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    argo.AUTH = argo.PORTALE = base
    argo.RITORNO = base + "/voti/oidc-callback.html?classic"
    argo.PERSONALE_RITORNO = base + "/argopersonale/oidc-callback.html"
    argo.PERSONALE_API = base + "/personale/rest/"
    argo.DIDUP_API = base + "/wsxrest/api/rest/"
    srv.scaricati, srv.conferme = set(), {}
    srv.annullate, srv.allegati_argo, srv.bozze_annullate = {}, [], []
    srv.firmati, srv.tentativi_firma, srv.documenti_scaricati, srv.ricerche_gmail = {}, [], [], []
    import posta
    posta.TOKEN_URL, posta.GMAIL_API = base + "/google/token", base + "/gmail/"
    os.environ["SMARTDESK_GOOGLE_CLIENT_ID"], os.environ["SMARTDESK_GOOGLE_CLIENT_SECRET"] = "cid-prova", "segreto-prova"
    return srv


def srv_ricerche_ok(finto):
    return bool(finto.ricerche_gmail) and all("from:comunicazioni-scuola@portaleargo.it" in q and "Invio OTP" in q
                                              for q in finto.ricerche_gmail)


def main():
    tmp = tempfile.mkdtemp(prefix="sportello-prova-")
    server.DATI = tmp
    server.prepara_db()
    pw = server.crea_demo()
    srv = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Gestore)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    imp = {"settimana_corta": "1", "patrono": ""}

    def lav(n):
        d = dt.date.today()
        while True:
            d += dt.timedelta(days=1)
            if server.lavorativo(d, imp):
                n -= 1
                if n <= 0:
                    return d

    def entra(u):
        c = Client(base)
        s, r = c.chiama("/api/accesso", {"username": u, "password": pw})
        controlla(s == 200, f"accesso di {u}")
        return c

    print("Accesso")
    anon = Client(base)
    controlla(anon.chiama("/api/home")[0] == 401, "senza accesso: 401")
    controlla(anon.chiama("/api/accesso", {"username": "g.rinaldi", "password": "sbagliata"})[0] == 401, "password sbagliata")
    doc, seg, dir_, dsga, ata = (entra(u) for u in ("s.conti", "segreteria", "dirigente", "dsga", "r.greco"))
    s, io = doc.chiama("/api/io")
    controlla(not io["staff"] and not io["timbrature"], "docente: niente gestione né timbrature")
    controlla("recupero" not in [t["id"] for t in io["tipologie"]], "docente non vede 'recupero ore'")

    print("Richiesta di ferie: giro completo")
    d1, d2 = lav(5), lav(6)
    s, a = doc.chiama("/api/richieste/anteprima", {"tipo": "ferie", "dal": d1.isoformat(), "al": d2.isoformat()})
    controlla(a["ok"] and a["quantita"] == 2, f"anteprima 2 giorni ({a})")
    s, r = doc.chiama("/api/richieste", {"tipo": "ferie", "dal": d1.isoformat(), "al": d2.isoformat(),
                                         "allegati": [{"nome": "nota.txt", "mime": "text/plain",
                                                       "dati": base64.b64encode(b"ciao").decode()}]})
    controlla(s == 200, f"richiesta inviata ({r})")
    rid = r["id"]
    s, e = doc.chiama("/api/richieste", {"tipo": "ferie", "dal": d2.isoformat(), "al": d2.isoformat()})
    controlla(s == 400 and "sovrappone" in e["errore"], "sovrapposizione bloccata")
    s, e = doc.chiama("/api/richieste", {"tipo": "ferie", "dal": dt.date.today().isoformat()})
    controlla(s == 400 and "anticipo" in e["errore"], f"preavviso ({e.get('errore')})")
    s, e = doc.chiama("/api/richieste", {"tipo": "festivita", "dal": lav(10).isoformat(), "al": lav(14).isoformat()})
    controlla(s == 400 and "Limite" in e["errore"], f"limite festività ({e.get('errore')})")
    s, e = doc.chiama(f"/api/richieste/{rid}/azione", {"azione": "autorizza"})
    controlla(s == 400, "il docente non può autorizzarsi")
    s, lst = seg.chiama("/api/gestione/da-lavorare")
    controlla(any(x["id"] == rid for x in lst), "la segreteria la vede da lavorare")
    s, e = seg.chiama(f"/api/richieste/{rid}/azione", {"azione": "autorizza"})
    controlla(s == 400, "la segreteria non autorizza")
    s, _ = seg.chiama(f"/api/richieste/{rid}/azione", {"azione": "verifica"})
    controlla(s == 200, "verificata")
    s, lst = dsga.chiama("/api/gestione/da-lavorare")
    controlla(not any(x["id"] == rid for x in lst), "il DSGA non autorizza le ferie dei docenti")
    s, lst = dir_.chiama("/api/gestione/da-lavorare")
    controlla(any(x["id"] == rid for x in lst), "il dirigente la vede")
    s, _ = dir_.chiama(f"/api/richieste/{rid}/azione", {"azione": "autorizza"})
    controlla(s == 200, "autorizzata")
    s, det = doc.chiama(f"/api/richieste/{rid}")
    controlla(det["stato"] == "autorizzata" and len(det["storico"]) == 3, "storico con 3 passaggi")
    s, f = doc.chiama(f"/api/allegati/{det['allegati'][0]['id']}")
    controlla(f == b"ciao", "allegato scaricabile dal proprietario")
    controlla(ata.chiama(f"/api/allegati/{det['allegati'][0]['id']}")[0] == 403, "allegato negato ad altri")
    controlla(ata.chiama(f"/api/richieste/{rid}")[0] == 404, "richiesta altrui invisibile")
    usati_ferie = lambda: next(k for k in doc.chiama("/api/contatori")[1]["contatori"] if k["tipo"] == "ferie")["usati"]
    u0 = usati_ferie()
    s, e = doc.chiama(f"/api/richieste/{rid}/azione", {"azione": "chiedi_annullamento"})
    controlla(s == 400 and "motivazione" in e["errore"], "annullamento di una richiesta concessa: serve il motivo")
    s, r2 = doc.chiama(f"/api/richieste/{rid}/azione", {"azione": "chiedi_annullamento", "nota": "Sono rimasto a scuola"})
    controlla(s == 200 and r2["stato"] == "annullamento", "annullamento chiesto su una richiesta autorizzata")
    controlla(usati_ferie() == u0, "mentre si aspetta la conferma i giorni restano usati")
    controlla(any(x["id"] == rid for x in seg.chiama("/api/gestione/da-lavorare")[1]), "la segreteria vede l'annullamento da lavorare")
    s, _ = doc.chiama(f"/api/richieste/{rid}/azione", {"azione": "conferma_annullamento"})
    controlla(s == 400, "il docente non conferma da solo l'annullamento")
    s, r2 = doc.chiama(f"/api/richieste/{rid}/azione", {"azione": "ritira_annullamento"})
    controlla(s == 200 and r2["stato"] == "autorizzata", "richiesta di annullamento ritirata: torna autorizzata")
    doc.chiama(f"/api/richieste/{rid}/azione", {"azione": "chiedi_annullamento", "nota": "Sono rimasto a scuola"})
    s, r2 = seg.chiama(f"/api/richieste/{rid}/azione", {"azione": "conferma_annullamento"})
    controlla(s == 200 and r2["stato"] == "annullata" and usati_ferie() == u0 - det["quantita"],
              "annullamento confermato dalla segreteria: i giorni tornano disponibili")
    s, n = doc.chiama("/api/notifiche")
    controlla(any("autorizzata" in x["testo"] for x in n["elenco"]), "notifica di autorizzazione")

    print("Permesso breve ATA autorizzato dal DSGA, integrazione")
    s, r = ata.chiama("/api/richieste", {"tipo": "permesso_breve", "dal": lav(2).isoformat(), "ora_da": "09:00", "ora_a": "11:00"})
    controlla(s == 200, f"permesso breve ({r})")
    pid = r["id"]
    seg.chiama(f"/api/richieste/{pid}/azione", {"azione": "verifica"})
    s, lst = dsga.chiama("/api/gestione/da-lavorare")
    controlla(any(x["id"] == pid for x in lst), "il DSGA lo autorizza")
    s, e = dsga.chiama(f"/api/richieste/{pid}/azione", {"azione": "respingi"})
    controlla(s == 400 and "motivazione" in e["errore"], "respingere richiede motivazione")
    s, _ = dsga.chiama(f"/api/richieste/{pid}/azione", {"azione": "integra", "nota": "Indica chi ti sostituisce"})
    controlla(s == 200, "chiesta integrazione")
    s, _ = ata.chiama(f"/api/richieste/{pid}", {"dal": lav(2).isoformat(), "ora_da": "09:00", "ora_a": "10:30",
                                              "note": "Mi sostituisce Ricci"})
    s2, det = ata.chiama(f"/api/richieste/{pid}")
    controlla(s == 200 and det["stato"] == "inviata" and det["quantita"] == 1.5, "modificata e reinviata (1,5 ore)")
    s, e = ata.chiama("/api/richieste", {"tipo": "permesso_breve", "dal": lav(3).isoformat(), "ora_da": "08:00", "ora_a": "12:00"})
    controlla(s == 400 and "massimo" in e["errore"], "max 3 ore per volta")

    print("Malattia e richiesta generica")
    ul = dt.date.today()
    while not server.lavorativo(ul, imp):
        ul -= dt.timedelta(days=1)
    s, r = ata.chiama("/api/richieste", {"tipo": "malattia", "dal": ul.isoformat(), "al": lav(1).isoformat(),
                                         "campi": {"tipo_malattia": "Malattia ordinaria"}})
    controlla(s == 400 and "sovrappone" in r["errore"], "la malattia di prova di r.greco c'è già oggi")
    s, r = doc.chiama("/api/richieste", {"tipo": "generica", "campi": {"tipologia": "Certificato di servizio", "oggetto": "Per graduatoria"}})
    controlla(s == 200, "richiesta generica")
    s, det = seg.chiama(f"/api/richieste/{r['id']}")
    controlla([a["id"] for a in det["azioni"]] == ["evadi", "integra", "respingi"], f"azioni segreteria sulla generica")

    print("Bacheca")
    s, r = seg.chiama("/api/circolari", {"titolo": "Prova", "testo": "Testo", "destinatari": "ata", "adesione": True,
                                         "scadenza": lav(3).isoformat()})
    controlla(s == 200, "circolare pubblicata")
    cid = r["id"]
    controlla(doc.chiama(f"/api/circolari/{cid}")[0] == 404, "i docenti non vedono una circolare per l'ATA")
    s, e = ata.chiama(f"/api/circolari/{cid}/leggi", {"risposta": "boh"})
    controlla(s == 400, "risposta non valida")
    s, _ = ata.chiama(f"/api/circolari/{cid}/leggi", {"risposta": "Aderisco"})
    s, ci = seg.chiama(f"/api/circolari/{cid}")
    controlla(ci["statistiche"]["risposte"]["Aderisco"] == 1, "statistiche di adesione")
    s, lst = doc.chiama("/api/circolari?q=collegio")
    controlla(len(lst) == 1, "ricerca in bacheca")

    print("Bacheca dal feed pubblico Argo")
    ora_ms = int(dt.datetime.now().timestamp() * 1000)
    feed = {"categorie": [{"key": "k1", "descrizione": "Circolari"}], "items": [
        {"key": "a1", "titolo": "Circolare 50 - Assemblea sindacale", "descrizione": "Circolare 50 - Assemblea sindacale",
         "categorie": ["k1"], "lastModifiedAt": ora_ms, "files": [
             {"filename": "c50.pdf", "url": "https://esempio.it/c50"}, {"filename": "sigillo_c50.pdf", "url": "https://esempio.it/s"}]},
        {"key": "vecchia", "titolo": "Dell'anno scorso", "categorie": [], "lastModifiedAt": ora_ms - 400 * 86400000, "files": []}]}
    with server.db() as c0:
        c0.execute("UPDATE impostazioni SET valore='SC99999' WHERE chiave='argo_codice_scuola'")
        n1 = server.importa_bacheca_argo(c0, lambda url: feed)
        n2 = server.importa_bacheca_argo(c0, lambda url: feed)
    controlla(n1 == 1 and n2 == 0, "importata una volta sola, l'anno scorso escluso")
    s, lst = doc.chiama("/api/circolari?q=assemblea")
    controlla(len(lst) == 1 and lst[0]["fonte"] == "argo" and lst[0]["n_allegati"] == 1, "visibile in bacheca, senza la copia sigillata")
    s, det = doc.chiama(f"/api/circolari/{lst[0]['id']}")
    controlla(det["link_esterni"] == [{"nome": "c50.pdf", "url": "https://esempio.it/c50"}], "link al PDF di Argo")
    feed["items"] = feed["items"][1:]
    with server.db() as c0:
        server.importa_bacheca_argo(c0, lambda url: feed)
    controlla(not doc.chiama("/api/circolari?q=assemblea")[1], "tolta da Argo: tolta anche qui")

    print("Timbrature e cartellino")
    s, e = ata.chiama("/api/timbra", {"verso": "U"})
    controlla(s == 400, "uscita senza entrata bloccata")
    s, _ = ata.chiama("/api/timbra", {"verso": "E"})
    controlla(s == 200, "entrata")
    controlla(ata.chiama("/api/timbra", {"verso": "E"})[0] == 400, "doppia entrata bloccata")
    controlla(doc.chiama("/api/timbra", {"verso": "E"})[0] == 403, "docente: timbrature non attive")
    s, k = ata.chiama("/api/cartellino")
    controlla(s == 200 and k["ore"] > 0, f"cartellino del mese ({k.get('ore')} ore)")
    controlla(ata.chiama(f"/api/cartellino?utente=1")[0] == 403, "cartellino altrui negato")
    s, k = seg.chiama(f"/api/cartellino?utente={k['utente']['id']}")
    controlla(s == 200, "la segreteria vede il cartellino")
    s, csvb = seg.chiama(f"/api/cartellino.csv?utente={k['utente']['id']}")
    controlla(s == 200 and b"Giorno;Timbrature" in csvb, "CSV del cartellino")

    print("Documenti, personale, CSV")
    s, us = seg.chiama("/api/utenti")
    conti = next(x for x in us if x["username"] == "s.conti")
    s, r = seg.chiama("/api/documenti", {"tipo": "Cedolino", "titolo": "Cedolino prova", "utenti": [conti["id"]],
                                         "allegati": [{"nome": "c.pdf", "mime": "application/pdf",
                                                       "dati": base64.b64encode(server.pdf_semplice(["x"])).decode()}]})
    controlla(s == 200 and r["inviati"] == 1, "documento inviato")
    s, ds = doc.chiama("/api/documenti")
    controlla(any(d["titolo"] == "Cedolino prova" for d in ds), "il docente vede il documento")
    s, r = seg.chiama("/api/utenti", {"nome": "Mario", "cognome": "Bianchi", "username": "m.bianchi", "ruolo": "ata"})
    controlla(s == 200 and len(r["password"]) == 14, "nuovo utente con password provvisoria")
    controlla(seg.chiama("/api/utenti", {"nome": "X", "cognome": "Y", "username": "xy", "ruolo": "dirigente"})[0] == 403,
              "la segreteria non crea dirigenti")
    controlla(doc.chiama("/api/utenti")[0] == 403, "il docente non vede il personale")
    s, csvb = seg.chiama("/api/gestione/richieste.csv")
    controlla(s == 200 and csvb.startswith("﻿N.;".encode()), "CSV delle richieste")
    s, a = seg.chiama(f"/api/gestione/assenti?data={ul.isoformat()}")
    controlla(s == 200 and any("Greco" in x["nome"] for x in a["assenti"]), "assenti dell'ultimo giorno lavorativo")
    s, h = seg.chiama("/api/home")
    controlla(s == 200 and "da_lavorare" in h, "home della segreteria")
    s, _ = doc.chiama("/api/password", {"attuale": pw, "nuova": "breve"})
    controlla(s == 400, "password troppo corta")

    print("Accesso con Argo (finto server Argo)")
    finto = avvia_finto_argo()
    controlla(anon.chiama("/api/accesso", {"username": "giulia.r", "password": "giusta", "modo": "argo"})[0] == 403,
              "Argo disattivato: rifiutato")
    s, _ = dir_.chiama("/api/impostazioni", {"argo_attivo": "1", "argo_codice_scuola": "sc99999", "argo_nuovi": "0"})
    controlla(s == 200, "accesso Argo attivato dal dirigente")
    s, info = anon.chiama("/api/accesso-info")
    controlla(info["argo"] is True, "la pagina di accesso mostra Argo")
    g = Client(base)
    s, e = g.chiama("/api/accesso", {"username": "giulia.r", "password": "sbagliata", "modo": "argo"})
    controlla(s == 401 and "non corretti" in e["errore"], f"password Argo sbagliata ({e.get('errore')})")
    s, _ = g.chiama("/api/accesso", {"username": "giulia.r", "password": "giusta", "modo": "argo"})
    s2, io = g.chiama("/api/io")
    controlla(s == 200 and io["utente"]["username"] == "g.rinaldi", "riconosciuta per nome e cognome (Rinaldi Giulia)")
    controlla(io["utente"]["argo_utente"] == "giulia.r", "utente Argo collegato alla scheda")
    s, ct = g.chiama("/api/contatori")
    seg_ = ct.get("segreteria", {})
    ass = seg_.get("assenze", [])
    controlla(s == 200 and seg_.get("letto") and not seg_.get("errore"), "assenze lette dal programma della segreteria")
    controlla(sorted((x["tipo"], x["stato"], x["quantita"]) for x in ass)
              == [("ferie", "registrata", 1), ("motivi_personali", "bozza", 1), ("motivi_personali", "registrata", 2),
                  ("motivi_personali", "richiesta", 1)],
              f"assenze registrate e richiesta in attesa (le annullate no): {[(x['tipo'], x['stato']) for x in ass]}")
    mp = next(k for k in ct["contatori"] if k["tipo"] == "motivi_personali")
    controlla(mp["usati"] >= 2 and mp["attesa"] >= 1 and mp["residuo"] <= 0,
              f"motivi personali: usati {mp['usati']}, in attesa {mp['attesa']}, rimasti {mp['residuo']}")
    with server.db() as c0:
        uid_g = io["utente"]["id"]
        prima = server.utilizzo(c0, uid_g, "motivi_personali", server.inizio_anno(), server.fine_anno(server.oggi()))
        c0.execute("INSERT INTO richieste (utente_id,tipo,dal,al,quantita,stato,creata,aggiornata) VALUES "
                   "(?,?,?,?,?,?,?,?)", (uid_g, "motivi_personali", f"{server.inizio_anno().year}-10-14",
                                         f"{server.inizio_anno().year}-10-14", 1, "autorizzata", "x", "x"))
        dopo = server.utilizzo(c0, uid_g, "motivi_personali", server.inizio_anno(), server.fine_anno(server.oggi()))
        c0.execute("DELETE FROM richieste WHERE creata='x'")
    controlla(prima == dopo, "una richiesta dello Sportello già registrata in segreteria non si conta due volte")
    mp_reg = next(x for x in ass if x["tipo"] == "motivi_personali" and x["stato"] == "registrata")
    ferie = next(x for x in ass if x["tipo"] == "ferie")
    controlla(mp_reg["annullabile"] and not ferie["annullabile"],
              "si riconosce quale assenza viene da una richiesta (annullabile) e quale l'ha messa la segreteria")
    s, e = g.chiama("/api/assenze-segreteria/annulla", {"id": mp_reg["id"]})
    controlla(s == 400 and "motivo" in e["errore"], "annullamento: serve il motivo")
    s, e = g.chiama("/api/assenze-segreteria/annulla", {"id": mp_reg["id"], "nota": "x" * 251})
    controlla(s == 400 and "250" in e["errore"], "motivo oltre 250 caratteri: rifiutato come in Unica")
    s, e = g.chiama("/api/assenze-segreteria/annulla", {"id": ferie["id"], "nota": "Giorno sbagliato"})
    controlla(s == 400 and "segreteria" in e["errore"], "assenza inserita dalla segreteria senza richiesta: non annullabile")
    s, ra = g.chiama("/api/assenze-segreteria/annulla", {"id": mp_reg["id"], "nota": "Sono venuta a scuola",
                                                          "allegati": [{"nome": "dichiarazione.pdf", "mime": "application/pdf",
                                                                        "dati": base64.b64encode(b"%PDF prova").decode()}]})
    controlla(s == 200 and finto.annullate.get("R-1314") == "Sono venuta a scuola",
              f"l'annullamento arriva al programma della segreteria come da Unica ({ra})")
    controlla(finto.allegati_argo == [("R-1314", "dichiarazione.pdf", 10)] and not ra["allegati_non_caricati"],
              "l'allegato arriva alla richiesta nel programma della segreteria")
    s, det = g.chiama(f"/api/richieste/{ra['id']}")
    controlla(det["stato"] == "annullamento" and det["campi"]["motivo"] == "Sono venuta a scuola" and len(det["allegati"]) == 1,
              "in SmartDesk restano motivo e allegato dell'annullamento")
    s, e = g.chiama("/api/assenze-segreteria/annulla", {"id": mp_reg["id"], "nota": "di nuovo"})
    controlla(s == 400 and "già chiesto" in e["errore"], "non si chiede due volte")
    bozza = next(x for x in ass if x["stato"] == "bozza")
    controlla(bozza["annullabile"], "la bozza salvata su Argo si può annullare")
    s, rb = g.chiama("/api/assenze-segreteria/annulla", {"id": bozza["id"]})
    controlla(s == 200 and rb.get("bozza") and finto.bozze_annullate == ["R-NEW"],
              f"bozza annullata su Argo senza motivo, come in Argo Personale ({rb})")
    ct2 = g.chiama("/api/contatori")[1]
    controlla(not any(x["id"] == bozza["id"] for x in ct2["segreteria"]["assenze"]), "la bozza annullata sparisce dall'elenco")
    x2 = next(x for x in ct2["segreteria"]["assenze"] if x["id"] == mp_reg["id"])
    controlla(x2["richiesta"] and x2["richiesta"]["inviata"], "l'assenza mostra l'annullamento inviato")
    mp2 = next(k for k in ct2["contatori"] if k["tipo"] == "motivi_personali")
    controlla((mp2["usati"], mp2["attesa"]) == (mp["usati"], mp["attesa"]), "i conteggi non cambiano due volte")
    s, bd = g.chiama("/api/didup/bacheca")
    controlla(s == 200 and bd.get("collegata") and bd.get("da_fare") == 2,
              f"bacheca DidUP collegata all'accesso Argo: 2 da confermare ({bd.get('motivo') or bd.get('da_fare')})")
    s, e = g.chiama("/api/didup/bacheca/12AB9F/conferma", {"adesione": "Z"})
    controlla(s == 400, "adesione con risposta non valida: rifiutata")
    s, e = g.chiama("/api/didup/bacheca/12AB9F/conferma", {})
    controlla(s == 400 and "presa visione" in e["errore"], "presa visione su un messaggio che chiede solo l'adesione: rifiutata")
    s, r = g.chiama("/api/didup/bacheca/11/conferma", {})
    controlla(s == 200 and r["messaggio"]["pv_fatta"] and r["scaricati"] == 1 and 911 in finto.scaricati,
              "presa visione: l'allegato viene scaricato davvero e poi si conferma")
    controlla(finto.conferme["giulia.r"][11] == (None, True, True), "a DidUP arriva presa visione con download effettuato")
    s, pdf = g.chiama("/api/didup/allegato/11/0")
    controlla(s == 200 and pdf.startswith(b"%PDF"), "l'allegato scaricato si apre da SmartDesk")
    s, r = g.chiama("/api/didup/bacheca/12AB9F/conferma", {"adesione": "A"})
    controlla(s == 200 and r["messaggio"]["adesione"] == "A" and finto.conferme["giulia.r"]["12AB9F"][0] == "A",
              "adesione «Aderisco» registrata")
    s, bd = g.chiama("/api/didup/bacheca")
    controlla(bd.get("da_fare") == 0, "dopo le conferme non resta niente da fare")
    print("Firme dei verbali (DidUP, OTP)")
    s, fi = g.chiama("/api/firme")
    stati = [(x["pk"], x["stato"]) for x in fi.get("documenti", [])]
    controlla(s == 200 and stati == [("AT1", "da_firmare"), ("AT2", "in_attesa"), ("AT3", "firmato")],
              f"documenti da firmare letti da DidUP, prima quelli da firmare ({stati})")
    at1 = fi["documenti"][0]
    controlla(at1["tipo"] == "PDP" and at1["categoria"] == "Approvazione del PDP" and at1["iniziali"] == "T.F."
              and not at1["codice_in_posta"], "PDP riconosciuto, posta non ancora collegata")
    controlla(fi["posta"]["configurata"] and not fi["posta"]["collegata"], "collegamento con Google configurato ma non fatto")
    s, e = g.chiama("/api/firme/AT1/firma", {})
    controlla(s == 400 and "posta" in e["errore"], "senza posta collegata e senza codice non si firma")
    s, col = g.chiama("/api/firme/collega", {"origine": "javascript:alert(1)"})
    controlla(s == 400, "indirizzo di ritorno non valido: rifiutato")
    s, col = g.chiama("/api/firme/collega", {"origine": base})
    stato_g = re.search(r"state=([^&]+)", col.get("url", ""))
    stato_g = urllib.parse.unquote(stato_g.group(1)) if stato_g else ""
    controlla(s == 200 and "gmail.readonly" in urllib.parse.unquote(col["url"]) and "." in stato_g,
              "collegamento: Google chiede solo la lettura della posta")
    controlla(seg.chiama("/api/firme/ritorno", {"codice": "GCOD", "stato": stato_g})[0] == 400,
              "il ritorno di Google vale solo per chi ha avviato il collegamento")
    s, r = g.chiama("/api/firme/ritorno", {"codice": "GCOD", "stato": stato_g})
    controlla(s == 200 and r.get("email") == "giulia@scuola.it", f"posta collegata ({r})")
    controlla(g.chiama("/api/firme/ritorno", {"codice": "GCOD", "stato": stato_g})[0] == 400, "lo stesso ritorno non vale due volte")
    s, fi = g.chiama("/api/firme")
    at1 = fi["documenti"][0]
    controlla(fi["posta"]["collegata"] and at1["codice_in_posta"] and "codice" not in json.dumps(at1).replace("codice_in_posta", ""),
              "il codice arrivato nella posta viene riconosciuto (e non viene mandato al browser)")
    controlla(srv_ricerche_ok(finto), "su Gmail si cercano solo le mail OTP di Argo")
    s, docs = g.chiama("/api/firme/AT1/documenti")
    controlla(s == 200 and [d["nome"] for d in docs] == ["Verbale GLO", "PDP T.F.", "Relazione clinica"],
              f"documenti da leggere: verbale, PDP e allegati ({[d.get('nome') for d in docs] if s == 200 else docs})")
    s, pdf = g.chiama(docs[1]["url"]) if s == 200 else (0, b"")
    controlla(s == 200 and pdf.startswith(b"%PDF") and "pei-AT1" in finto.documenti_scaricati, "il PDP si apre da SmartDesk")
    s, e = g.chiama("/api/firme/AT2/firma", {})
    controlla(s == 400 and "non ha ancora mandato" in e["errore"], "senza codice inviato dalla segreteria non si firma")
    s, e = g.chiama("/api/firme/AT1/firma", {"otp": "000000"})
    controlla(s == 502 and "Codice OTP errato" in e["errore"], f"codice sbagliato: si vede il motivo di DidUP ({e})")
    s, r = g.chiama("/api/firme/AT1/firma", {})
    controlla(s == 200 and r.get("fonte") == "posta" and finto.firmati.get("AT1")
              and finto.tentativi_firma[-1] == ("AT1", "482913"),
              f"firma con il codice più recente della posta, non quello di un altro mittente ({finto.tentativi_firma})")
    s, e = g.chiama("/api/firme/AT1/firma", {})
    controlla(s == 400 and "già firmato" in e["errore"], "non si firma due volte")
    controlla(len(finto.tentativi_firma) == 2, "DidUP riceve solo le firme chieste dalla persona")
    controlla(seg.chiama("/api/firme")[0] == 409, "senza accesso Argo le firme non sono disponibili")
    g.chiama("/api/firme/scollega", {})
    controlla(not g.chiama("/api/firme")[1]["posta"]["collegata"], "posta scollegata")
    server.SESSIONI_PERSONALE.clear()
    s, e = g.chiama("/api/assenze-segreteria/annulla", {"id": mp_att_id(g), "nota": "prova"})
    controlla(s == 409 and "credenziali Argo" in e["errore"], "senza sessione Argo l'annullamento chiede di rientrare")
    s, e = seg.chiama("/api/didup/bacheca/11/conferma", {})
    controlla(s == 409 and "credenziali Argo" in e["errore"], "senza accesso Argo non si conferma su DidUP")
    controlla(seg.chiama("/api/didup/bacheca")[1].get("collegata") is False, "senza accesso Argo la bacheca DidUP non è collegata")
    controlla(not any(x in open(os.path.join(tmp, "argo-personale.json"), encoding="utf-8").read()
                      for x in ("giusta", "Rinaldi", "MOTPERS")), "il file di diagnosi delle assenze ha solo i numeri")
    s, e = Client(base).chiama("/api/accesso", {"username": "nuovo.doc", "password": "giusta", "modo": "argo"})
    controlla(s == 403 and "non è ancora collegato" in e["errore"], "sconosciuto senza creazione automatica: rifiutato")
    dir_.chiama("/api/impostazioni", {"argo_nuovi": "1", "argo_ruolo_nuovi": "docente"})
    n1 = Client(base)
    s, _ = n1.chiama("/api/accesso", {"username": "nuovo.doc", "password": "giusta", "modo": "argo"})
    s2, io = n1.chiama("/api/io")
    controlla(s == 200 and io["utente"]["cognome"] == "Verdi" and io["utente"]["solo_argo"], "account creato da Argo")
    controlla(n1.chiama("/api/password", {"attuale": "x", "nuova": "abcdefghi"})[0] == 400, "niente cambio password per chi entra con Argo")
    s, ct = n1.chiama("/api/contatori")
    controlla(s == 200 and "non abilitato" in ct["segreteria"]["errore"],
              f"programma Personale non disponibile: si entra lo stesso e si vede il motivo ({ct['segreteria']['errore']})")
    controlla(Client(base).chiama("/api/accesso", {"username": "nuovo.doc", "password": "giusta"})[0] == 401,
              "chi entra con Argo non ha una password dello Sportello")
    s, n = seg.chiama("/api/notifiche")
    controlla(any("creato con Argo" in x["testo"] for x in n["elenco"]), "la segreteria riceve l'avviso del nuovo account")
    am = Client(base)
    s, _ = am.chiama("/api/accesso", {"username": "Anco.Marzio.SC99999", "password": "giusta", "modo": "argo"})
    io = am.chiama("/api/io")[1]["utente"] if s == 200 else {}
    controlla(io.get("nome") == "Anco" and io.get("cognome") == "Marzio" and io.get("ruolo") == "docente",
              f"nome.cognome.CODICE: account creato con nome e cognome dal nome utente ({io.get('nome')} {io.get('cognome')})")
    s, e = Client(base).chiama("/api/accesso", {"username": "tullo.ostilio.SC999990", "password": "giusta", "modo": "argo"})
    controlla(s == 403, "codice scuola nel nome utente diverso (SC999990): rifiutato")
    controlla(am.chiama("/api/didup/allegato/11/0")[0] == 404, "gli allegati scaricati sono visibili solo a chi li ha aperti")
    s, e = Client(base).chiama("/api/accesso", {"username": "altra.scuola", "password": "giusta", "modo": "argo"})
    controlla(s == 403 and "questa scuola" in e["errore"], "persona di un'altra scuola: rifiutata")
    s, e = Client(base).chiama("/api/accesso", {"username": "con.otp", "password": "giusta", "modo": "argo"})
    controlla(s == 401 and "OTP" in e["errore"], "account con OTP: messaggio chiaro")
    s, e = seg.chiama(f"/api/utenti/{conti['id']}", {"argo_utente": "giulia.r"})
    controlla(s == 400 and "già collegato" in e["errore"], "lo stesso utente Argo non va su due persone")
    s, _ = seg.chiama(f"/api/utenti/{conti['id']}", {"argo_utente": "stefano.argo"})
    sc = Client(base)
    s, _ = sc.chiama("/api/accesso", {"username": "STEFANO.ARGO", "password": "giusta", "modo": "argo"})
    controlla(s == 200 and sc.chiama("/api/io")[1]["utente"]["username"] == "s.conti", "collegamento dalla scheda (maiuscole ignorate)")
    controlla(not any(pw_ in open(os.path.join(tmp, "argo-campi.json"), encoding="utf-8").read() for pw_ in ("giusta", "Verdi")),
              "il file di diagnosi non contiene password né nomi")
    for _ in range(3):
        Client(base).chiama("/api/accesso", {"username": "bloccami", "password": "sbagliata", "modo": "argo"})
    s, e = Client(base).chiama("/api/accesso", {"username": "bloccami", "password": "sbagliata", "modo": "argo"})
    controlla(s == 429, "dopo 3 errori si aspetta (per non far bloccare l'account Argo)")
    controlla(finto.tentativi.get("bloccami") == 3, "ad Argo arrivano solo 3 tentativi")
    vuoto = tempfile.mkdtemp(prefix="sportello-vuoto-")
    vecchio, server.DATI = server.DATI, vuoto
    server.prepara_db()
    with server.db() as c0:
        c0.execute("UPDATE impostazioni SET valore='1' WHERE chiave IN ('argo_attivo','argo_nuovi')")
        c0.execute("UPDATE impostazioni SET valore='SC99999' WHERE chiave='argo_codice_scuola'")
        p1 = server.utente_da_argo(c0, "anco.marzio.SC99999", {})
        p2 = server.utente_da_argo(c0, "tullo.ostilio.sc99999", {})
    controlla(p1["ruolo"] == "dirigente" and p2["ruolo"] == "docente",
              "database vuoto: il primo che entra con Argo è amministratore, gli altri no")
    server.DATI = vecchio
    finto.shutdown()

    print("Calendario")
    controlla(server.pasqua(2027) == dt.date(2027, 3, 28), "Pasqua 2027")
    controlla(server.giorni_lavorativi(dt.date(2026, 12, 21), dt.date(2026, 12, 27), {"settimana_corta": "1"}) == 4,
              "settimana di Natale con settimana corta: 4 giorni (21-24)")
    srv.shutdown()
    print()
    print("TUTTO OK" if not ERRORI else f"{len(ERRORI)} PROBLEMI: " + "; ".join(ERRORI))
    sys.exit(1 if ERRORI else 0)


if __name__ == "__main__":
    main()
