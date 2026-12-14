# Note per Claude: SmartDesk (Sportello Personale)
Nome dell'app (14/11): **SmartDesk** – "Sportello del personale", con "by Wolf Team" come crediti (lato e accesso).
Icona `static/icona.svg`: lupo del kit Wolf Team con occhiali tondi su sfondo viola->magenta. Tema scuro viola
predefinito, interruttore sole/luna nella barra in alto e sulla pagina di accesso (localStorage `sp-tema`).
Cartella e file restano `sportello-personale`.
- Circolari DidUP (14/11): all'accesso Argo si apre anche la sessione DidUP (`argo.apri_didup`, POST
  didattica.portaleargo.it/wsxrest/api/rest/login con il gettone del client 963ed..., header cod-prodotto WSX,
  argo-client-version 4.54.2, x-auth-token = uid, anno-scolastico). Tenuta SOLO in memoria (`SESSIONI_DIDUP`, per
  token di sessione): al riavvio del server si rientra con Argo. Bacheca: `bachecanuova/listamessaggibachecadocente`
  {anno}; conferma: prima `loaddatidettagliomessaggiobacheca` + `richiediurlallegato` e download VERO del file
  (salvato in `dati/didup-allegati/<utente>/<pk>/`), poi `confermapresavisioneadesione` {pk, presaVisione,
  flgAdesione A/N/X, downloadEffettuato: true}. Mai dichiarare il download senza averlo fatto. Conferme solo su
  clic dell'utente. Endpoint ricavati da /voti/classic/app.js (V.4.54.2), non ancora provati sul vero DidUP.

App web per le esigenze del personale scolastico, modello Argo Unica (richieste di assenza con verifica
segreteria -> autorizzazione dirigente/DSGA, bacheca con presa visione/adesione, timbrature e cartellino,
documenti personali, gestione). Creata il 14/11/2026 per Andrea Giorda. Si lavora **in italiano**.

- Solo libreria standard Python: `server.py` (API + SQLite + dati di prova), `static/` (index.html, app.js, style.css).
- Porte: 8850 uso vero, 8851 demo (`--dati dati-demo --demo`). Voce "sportello-personale" nel launch.json del progetto audio.
- Collaudo: `python prova_api.py` (deve dire TUTTO OK).
- Password: mai in chat. Demo in `dati-demo\credenziali-demo.txt`, primo dirigente in `dati\primo-accesso.txt`.
- GitHub: repo comprensivoalmese/smartdesk (push chiesto dall'utente il 14/11). `dati/` e `dati-demo/` mai su git.
- Non usare nomi o marchi Argo nell'interfaccia (a parte "Credenziali Argo" per l'accesso).
- Accesso Argo (14/11): `argo.py` (OIDC come Documents\assenze-argo, solo stdlib, password mai salvata), impostazioni
  `argo_*`, colonna `utenti.argo_utente`, account "solo Argo" = hash vuoto. Collaudato con un finto Argo in prova_api.py
  e verificato che la pagina vera di Argo ha ancora il modulo `loginForm`. **Provato con credenziali vere il 14/11: funziona**
  (`avvia.bat`: Argo attivo, SC15290, account creati al primo accesso; il primo, Andrea, è dirigente). Claims ricevuti:
  given_name, family_name, full_name, email, preferred_username, cod_min (10), customer_code (7 = SC...), user_type,
  roles, licenses, tenancy, birthdate. Non ancora usati: email, user_type/roles (potrebbero dare docente/ATA). OTP non gestito.
  Non fare tentativi di accesso ad Argo con credenziali dell'utente: rischio di blocco dell'account.
- Assenze dalla segreteria (14/11): all'accesso Argo, `argo.leggi_personale` usa la stessa sessione SSO per entrare
  nel programma Personale (client OIDC `ad175860-...`, ritorno `/argopersonale/oidc-callback.html`), poi
  `POST personale.portaleargo.it/personale/rest/login` (Bearer) -> `uid` (= x-auth-token) e `uidSubAnagrafe`, e in sola
  lettura `assenza/search` (assenze registrate, numGiorni) e `richiestascodip/search` (richieste, codStato FWD/DAU/AUT...).
  Salvate in tabella `assenze_argo` (tipo mappato da `codParticolarita`, es. MOTPERS -> motivi_personali, FERIE -> ferie);
  `utilizzo()` le conta per prime e aggiunge le richieste dello Sportello solo se non si sovrappongono. Se la lettura
  fallisce l'accesso vale lo stesso (`utenti.argo_errore`, mostrato in Situazione). Endpoint verificati dal browser
  sulla pagina vera; il passaggio `login` è ricavato dal codice di argopersonale (app.js V.1.50.2).- Annullamenti (14/11): `POST /api/assenze-segreteria/annulla` manda l'annullamento al programma Personale come Unica:
  PUT `richiestascodip/annulla/fwd` {uid, desNote, uidAssenzaDef, desNoteAnnullamento (max 250)} (MAI prgReferente: Argo risponde 400 "Unrecognized field"). Bozze (NEW, mai inoltrate): PUT `richiestascodip/annulla/new/<uid>` senza corpo e senza motivo; in assenze_argo hanno stato "bozza" e non contano nei contatori, poi gli
  allegati con POST multipart `richiestasco/uploadallegato?uidRichiesta=..&autore=DIP` (header X-File-Name base64,
  X-Filename-Encoder, X-File-Size, X-File-Type). Ricavato da argopersonale app.js, provato solo col finto Argo.
  L'assenza registrata si collega alla richiesta con le stesse date (`assenze_argo.rif`); senza richiesta (inserita
  dalla segreteria) non si annulla, come in Unica. Sessione Personale solo in memoria (`SESSIONI_PERSONALE`).
  Le richieste nate in SmartDesk restano in SmartDesk (la segreteria usa Argo): da decidere se mandarle ad Argo.

## Versione per telefono e tablet (14/11/2026)
- Pages (workflow `.github/workflows/pages.yml`, costruito da `mobile/costruisci.py`): presentazione con QR
  https://comprensivoalmese.github.io/smartdesk/ , app PWA in `/app/` (`?prova` = dati finti), `SmartDesk-server.zip`,
  codice del servizio in `/servizio/` (per reinstallarlo).
- App: `mobile/app/` (Home contatori, Assenze con annullamento, Bacheca DidUP, Profilo). Indirizzo del servizio in `mobile/app/config.js`.
- Servizio Google: progetto Apps Script **"SmartDesk servizio"** dell'account **autorizzazioni@comprensivoalmese.it**
  (ID 1VqaU5mu1jAjeq2DBFGITj8BNCXDs-R5Wp7hRqIKvwFnFCuK6w1sT9NEf), web app "esegui come me", accesso "Chiunque",
  deployment "SmartDesk mobile v1". Codice = `mobile/script/Codice.gs`. Per aggiornarlo: incollare il codice (dal
  browser integrato: `fetch` da `/servizio/Codice.gs.txt` su Pages e `monaco.editor.getModels()[0].setValue`; localhost
  e appunti non funzionano), salvare, Gestisci deployment > modifica > Nuova versione (l'URL /exec resta lo stesso).
- Password mai salvata; sessione in CacheService 6 h; solo utenti .SC15290; 3 errori = 15 min di attesa.
- Collaudato dall'utente il 14/11: accesso vero OK e annullamento di una richiesta riuscito (stato "Annullata" in Argo). Servizio versione 4 (14/11 18:58, con annullamento bozze, non ancora provato su una bozza vera).

## Firma OTP dei verbali (4/12/2026)
- DidUP (classic/app.js 4.54.2, `apriDocDaFirmare`/`firmaDocumento`): elenco `comunicazioni/attivita-per-anagrafe` {numAnno} (lista),
  stato `comunicazioni/stato-partecipante` {pkAttivita} (flgRichiestaFirma S=SMS/M=mail/N, datRichiestaFirma, datFirmaVerbale),
  documenti `allegati-meet`, `download-pei` {pkAttivita} e `download-file` {pkAllegato, tipoAllegato V|F} (rispondono col link come testo),
  firma `comunicazioni/firma-otp` {pkAttivita, otp} -> {success, message}. flgPei H=PEI, D=PDP, V=votazione.
- Mail OTP: da comunicazioni-scuola@portaleargo.it, oggetto "Invio OTP per Attivita: <titolo> del <AAAA-MM-GG>", testo "Gentile COGNOME NOME ... Codice: 123456".
- Codice dalla posta: tolto il collegamento Gmail via Google Cloud (Cloud Console chiede la verifica in 2 passaggi,
  l'utente non vuole costi). Ora Apps Script **SmartDesk posta** (`mobile/script-posta`, USER_ACCESSING + DOMAIN, servizio avanzato Gmail v1 (con UrlFetch REST dava 403: Gmail API non attiva nel progetto Cloud predefinito),
  gmail.readonly): pulsante «Prendi il codice dalla mia posta» su PC (`POSTA_SCRIPT` in server.py /
  env SMARTDESK_POSTA) e telefono (`SMARTDESK_POSTA` in config.js); torna con `#/firme?firma=<pk>&otp=<codice>`,
  la firma resta su click + spunta "Ho letto". L'utente voleva far scrivere user/password Google in SmartDesk:
  spiegato che non si puo' (si entra solo dalla pagina di Google, anche con "Entra con un altro account").
- Telefono: azioni firme/documentiFirma/firma in Codice.gs. Servizio Apps Script versione 6 (15/12, versioni Argo 1.50.3 / 4.55.0 con aggiornamento automatico dopo un 410).
- Script SmartDesk posta: progetto 16SuQ8DCtdkkvZIV6Bg42OJgHkDCMY4nhzb_IiUAX3R3RkHw8OxSoXAkM su autorizzazioni@ (/u/0), versione 3 (4/12, codice cliccabile; ritorno anche senza pk -> unico documento da firmare o CODICE_POSTA), URL in config.js e server.py. Da provare con un account che ha le mail OTP.
- Mai provato su DidUP vero: solo test automatici (prova_api.py) e dati finti.
- L'utente chiedeva la firma automatica; fatta invece su conferma per documento (la domanda e' rimasta senza risposta):
  firmare da soli richiederebbe di salvare la password Argo e nessuno leggerebbe il documento.

## Versioni Argo (15/12/2026)
- Assenze rotte dal 4/12: il programma Personale rispondeva **410** ad `assenza/search` perche' SmartDesk si presentava come 1.50.2
  (Argo era passato a 1.50.3); anche DidUP era passato da 4.54.2/2.5.1 a 4.55.0/2.6.0. Gli indirizzi API erano uguali.
- Ora: versioni aggiornate e, a ogni 410, `aggiorna_versioni` (argo.py) / `aggiornaVersioni` (Codice.gs, salvate nelle
  proprieta' dello script "versioni_argo") rileggono la versione da argopersonale/app.js (`VERSIONE:'x'`) e voti/classic/app.js
  (`VERSIONE:'x', VERSIONEMODERN:'y', BUILD:'z'`) e ripetono la chiamata. Test in prova_api.py (finto Argo che cambia versione).
