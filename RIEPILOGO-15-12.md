# SmartDesk – riepilogo dal 4/12 al 15/12/2026

## 1. Firme OTP (verbali, PEI, PDP)

La pagina **Firme OTP** (prima «Firme dei verbali») mostra le attività di DidUP > Documenti da firmare:
consigli di classe, GLO, PEI e PDP. Per ogni attività si aprono i documenti; poi si preme **Firma**,
si spunta «Ho letto i documenti e firmo» e si inserisce il codice OTP di 6 cifre.
SmartDesk firma **solo** il documento scelto dalla persona, mai da solo.

### Codice preso dalla posta: script «SmartDesk posta»

- Il collegamento a Gmail via Google Cloud è stato **tolto**: la Cloud Console chiede la verifica in 2 passaggi
  e non si volevano costi.
- Al suo posto c'è un Apps Script, **SmartDesk posta**, sull'account autorizzazioni@. Gira **con l'account Google
  di chi lo apre** e legge in sola lettura solo le mail di `comunicazioni-scuola@portaleargo.it`
  («Invio OTP per Attivita: … del AAAA-MM-GG»). SmartDesk non vede mai password né posta.
- Pulsante **«Prendi il codice dalla mia posta»** nella finestra di firma, su PC e telefono:
  1. si apre la pagina di Google (la prima volta chiede il permesso: *Avanzate*, poi *Consenti*);
  2. la pagina mostra il codice del documento;
  3. **cliccando sul codice** si torna a SmartDesk con il codice già scritto nella firma.
- Chi usa un PC condiviso trova «Entra con un altro account Google» in fondo alla pagina.
- Con più account Google aperti nello stesso browser lo script a volte dà errore: meglio una finestra in incognito.
- **Provato dall'utente**: il codice del Consiglio di classe è stato trovato nella posta.
- Versioni dello script: 1 (prima pubblicazione), 2 (servizio Gmail di Apps Script: le chiamate dirette davano 403),
  3 (codice cliccabile, ritorno più tollerante).
- Nota: nella schermata dei permessi di Google lo script compare come «Progetto senza titolo (Unverified)».

## 2. Assenze ferme dal 4/12: aggiornamento di Argo

- **Problema**: «Il programma Personale ha risposto 410 a assenza/search». Per Argo il 410 vuol dire
  «versione del client non aggiornata».
- **Causa**: Argo ha aggiornato i suoi programmi. Personale è passato da 1.50.2 a **1.50.3** e DidUP da 4.54.2 a
  **4.55.0**. SmartDesk si presentava con i numeri vecchi. Indirizzi e dati non sono cambiati.
- **Correzione**:
  - versioni aggiornate su PC (`argo.py`) e telefono (servizio Apps Script, **versione 6**);
  - se Argo risponde di nuovo 410, SmartDesk **legge da solo la versione nuova** dal portale Argo e ripete la
    richiesta: al prossimo aggiornamento di Argo non servirà intervenire.
- **Dopo la correzione**: per rivedere le assenze bisogna **uscire e rientrare con le credenziali Argo**. Fino al
  nuovo accesso resta visibile l'errore salvato il 4/12.

## 3. Altre modifiche

- Dicitura della pagina: **Firme OTP** (menu del PC, titolo e barra in basso del telefono).
- SmartDesk sul PC riacceso su http://localhost:8850 (dopo il riavvio del PC era spento).

## Come condividere l'app con un collega

Mandare il link **https://comprensivoalmese.github.io/smartdesk/** (c'è anche il QR da inquadrare).
Si entra con le **proprie credenziali Argo**; sul telefono si può aggiungere alla schermata Home.
Il SmartDesk del PC (localhost:8850) è raggiungibile solo da quel computer.

## Da verificare

- Assenze di nuovo visibili dopo un accesso con Argo (PC e telefono).
- Una firma OTP completa su DidUP vero.
- Annullamento di una bozza su Argo vero.
