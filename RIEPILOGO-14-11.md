# SmartDesk – riepilogo del lavoro del 14/11/2026

## 1. Versione per telefono e tablet

- **Presentazione con QR:** https://comprensivoalmese.github.io/smartdesk/
- **App (PWA):** https://comprensivoalmese.github.io/smartdesk/app/. Con `?prova` si apre con dati finti, senza collegarsi ad Argo.
- **Servizio Google Apps Script:**
  - Progetto "SmartDesk servizio" sull'account autorizzazioni@, web app con accesso "Chiunque".
  - Fa da tramite tra il telefono e Argo, perché il telefono non può chiamare Argo direttamente.
  - La password serve solo per entrare e non viene salvata. Sono accettati solo i nomi utente della scuola.
  - Dopo 3 errori di accesso si aspetta, così l'account Argo non viene bloccato.
  - Versione attiva: **4**. L'indirizzo `/exec` non cambia tra una versione e l'altra.
- **Pagine dell'app:** Home con i contatori, Assenze con annullamento, Bacheca DidUP, Profilo.
- **Pacchetto per PC:** `SmartDesk-server.zip` è scaricabile dalla stessa pagina.

## 2. Bacheca: ordine delle circolari

- In alto restano solo i messaggi **da confermare e non ancora scaduti**: presa visione o adesione da fare.
- Quando la scadenza è passata, il messaggio torna al suo posto, in ordine di data di pubblicazione.
- La regola vale sia sul PC sia sul telefono.

## 3. Annullamento delle assenze su Argo

| Stato della richiesta su Argo | Cosa fa SmartDesk | Motivo |
|---|---|---|
| **Bozza** (salvata su Argo, mai inviata) | Pulsante "Annulla la bozza": si annulla subito | Non serve |
| **Inoltrata, da autorizzare, autorizzata, vistata, registrata** | L'annullamento va alla segreteria, come da Unica, con eventuali allegati (fino a 5) | Obbligatorio, max 250 caratteri |
| **Già annullata, rifiutata, errata** | Nessun pulsante | – |
| **Assenza inserita dalla segreteria** senza una richiesta | Non si annulla, come in Unica: va chiesto alla segreteria | – |

- **Correzione:** Argo rispondeva *400* perché SmartDesk mandava il campo `prgReferente`, che Argo non conosce. Argo Personale non lo manda e ora nemmeno SmartDesk.
- **Errori più chiari:** se Argo rifiuta un'azione, SmartDesk mostra il motivo scritto da Argo invece del solo codice.
- **Provato:**
  - Annullamento di una richiesta: provato dall'utente il 14/11. Su Argo l'assenza del 22/10 risulta **"Annullata"**.
  - Annullamento delle bozze: provato solo con i test automatici e con i dati finti, non ancora su una bozza vera.

## 4. Repository

- `comprensivoalmese/smartdesk` è ora **pubblico**.
- Prima di renderlo pubblico ho controllato la storia del repo: niente password e niente dati del personale.
- Le cartelle `dati/` e `dati-demo/` non vanno mai su git.

## 5. Come aggiornare il servizio del telefono

1. Fai il push su `main`. GitHub Pages ripubblica il sito e anche `servizio/Codice.gs.txt`.
2. Nell'editor di Apps Script (account autorizzazioni@), sostituisci il codice con quello pubblicato su Pages e salva.
3. Vai su **Esegui il deployment → Gestisci deployment**, clicca la matita, scegli **Versione: Nuova versione** e poi **Esegui il deployment**.

## 6. Ancora da fare

- Provare l'annullamento di una **bozza vera** su Argo.
- Facoltativo: copia del database della versione PC su Drive.
- Facoltativo: confronto tra la bacheca di DidUP e quella di Unica.
