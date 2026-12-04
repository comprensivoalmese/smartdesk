# SmartDesk – Sportello del personale

App web per le esigenze del personale scolastico (docenti e ATA). Fa le stesse cose di Argo Unica:
le richieste di assenza passano da un percorso di autorizzazione, la bacheca chiede presa visione o
adesione, il personale ha il cartellino delle presenze e riceve i suoi documenti.

Usa solo Python 3.10+ (libreria standard): niente da installare. I dati stanno in `dati\`
(database SQLite e allegati).

## Avvio

- **Prova con dati inventati**: doppio clic su `avvia-demo.bat` (porta 8851, cartella `dati-demo\`).
  Utenti e password di prova sono in `dati-demo\credenziali-demo.txt`.
- **Uso vero**: la prima volta crea l'account del dirigente
  ```
  python server.py --crea-dirigente dirigente
  ```
  La password provvisoria si trova in `dati\primo-accesso.txt` (al primo accesso si cambia; poi cancella il file).
  Dopo si avvia con `avvia.bat` (porta 8850). Gli altri account si creano da **Gestione › Personale**.
- Per usarla dai telefoni della rete della scuola: `python server.py --host 0.0.0.0` e aprire
  `http://<IP del PC>:8850` (serve una regola del firewall per la porta).

## Accesso con le credenziali Argo

Il personale entra con lo stesso nome utente e la stessa password del portale Argo. Lo Sportello fa lo stesso
accesso del sito Argo (auth.portaleargo.it), controlla che le credenziali siano giuste e **non salva la password**.
Il server deve avere internet.

- **Avvio**: doppio clic su `avvia.bat` (= `python server.py --porta 8850 --attiva-argo SC15290 --argo-nuovi`).
  Si entra con «Credenziali Argo» e il nome utente nel formato `nome.cognome.SC15290`: nome, cognome e scuola si leggono
  da lì. Chi ha credenziali Argo valide di SC15290 riceve l'account al primo accesso, senza registrazione.
  **Il primo in assoluto diventa amministratore** (ruolo dirigente, vede la Gestione); gli altri entrano come docenti e
  la segreteria corregge il ruolo in Gestione › Personale.
- Per collegare a mano un utente Argo con un ruolo: `python server.py --collega-argo nome.cognome.SC15290 --ruolo segreteria`.
- Come si riconosce chi entra: 1) dal campo «Utente Argo» della sua scheda in Gestione › Personale; 2) altrimenti da nome
  e cognome che arrivano da Argo (se c'è una sola persona con quel nome, la scheda si collega da sola); 3) altrimenti, se
  in Impostazioni è attiva «Crea l'account al primo accesso», si crea un account nuovo (docente o ATA) e la segreteria
  riceve una notifica. Per crearlo il codice scuola deve comparire nei dati che Argo restituisce.
- Si fa un solo tentativo verso Argo per ogni invio; dopo 3 password sbagliate si aspetta 15 minuti, così Argo non
  blocca l'account.
- Non gestito ancora: account Argo con secondo codice (OTP), scelta tra più profili, consensi da accettare.
  Il messaggio d'errore lo dice; chi è in questi casi usa l'account dello Sportello.
- Diagnosi: dopo ogni accesso Argo riuscito `dati\argo-campi.json` elenca i **nomi** dei campi ricevuti da Argo (senza i
  valori). Serve a capire se Argo manda nome, cognome e codice scuola.

## Da telefono e tablet

Pagina pubblica: https://comprensivoalmese.github.io/smartdesk/ (QR e istruzioni per installarla come app).
L'app per telefono (`mobile/app`) entra in Argo attraverso un servizio Google Apps Script della scuola
(`mobile/script/Codice.gs`): la password serve solo per entrare e non viene salvata.

## Che cosa fa

**Per tutto il personale**
- Richieste: ferie, festività soppresse, motivi personali/familiari, permesso breve, recupero ore (ATA),
  malattia, visita medica (oraria per ATA o giornata intera), Legge 104, congedo parentale, malattia del figlio,
  lutto, matrimonio, concorsi/esami, formazione (docenti), richiesta generica alla segreteria (certificati, IBAN...).
- Controlli automatici: giorni lavorativi (domeniche, festività nazionali, Pasquetta, patrono, sabato con settimana
  corta), preavviso minimo, limiti annui e mensili, ferie residue, sovrapposizioni. L'anteprima dice subito quanti
  giorni/ore conta la richiesta o perché non va.
- Allegati (anche dopo l'invio), cronologia di ogni passaggio, annullamento, integrazione su richiesta della segreteria.
- Situazione ferie e permessi con usati / in attesa / rimasti.
- Bacheca con ricerca, presa visione e adesione (es. sciopero: aderisco / non aderisco / non ho ancora deciso, con scadenza).
- Presenze (ATA, e docenti se attivato): timbratura entrata/uscita, cartellino mensile con saldo ore, CSV e stampa.
- Documenti personali (cedolini, CU, contratti) inviati dalla segreteria.
- Notifiche a ogni cambio di stato; funziona da telefono (menu in basso) e si può installare come app.

**Per segreteria, DSGA e dirigente** (menu Gestione)
- Da lavorare: la segreteria verifica (o registra le malattie, evade le richieste generiche); il dirigente autorizza;
  il DSGA autorizza ferie, festività, permessi brevi, recuperi e visite orarie del personale ATA.
- Tutte le richieste con filtri ed esportazione CSV.
- Calendario delle assenze con chi è assente ogni giorno.
- Personale: anagrafica, ruolo, ferie spettanti e residue dell'anno precedente, ore giornaliere, reimpostazione password.
- Bacheca: nuove circolari con allegati, chi ha letto e chi no, risposte di adesione, CSV.
- Correzione delle timbrature (con motivo; non sulle proprie).
- Impostazioni: nome scuola, settimana corta, patrono, timbrature per i docenti.

## Firma dei verbali con codice OTP (PEI, PDP, organi collegiali)

La pagina **Firme dei verbali** mostra le attività di DidUP > Documenti da firmare (consigli, GLO, PEI, PDP).
Per ognuna si aprono il verbale, il PEI/PDP e gli allegati; poi si preme **Firma** e si spunta
«Ho letto i documenti e firmo». SmartDesk firma **solo** il documento scelto dalla persona, mai da solo.

Il codice OTP lo manda la scuola da `comunicazioni-scuola@portaleargo.it` con oggetto
«Invio OTP per Attivita: <attività> del <AAAA-MM-GG>». SmartDesk riconosce l'attività da titolo e data.

Il codice si scrive a mano oppure, con **«Prendi il codice dalla mia posta»**, lo cerca Google:

- si apre lo script **SmartDesk posta** (`mobile/script-posta`), che gira **con l'account Google di chi lo apre**:
  se serve, si entra con il proprio account nella pagina di Google (SmartDesk non vede mai password né posta);
- lo script legge solo le mail di `comunicazioni-scuola@portaleargo.it` degli ultimi 60 giorni, in sola lettura
  (`gmail.readonly`), trova quella dell'attività e mostra il codice;
- «Torna a SmartDesk con il codice» riapre la firma con il codice già scritto: si spunta «Ho letto» e si preme «Firma».
- Chi usa un PC condiviso può scegliere «Entra con un altro account Google» nella pagina dello script.
  Con più account Google aperti nello stesso browser gli script di Google a volte danno errore: meglio una finestra in incognito.

### Installare lo script SmartDesk posta (una volta)

1. script.google.com (account della scuola) > Nuovo progetto «SmartDesk posta».
2. Incollare `mobile/script-posta/Posta.gs` (anche su Pages: `servizio/Posta.gs.txt`) e, da *Impostazioni progetto* >
   «Mostra il file manifest», il contenuto di `mobile/script-posta/appsscript.json` (`servizio/posta-appsscript.json`).
3. *Esegui il deployment* > Nuovo deployment > App web: **Esegui come: utente che accede**,
   **Chi può accedere: chiunque in comprensivoalmese.it**.
4. Copiare l'indirizzo `…/exec`: nel telefono va in `mobile/app/config.js` (`SMARTDESK_POSTA`), sul PC in `server.py`
   (`POSTA_SCRIPT`) o nella variabile d'ambiente `SMARTDESK_POSTA`. Vuoto = pulsante nascosto.

Lo script accetta di tornare solo all'app su GitHub Pages, a `localhost` e agli indirizzi della rete locale.
Non costa niente e non serve Google Cloud.

## Collaudo

```
python prova_api.py
```
Avvia il server su una porta libera con dati di prova in una cartella temporanea e prova tutto il giro
(richiesta, verifica, autorizzazione, limiti, bacheca, timbrature, documenti, permessi d'accesso).

## Limiti di questa versione

- Le regole contrattuali (limiti, preavvisi) sono quelle più comuni del CCNL scuola e stanno in `TIPOLOGIE`
  dentro `server.py`: vanno controllate con la segreteria.
- Non è collegata ad Argo (Personale Web, Presenze, Emolumenti): i dati si inseriscono qui.
- Niente firma con OTP, niente pagamenti PagoPA, niente notifiche email o push.
- Senza HTTPS: va bene in rete interna; per l'uso da fuori serve un dominio con certificato.
