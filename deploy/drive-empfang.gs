/**
 * Empfang der Wawi-Sicherungen in Google Drive (seit 2026-11-24).
 *
 * Laeuft in Google Apps Script, nicht auf dem Server. Der Server schickt jede
 * Nacht die verschluesselte Sicherung an den Link der Bereitstellung
 * (deploy/drive-kopie.sh); dieses Skript prueft Kennwort, Name und Pruefsumme
 * und legt sie in einem eigenen Ordner ab.
 *
 * Absichtlich kann es nur das: annehmen. Es gibt nichts heraus, und der Server
 * kann nichts loeschen oder ueberschreiben. Wer den Server uebernimmt, kommt
 * an die Kopien nicht heran.
 *
 * Einrichtung: deploy/README-Server.md, Abschnitt 10f.
 */

var ORDNER_NAME = 'Wawi-Sicherungen';
var AUFBEWAHRUNG_TAGE = 90;
// So viele bleiben in jedem Fall, auch wenn sie aelter sind: laeuft die
// Sicherung monatelang nicht, soll der erste neue Lauf nicht alles wegraeumen.
var MINDESTENS = 14;
// Mehr Uploads in 24 Stunden sind kein Betrieb, sondern jemand mit dem Kennwort.
var HOECHSTENS_JE_TAG = 6;
var HOECHSTENS_BYTES = 30 * 1024 * 1024;
var NAME = /^wawi-\d{4}-\d{2}-\d{2}-\d{4}\.tar\.gz\.gpg$/;

/** Einmal von Hand ausfuehren: legt Ordner und Kennwort an, zeigt beides im Protokoll. */
function einrichten() {
  var ablage = PropertiesService.getScriptProperties();
  if (!ablage.getProperty('ORDNER_ID')) {
    ablage.setProperty('ORDNER_ID', DriveApp.createFolder(ORDNER_NAME).getId());
  }
  if (!ablage.getProperty('KENNWORT')) {
    ablage.setProperty('KENNWORT', (Utilities.getUuid() + Utilities.getUuid()).replace(/-/g, ''));
  }
  Logger.log('Ordner: ' + DriveApp.getFolderById(ablage.getProperty('ORDNER_ID')).getUrl());
  Logger.log('BACKUP_DRIVE_KENNWORT=' + ablage.getProperty('KENNWORT'));
}

function doGet() {
  return antwort({ ok: false, fehler: 'nur POST' });
}

function doPost(e) {
  try {
    return antwort(annehmen(JSON.parse(e.postData.contents)));
  } catch (fehler) {
    return antwort({ ok: false, fehler: String((fehler && fehler.message) || fehler) });
  }
}

function annehmen(d) {
  var ablage = PropertiesService.getScriptProperties();
  var kennwort = ablage.getProperty('KENNWORT');
  if (!kennwort || !gleich(String(d.kennwort || ''), kennwort)) throw new Error('Kennwort falsch');
  if (!NAME.test(String(d.name || ''))) throw new Error('unerwarteter Dateiname');
  // Base64 braucht 4 Zeichen je 3 Byte - die Grenze gilt vor dem Dekodieren.
  if (String(d.daten || '').length > Math.ceil(HOECHSTENS_BYTES / 3) * 4) throw new Error('zu gross');

  var bytes = Utilities.base64Decode(d.daten);
  var summe = sha256(bytes);
  if (summe !== d.sha256) throw new Error('Pruefsumme stimmt nicht');

  var sperre = LockService.getScriptLock();
  sperre.waitLock(30000);
  try {
    var ordner = DriveApp.getFolderById(ablage.getProperty('ORDNER_ID'));
    var vorhanden = ordner.getFilesByName(d.name);
    if (vorhanden.hasNext()) {
      // Wiederholter Versuch nach abgerissener Antwort: dieselbe Datei ist gut,
      // eine andere unter demselben Namen nie.
      if (sha256(vorhanden.next().getBlob().getBytes()) !== summe) {
        throw new Error('gibt es schon mit anderem Inhalt');
      }
    } else {
      var alle = sicherungen(ordner);
      var gestern = Date.now() - 24 * 3600 * 1000;
      if (alle.filter(function (f) { return f.zeit > gestern; }).length >= HOECHSTENS_JE_TAG) {
        throw new Error('zu viele Uploads in 24 Stunden');
      }
      ordner.createFile(Utilities.newBlob(bytes, 'application/octet-stream', d.name));
      // Nicht entscheidend fuer diese Sicherung - ein Fehler hier darf sie
      // nicht als gescheitert melden.
      try { aufraeumen(ordner); } catch (egal) { Logger.log('Aufraeumen: ' + egal); }
    }
    return { ok: true, sha256: summe, bytes: bytes.length, anzahl: sicherungen(ordner).length };
  } finally {
    sperre.releaseLock();
  }
}

function sicherungen(ordner) {
  var liste = [];
  var dateien = ordner.getFiles();
  while (dateien.hasNext()) {
    var f = dateien.next();
    if (NAME.test(f.getName())) liste.push({ datei: f, zeit: f.getDateCreated().getTime() });
  }
  return liste.sort(function (a, b) { return b.zeit - a.zeit; });
}

/** In den Papierkorb, nicht endgueltig: dort bleiben sie noch 30 Tage. */
function aufraeumen(ordner) {
  var grenze = Date.now() - AUFBEWAHRUNG_TAGE * 24 * 3600 * 1000;
  sicherungen(ordner).slice(MINDESTENS).forEach(function (f) {
    if (f.zeit < grenze) f.datei.setTrashed(true);
  });
}

function sha256(bytes) {
  return Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, bytes)
    .map(function (b) { return ('0' + (b & 255).toString(16)).slice(-2); }).join('');
}

/** Vergleich ohne frühen Abbruch. */
function gleich(a, b) {
  if (a.length !== b.length) return false;
  var unterschied = 0;
  for (var i = 0; i < a.length; i++) unterschied |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return unterschied === 0;
}

function antwort(inhalt) {
  return ContentService.createTextOutput(JSON.stringify(inhalt))
    .setMimeType(ContentService.MimeType.JSON);
}
