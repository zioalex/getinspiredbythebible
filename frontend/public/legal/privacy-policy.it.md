---
lastUpdated: 2026-12-30
---

# Informativa sulla privacy

> _Questa traduzione è stata generata dall'intelligenza artificiale ed è fornita esclusivamente per comodità. In caso di omissioni, ambiguità o contraddizioni rispetto all'originale inglese, prevale la versione inglese, che resta canonica._

Ultimo aggiornamento: 30 dicembre 2026

## Chi siamo

Vox Quieta ("noi", "ci", "nostro") è un'app gratuita di ispirazione biblica. Il nostro sito è [https://voxquieta.org](https://voxquieta.org).

## Dati che raccogliamo

### Dati che fornisci tu

- **Messaggi della chat**: il testo che digiti viene inviato alla nostra API, che lo inoltra a fornitori terzi di servizi di IA (elencati di seguito) esclusivamente per generare una risposta basata sulle Scritture e verificarne la sicurezza. Non conserviamo i tuoi messaggi sui nostri server oltre il tempo necessario a generare la risposta, salvo i messaggi bloccati dal nostro sistema di sicurezza, che possono essere conservati fino a 30 giorni come descritto in «Conservazione dei dati». I messaggi che scegli di valutare inviando un feedback sono conservati come descritto alla voce «Feedback».
- **Feedback**: le valutazioni opzionali (pollice su/pollice giù) che invii sulle risposte, con un motivo e un commento facoltativi. Quando invii un feedback, conserviamo il tuo messaggio, la risposta dell'IA e il tuo commento per 30 giorni, e la valutazione, il motivo, l'identificativo del messaggio e i dettagli tecnici (modello, tempo di risposta, riferimenti ai versetti) per 90 giorni, al solo scopo di migliorare le nostre risposte. L'identificativo di sessione viene conservato solo come hash unidirezionale.
- **Modulo di contatto**: se ci scrivi tramite il modulo di contatto, conserviamo l'oggetto, il tuo messaggio e l'indirizzo e-mail che indichi per 90 giorni, al solo scopo di risponderti. L'identificativo di sessione viene conservato solo come hash unidirezionale e i dettagli del tuo browser o dispositivo non vengono memorizzati.
- **Ricerca di chiese**: se cerchi una chiesa, la città o il luogo che digiti viene inviato alla nostra API, che lo trasmette a [disciplestoday.org](https://disciplestoday.org) per trovare le chiese in quel luogo. Non lo conserviamo e non trasmettiamo il tuo nome, il tuo indirizzo e-mail, il tuo indirizzo IP o l'identificativo di sessione. Il luogo è solo quello che digiti: non leggiamo la posizione del tuo dispositivo.
- **Segnalazioni di bug dall'app mobile**: se scegli di inviare una segnalazione di bug, conserviamo le tue risposte, il tuo indirizzo e-mail, la versione dell'app, il modello del dispositivo, la versione del sistema operativo, la lingua dell'app e un breve registro tecnico per 90 giorni, al solo scopo di risolvere il problema e risponderti.

### Come i tuoi messaggi vengono elaborati dall'IA

Per rispondere alle tue domande, la nostra API invia il testo del tuo messaggio ai seguenti fornitori terzi di IA:

- **OpenRouter** — riceve il testo del tuo messaggio per generare la risposta basata sulle Scritture (completamento tramite modello linguistico) e per verificare la sicurezza dei messaggi (controllo di sicurezza dei contenuti Llama Guard).
- **Azure OpenAI (Microsoft)** — riceve il testo del tuo messaggio per calcolare gli embedding testuali usati per trovare i passi biblici più pertinenti.
- **OpenAI** — riceve il testo del tuo messaggio solo quando il nostro controllo di sicurezza principale (Llama Guard) è temporaneamente non disponibile, per verificarne la sicurezza (OpenAI Moderation).
- **Azure AI Content Safety (Microsoft)** — riceve il testo del tuo messaggio solo quando i nostri controlli di sicurezza precedenti non sono disponibili, per verificarne la sicurezza.

Il testo del tuo messaggio viene utilizzato da questi fornitori **esclusivamente** per generare la risposta a quel messaggio o verificarne la sicurezza. Non viene utilizzato da noi — né, secondo i termini API di ciascun fornitore, dal fornitore — per addestrare i loro modelli di IA generici e non viene mai usato a fini pubblicitari né venduto. Ciascun fornitore può conservarlo secondo i propri termini di trattamento dei dati: OpenAI conserva il testo dei messaggi che riceve per un massimo di 30 giorni per il monitoraggio degli abusi, dopodiché viene eliminato, salvo diversi obblighi di legge. Consulta l'[informativa sulla privacy di OpenRouter](https://openrouter.ai/privacy), l'[informativa sulla privacy di Microsoft](https://privacy.microsoft.com) e gli [impegni di OpenAI sulla privacy dei dati API](https://openai.com/enterprise-privacy/) per le rispettive pratiche di trattamento dei dati.

**Il tuo permesso nell'app per iPhone e iPad**: prima che venga inviato il tuo primo messaggio, l'app indica questi servizi di IA e ti chiede il permesso. Puoi revocarlo in qualsiasi momento in **Impostazioni > Elaborazione con IA**. Dopo la revoca, nessun messaggio viene inviato a questi servizi finché non lo consenti di nuovo.

### Dati raccolti automaticamente

- **Segnalazioni di crash**: in caso di arresto anomalo dell'app, Firebase Crashlytics raccoglie informazioni diagnostiche anonime (modello del dispositivo, versione del sistema operativo, versione dell'app, stack trace). Non sono inclusi identificatori personali.
- **Analisi dell'utilizzo**: Firebase Analytics raccoglie eventi di utilizzo anonimi (visualizzazioni di schermata, interazioni con le funzionalità) per aiutarci a migliorare l'app. Non sono inclusi identificatori personali.

Firebase è usato solo nell'app Android. L'app per iPhone e iPad e il sito web non usano Firebase, quindi i due punti precedenti non li riguardano.

### Dati che NON raccogliamo

- Non richiediamo la registrazione di un account.
- Non raccogliamo nome, indirizzo e-mail o numero di telefono, salvo l'indirizzo e-mail che scegli di indicare nel modulo di contatto o in una segnalazione di bug.
- Non tracciamo la tua posizione.
- **Paese approssimativo, solo per i numeri di emergenza**: se il tuo messaggio fa pensare che tu o qualcun altro possiate essere in pericolo, deduciamo il tuo paese dalla connessione (l'intestazione del paese di Cloudflare) o dalla lingua del dispositivo, al solo scopo di mostrarti i numeri di emergenza e di supporto locali corretti. Non viene mai memorizzato sui nostri server; la scheda viene salvata solo insieme alla tua conversazione, sul tuo dispositivo. Se scegli un altro paese sulla scheda, quel paese ci viene inviato solo per cercarne i numeri e non viene memorizzato sui nostri server.
- Non vendiamo i tuoi dati a terze parti.

## Cronologia delle conversazioni

La cronologia delle conversazioni è archiviata **solo localmente sul tuo dispositivo** e non viene mai caricata sui nostri server, salvo un messaggio e la relativa risposta che scegli di valutare (vedi «Feedback»):

- **App mobile:** un database cifrato on-device (Room/SQLite).
- **App web:** l'archiviazione locale del browser (IndexedDB), sul dispositivo che usi.

Puoi visualizzare, rinominare, eliminare o cancellare questa cronologia in qualsiasi momento. Puoi anche esportarla come **file cifrato con passphrase** per spostarla su un altro dei tuoi dispositivi: il file è cifrato con una passphrase che conosci solo tu, quindi resta nelle tue mani anche durante il trasferimento.

## Servizi di terze parti

| Servizio                            | Scopo                                                                                                       | Informativa sulla privacy                                                       |
| ----------------------------------- | ----------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------- |
| Firebase Crashlytics (Google)       | Segnalazione di crash (solo app Android)                                                                    | [policies.google.com/privacy](https://policies.google.com/privacy)              |
| Firebase Analytics (Google)         | Analisi anonima dell'utilizzo (solo app Android)                                                            | [policies.google.com/privacy](https://policies.google.com/privacy)              |
| OpenRouter                          | Generazione di risposte IA e controllo di sicurezza dei contenuti                                           | [openrouter.ai/privacy](https://openrouter.ai/privacy)                          |
| Azure OpenAI (Microsoft)            | Embedding testuali per la ricerca dei passi biblici                                                         | [privacy.microsoft.com](https://privacy.microsoft.com)                          |
| OpenAI                              | Controllo di sicurezza dei contenuti di riserva (solo quando il controllo principale non è disponibile)     | [openai.com/enterprise-privacy](https://openai.com/enterprise-privacy/)         |
| Azure AI Content Safety (Microsoft) | Controllo di sicurezza dei contenuti di riserva (solo quando i controlli precedenti non sono disponibili)   | [privacy.microsoft.com](https://privacy.microsoft.com)                          |
| SMTP2GO                             | Notifiche e-mail all'operatore su feedback e messaggi di contatto; non contengono il contenuto dei messaggi | [smtp2go.com/privacy](https://www.smtp2go.com/privacy/)                         |
| Disciples Today                     | Ricerca di chiese: trova le chiese vicino al luogo che digiti                                               | [disciplestoday.org/privacy-policy](https://disciplestoday.org/privacy-policy/) |

## Lettura ad alta voce

Il pulsante Ascolta legge le risposte ad alta voce con la sintesi vocale integrata nel tuo browser. Per impostazione predefinita usa solo le voci offline installate sul tuo dispositivo, quindi il testo della risposta non lascia il dispositivo per questa funzione.

Alcuni browser offrono solo voci online per la tua lingua. Usiamo una voce online solo se scegli "Consenti voci online". In tal caso il tuo browser invia il testo della risposta letta al servizio vocale del produttore del browser (ad esempio Google, Microsoft o Apple), che lo tratta secondo i propri termini; noi non lo riceviamo né lo conserviamo. La tua scelta è salvata solo sul tuo dispositivo e puoi revocarla in qualsiasi momento con l'interruttore "Consenti voci online" nel menu, che interrompe anche la lettura in corso.

Contiamo l'uso della lettura ad alta voce in forma anonima, per lingua, famiglia di browser e famiglia di sistema operativo (ad esempio «Firefox su Linux»), per capire dove la funzione va e dove no. Questi conteggi non contengono testo, nomi di voci, stringhe user-agent, indirizzi IP o identificatori.

## Conservazione dei dati

- **Messaggi della chat**: non conservati sui nostri server, salvo i messaggi bloccati dal nostro sistema di sicurezza (vedi sotto). I messaggi che scegli di valutare inviando un feedback sono conservati come descritto alla voce «Feedback».
- **Messaggi bloccati dal nostro sistema di sicurezza**: quando il nostro
  sistema di sicurezza blocca un messaggio, può essere conservato un record
  minimo dal punto di vista della privacy per un breve periodo (fino a 30
  giorni) per aiutarci a migliorare il filtro. Il record contiene il testo
  del messaggio (con lunghezza massima), quale stadio di sicurezza lo ha
  bloccato e un hash unidirezionale dell'identificatore di sessione. Non
  memorizziamo il tuo indirizzo IP, il tuo account né alcuna stringa
  user-agent con questi record, e non vengono utilizzati per scopi diversi
  dalla messa a punto del filtro di sicurezza.
- **Statistiche anonime sulla qualità della ricerca**: per migliorare il
  modo in cui troviamo i passi biblici pertinenti, possiamo conservare
  record anonimi fino a 90 giorni quando una ricerca restituisce risultati
  deboli o nessun risultato. Un record contiene solo informazioni derivate:
  gli argomenti rilevati, la lingua e la traduzione biblica, i punteggi di
  pertinenza, i riferimenti ai versetti e un hash unidirezionale
  dell'identificatore di sessione. Non contiene mai il testo del tuo
  messaggio né della risposta, e non memorizziamo il tuo indirizzo IP, il
  tuo account né alcuna stringa user-agent con esso. Questi record sono
  utilizzati solo per migliorare la qualità della ricerca.
- **Feedback**: il tuo messaggio, la risposta dell'IA e il tuo commento sono conservati per 30 giorni e poi eliminati. Il resto del record di feedback (valutazione, motivo, identificativo del messaggio, modello, tempo di risposta, riferimenti ai versetti e un hash unidirezionale dell'identificativo di sessione) è conservato per 90 giorni e poi eliminato. Le e-mail di notifica che riceviamo non contengono il testo dei messaggi.
- **Messaggi del modulo di contatto**: l'oggetto, il messaggio, l'indirizzo e-mail che hai indicato e un hash unidirezionale dell'identificativo di sessione sono conservati per 90 giorni e poi eliminati. Sono usati solo per risponderti. Le segnalazioni di bug dall'app mobile sono conservate per lo stesso periodo.
- **Indirizzi IP**: non conserviamo il tuo indirizzo IP insieme a feedback, messaggi del modulo di contatto o segnalazioni di bug.
- **Segnalazioni di crash e analisi**: conservati da Google fino a 14 mesi secondo la loro policy standard. Solo per l'app Android.
- **Cronologia locale delle conversazioni**: archiviata sul tuo dispositivo fino a quando non la elimini tramite l'app o disinstalli l'app.

## I tuoi diritti (GDPR)

Se ti trovi nello Spazio Economico Europeo, hai il diritto di:

- Accedere ai dati personali che deteniamo su di te.
- Richiedere la cancellazione dei tuoi dati.
- Opporti al trattamento dei tuoi dati.

Non ti chiediamo un account, quindi la maggior parte delle richieste può essere soddisfatta cancellando la cronologia locale delle conversazioni nell'app. I dati del feedback e dei messaggi inviati tramite il modulo di contatto possono essere individuati ed eliminati su richiesta: inviaci l'identificativo del messaggio o la data e l'ora approssimative dell'invio (feedback) o l'indirizzo e-mail che hai usato (modulo di contatto o segnalazione di bug) all'indirizzo indicato sotto. I record dei messaggi bloccati dal nostro sistema di sicurezza sono conservati senza indirizzo IP, account o dati del dispositivo e vengono eliminati automaticamente entro 30 giorni; poiché non sono collegati alla tua identità, di solito non possiamo sapere quale record ti appartiene, ma puoi contattarci al riguardo all'indirizzo indicato sotto. Per i dati di crash/analisi detenuti da Google, consulta i controlli sulla privacy di Google su [myaccount.google.com](https://myaccount.google.com). Per i dati trattati dai nostri fornitori di IA, consulta le informative sulla privacy di OpenRouter, Microsoft e OpenAI linkate sopra.

Per qualsiasi domanda sulla privacy, contattaci a: **<privacy@voxquieta.org>**

## Modifiche a questa policy

Pubblicheremo eventuali modifiche sostanziali in questa pagina e aggiorneremo la data di "Ultimo aggiornamento". L'uso continuato dell'app dopo le modifiche costituisce accettazione della policy aggiornata.
