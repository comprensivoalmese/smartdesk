/**
 * SmartDesk posta – prende il codice OTP di Argo dalla posta di CHI LO USA.
 *
 * Web app pubblicata con «Esegui come: utente che accede» e «Chi può accedere: chiunque nel dominio»:
 * ognuno entra con il proprio account Google (nella pagina di Google, mai in SmartDesk) e lo script legge
 * solo la sua posta, solo le mail di comunicazioni-scuola@portaleargo.it, in sola lettura (gmail.readonly).
 * Usa il servizio avanzato «Gmail» di Apps Script (Servizi > Gmail API): si attiva dall'editor, senza Cloud Console.
 * Non salva niente: mostra il codice e, con un clic, lo riporta in SmartDesk.
 *
 * Parametri (tutti facoltativi): titolo, data (AAAA-MM-GG) e richiesta (AAAA-MM-GG) dell'attività da firmare,
 * pk (codice DidUP dell'attività), torna (indirizzo di SmartDesk a cui tornare).
 */
var MITTENTE = 'comunicazioni-scuola@portaleargo.it';
// Indirizzi di SmartDesk a cui si può tornare: l'app su GitHub Pages, il PC (localhost) e la rete della scuola.
var TORNA_OK = /^(https:\/\/comprensivoalmese\.github\.io\/smartdesk\/[\w\/.-]*|https?:\/\/(localhost|127\.0\.0\.1|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+)(:\d+)?\/[\w\/.-]*)$/;

function doGet(e) {
  var p = (e && e.parameter) || {};
  var torna = TORNA_OK.test(p.torna || '') ? p.torna : '';
  var pk = /^[\w.:=+-]{1,200}$/.test(p.pk || '') ? p.pk : '';
  var t = HtmlService.createTemplate(PAGINA);
  t.titolo = String(p.titolo || '').slice(0, 200);
  t.data = /^\d{4}-\d{2}-\d{2}$/.test(p.data || '') ? p.data : '';
  t.torna = torna;
  t.pk = pk;
  // perche' non si puo' tornare a SmartDesk (si vede in piccolo, per capire i problemi)
  t.motivo = !p.torna ? 'manca l\'indirizzo di SmartDesk' : !torna ? 'indirizzo di SmartDesk non accettato: ' + String(p.torna).slice(0, 80) : '';
  t.cambia = 'https://accounts.google.com/AccountChooser?continue=' +
    encodeURIComponent(ScriptApp.getService().getUrl() + '?' + Object.keys(p).map(function (k) {
      return encodeURIComponent(k) + '=' + encodeURIComponent(p[k]);
    }).join('&'));
  try {
    t.email = gmail(function () { return Gmail.Users.getProfile('me'); }).emailAddress || '';
    var mail = mailOtp();
    var richiesta = /^\d{4}-\d{2}-\d{2}$/.test(p.richiesta || '') ? p.richiesta : '';
    t.trovata = t.titolo ? abbina(mail, t.titolo, t.data, richiesta) : null;
    t.altre = t.trovata ? [] : mail.slice(0, 5);
    t.errore = '';
  } catch (err) {
    t.email = t.email || ''; t.trovata = null; t.altre = [];
    t.errore = String(err.message || err);
  }
  return t.evaluate().setTitle('SmartDesk – codice OTP')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1')
    .setXFrameOptionsMode(HtmlService.XFrameOptionsMode.DEFAULT);
}

function gmail(f) {
  try {
    return f();
  } catch (err) {
    throw new Error('Gmail non risponde: ' + String(err.message || err).slice(0, 300));
  }
}

/** Le mail OTP di Argo degli ultimi 60 giorni, dalla più recente: [{titolo, data, codice, gentile, ricevuta}]. */
function mailOtp() {
  var q = 'from:' + MITTENTE + ' subject:"Invio OTP" newer_than:60d';
  var el = gmail(function () { return Gmail.Users.Messages.list('me', { q: q, maxResults: 25 }); }).messages || [];
  var out = [];
  el.forEach(function (m) {
    var msg = gmail(function () { return Gmail.Users.Messages.get('me', m.id, { format: 'full' }); });
    var oggetto = ((msg.payload.headers || []).filter(function (h) { return /^subject$/i.test(h.name); })[0] || {}).value || '';
    var testo = testoDi(msg.payload);
    var o = /Invio OTP per Attivit[aà']*\s*:\s*(.+?)\s+del\s+(\d{4}-\d{2}-\d{2})\s*$/i.exec(oggetto);
    var c = /Codice\s*:?\s*(\d{6})\b/i.exec(testo);
    if (!c) return;
    var a = /attivit[aà] scolastica\s*:\s*\n?\s*(.+)/i.exec(testo);
    out.push({
      titolo: (o ? o[1] : (a ? a[1] : '')).trim(),
      data: o ? o[2] : '',
      codice: c[1],
      ricevuta: new Date(Number(msg.internalDate)),
    });
  });
  out.sort(function (x, y) { return y.ricevuta - x.ricevuta; });
  return out;
}

function testoDi(parte) {
  var testi = [];
  (function giro(p) {
    if (p.body && p.body.data && /^text\//.test(p.mimeType || '')) {
      // il servizio avanzato da' i byte gia' decodificati; l'API REST una stringa base64 web-safe
      var byte = typeof p.body.data === 'string' ? Utilities.base64DecodeWebSafe(p.body.data) : p.body.data;
      var s = Utilities.newBlob(byte).getDataAsString('UTF-8');
      if (/html/.test(p.mimeType)) {
        s = s.replace(/<br\s*\/?>|<\/p>|<\/div>/gi, '\n').replace(/<[^>]+>/g, ' ').replace(/&nbsp;/g, ' ')
          .replace(/&agrave;/g, 'à').replace(/&amp;/g, '&');
      }
      testi.push(s);
    }
    (p.parts || []).forEach(giro);
  })(parte);
  return testi.join('\n');
}

function normalizza(s) {
  return String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/\s+/g, ' ').trim();
}

/** La mail più recente dell'attività (stesso titolo e, se c'è, stessa data), non precedente alla richiesta di firma. */
function abbina(mail, titolo, data, richiesta) {
  var n = normalizza(titolo);
  return mail.filter(function (m) {
    if (normalizza(m.titolo) !== n) return false;
    if (data && m.data && m.data !== data) return false;
    if (richiesta && Utilities.formatDate(m.ricevuta, 'Europe/Rome', 'yyyy-MM-dd') < richiesta) return false;
    return true;
  })[0] || null;
}

function quando(d) {
  return Utilities.formatDate(d, 'Europe/Rome', "dd/MM/yyyy 'alle' HH:mm");
}

function link(torna, pk, codice) {
  return torna + '#/firme?' + (pk ? 'firma=' + encodeURIComponent(pk) + '&' : '') + 'otp=' + codice;
}

var PAGINA = [
  '<!DOCTYPE html><html><head><base target="_top"><style>',
  'body{font-family:system-ui,Segoe UI,Roboto,sans-serif;margin:0;background:#f5f3fb;color:#221c35}',
  '.box{max-width:520px;margin:24px auto;background:#fff;border-radius:14px;padding:22px;box-shadow:0 2px 12px #0001}',
  'h1{font-size:1.2em;color:#5b3fb5;margin:0 0 10px}.muted{color:#6b6680;font-size:.9em}',
  '.codice{display:block;font-size:2.2em;letter-spacing:8px;font-weight:700;text-align:center;margin:14px 0;color:#221c35;',
  'text-decoration:none;border:2px dashed #c9bdf2;border-radius:12px;padding:8px;cursor:pointer}.codice:hover{background:#f1edfd;border-color:#6d4fd1}',
  'a.cod{color:#4a3a8c;font-weight:700;cursor:pointer}',
  '.btn{display:inline-block;background:#6d4fd1;color:#fff;text-decoration:none;padding:11px 18px;border-radius:10px;font-weight:600}',
  '.btn.sec{background:#ece8f8;color:#4a3a8c}.riga{display:flex;gap:10px;flex-wrap:wrap;margin-top:14px}',
  '.no{background:#fdecec;color:#8a1f1f;padding:10px;border-radius:8px}.voce{border-top:1px solid #eee;padding:10px 0}',
  '</style></head><body><div class="box">',
  '<h1>Codice OTP per la firma</h1>',
  '<p class="muted">Posta letta: <b><?= email || "account Google" ?></b> · solo le mail di Argo, in sola lettura.</p>',
  '<? if (errore) { ?><p class="no"><?= errore ?></p><? } ?>',
  '<? if (trovata) { ?>',
  '  <p><b><?= trovata.titolo ?></b><? if (trovata.data) { ?> del <?= trovata.data.split("-").reverse().join("/") ?><? } ?></p>',
  '  <? if (torna) { ?><a class="codice" href="<?= link(torna, pk, trovata.codice) ?>" title="Inserisci il codice nella firma"><?= trovata.codice ?></a>',
  '  <p class="muted">Clicca sul codice per inserirlo nella firma di SmartDesk. Mail arrivata il <?= quando(trovata.ricevuta) ?>.</p>',
  '  <div class="riga"><a class="btn" href="<?= link(torna, pk, trovata.codice) ?>">Torna a SmartDesk con il codice</a></div>',
  '  <? } else { ?><a class="codice" data-copia="<?= trovata.codice ?>"><?= trovata.codice ?></a>',
  '  <p class="muted">Clicca sul codice per copiarlo, poi incollalo nella firma. Mail arrivata il <?= quando(trovata.ricevuta) ?>.</p><? } ?>',
  '<? } else { ?>',
  '  <? if (titolo) { ?><p>Nessuna mail con il codice per <b><?= titolo ?></b><? if (data) { ?> del <?= data.split("-").reverse().join("/") ?><? } ?>.</p>',
  '  <p class="muted">La mail può tardare qualche minuto: ricarica la pagina. Oppure sei entrato con un altro account.</p><? } ?>',
  '  <? if (altre.length) { ?><p class="muted">Ultimi codici arrivati:</p>',
  '    <? for (var i = 0; i < altre.length; i++) { ?><div class="voce"><? if (torna) { ?><a class="cod" href="<?= link(torna, pk, altre[i].codice) ?>"><?= altre[i].codice ?></a><? } else { ?><a class="cod" data-copia="<?= altre[i].codice ?>"><?= altre[i].codice ?></a><? } ?> · <?= altre[i].titolo ?> · <span class="muted"><?= quando(altre[i].ricevuta) ?></span></div><? } ?>',
  '  <? } else if (!errore) { ?><p class="muted">Nessuna mail OTP di Argo negli ultimi 60 giorni.</p><? } ?>',
  '  <div class="riga"><? if (torna) { ?><a class="btn sec" href="<?= torna ?>#/firme">Torna a SmartDesk</a><? } ?></div>',
  '<? } ?>',
  '<p class="muted" style="margin-top:18px">Non è la tua posta? <a href="<?= cambia ?>">Entra con un altro account Google</a>.</p>',
  '<? if (motivo) { ?><p class="muted" style="font-size:.75em">Ritorno a SmartDesk non disponibile: <?= motivo ?>.</p><? } ?>',
  '</div><script>',
  'document.querySelectorAll("[data-copia]").forEach(function (a) { a.onclick = function () {',
  '  var c = a.getAttribute("data-copia"), ok = function () { a.setAttribute("title", "Copiato"); a.style.background = "#e6f6ec"; };',
  '  var vecchio = function () { var x = document.createElement("textarea"); x.value = c; document.body.appendChild(x); x.select();',
  '    try { document.execCommand("copy"); ok(); } catch (e) {} x.remove(); };',
  '  if (navigator.clipboard) navigator.clipboard.writeText(c).then(ok, vecchio); else vecchio();',
  '}; });',
  '</script></body></html>'
].join('\n');
