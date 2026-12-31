# MagiCP su CMS

Il portale è la pagina iniziale del **ContestWebServer in modalità multigara**.
Usa lo stesso database PostgreSQL del giudice. Le gare nuove e quelle passate
compaiono automaticamente quando hanno un gruppo principale. Per mantenere lo
storico, conserva gare, account, partecipazioni, invii, dataset e risultati
originali nello stesso database.

## Pubblicazione su Coolify senza webhook

Ogni push su `main` avvia [MagiCP image](../.github/workflows/magicp.yml).
GitHub compila per Linux amd64, verifica gli script e prova il portale con
PostgreSQL 15 temporaneo. Solo dopo i test pubblica l'immagine su GHCR
con il commit completo come tag. Il tag `latest` segue l'ultimo commit di
`main` se la sua build ha avuto successo. GitHub non contatta il server locale.

### Prima configurazione

1. Controlla **GitHub → Actions → MagiCP image**. Se il fork ha le Actions
   disattivate, abilita i workflow e avvia **Run workflow** su `main`.
   Consenti la scrittura dei pacchetti al workflow nell'organizzazione.
2. Dopo la prima build, apri **Packages → cms-enchanted → Package settings**.
   Per il download anonimo rendi pubblico il pacchetto se intendi distribuirlo.
   Per mantenerlo privato, sul server che esegue il pull usa `docker login ghcr.io`
   con un account autorizzato e un token classico con `read:packages`.
   Evita di salvare il token in Compose o nel repository.
3. Esegui un backup di PostgreSQL con gli oggetti binari e conserva il Compose
   e l'immagine precedente. In **Coolify → MagiCP CMS → Edit Compose File**
   sostituisci solo `image` e `pull_policy` sotto `services.cms`.
   Mantieni il comando di avvio, configurazione, porte, permessi del giudice,
   volumi e servizio PostgreSQL esistenti. Il frammento seguente è parziale.

   ```yaml
   services:
     cms:
       image: ghcr.io/magistri-competitive-programming/cms-enchanted:latest
       pull_policy: always
   ```

4. Salva e usa **Pull and Deploy**. Controlla lo stato del servizio e
   `/magicp/portal/catalog`. La directory `/home/cmsuser/portal` deve provenire
   dall'immagine. Non montare volumi su quel percorso. Al primo avvio
   multigara il CMS aggiunge la tabella delle copertine.

### Aggiornamenti successivi

Attendi il segno verde di **MagiCP image** sul commit desiderato, poi premi
**Pull and Deploy**. Per tornare a una versione precedente pubblicata sostituisci
`latest` con lo SHA completo e ripeti il deploy. Per la versione precedente
alla prima pubblicazione ripristina il riferimento locale e `pull_policy: never`.
Il cambio di immagine lascia intatto il database e non annulla migrazioni.

## Timer e classifica a schermo intero

Da **Gare**, scegli **Timer e classifica** accanto alla gara o nella sua scheda.
La vista è pubblica. Il timer segue gli orari del gruppo principale e passa
automaticamente dall'attesa al tempo rimanente. Negli ultimi cinque minuti
diventa rosso. Tre bip precedono il segnale di fine gara.

Il podio e le due posizioni successive si aggiornano ogni cinque secondi
durante la gara, rispettando la visibilità e i pari merito della classifica.
Con **Sfondo** puoi scegliere fra MagiCP, Befana, Pasqua, Estate e Natale.
Copia l'indirizzo dopo la scelta per condividere anche il tema, ad esempio
`#/diretta/12/befana` per la gara 12. Chi apre il link può attivare
l'audio e lo schermo intero con i pulsanti in alto a destra.

## Banner delle gare

Con un account in `portal_admins`, apri **Gare → dettaglio gara → Modifica banner**.
Puoi selezionare una delle dodici illustrazioni, ripristinare la scelta automatica
o caricare un PNG, JPEG o WebP statico fino a 2 MiB. Dopo **Salva banner**
la copertina è pubblica anche in archivio. Il CMS conserva la scelta o il
WebP ottimizzato nel database e non modifica i risultati della gara.

## Prova locale con Docker

Servono Docker Desktop in modalità Linux, Docker Compose e PowerShell 7.
Se hai già l'immagine locale `cms-local:f9aa7d45`, dalla radice di questo
repository esegui

```powershell
pwsh -File docker/magicp/preview.ps1
```

Altrimenti compila prima l'immagine del progetto e specificane il nome.
Su Windows usa un checkout con terminatori di riga LF per gli script Linux.

```powershell
docker build -t magicp-cms:local .
pwsh -File docker/magicp/preview.ps1 -CmsImage magicp-cms:local
```

Apri [la demo locale](http://127.0.0.1:8898/). La demo contiene **dati inventati**,
42 account, sei gare e dodici problemi di allenamento. Entra con
`PixelPanda` e `MagiCP-Test-2026` per provare le funzioni del responsabile del
training. Per vedere i permessi di un partecipante usa `neonbyte` con la stessa
password. Nelle nuove demo, apri **Training → Acqua → Invii → dettagli** per
provare il riepilogo di quattro subtask con cinque test ciascuno.
Mantieni la demo sul computer locale.

| Opzione di `preview.ps1` | Effetto |
|---|---|
| `-Port 8897` | Sceglie una porta diversa all'avvio. |
| `-Restart` | Riavvia il server web dopo una modifica al codice. |
| `-Stop` | Arresta i servizi conservando i dati della demo. |
| `-Smoke -Port 8897` | Verifica via HTTP calendario, archivio e training in una demo temporanea su una porta libera. |

Ogni porta identifica un progetto Compose separato. Per fermare o riavviare
la stessa demo indica la porta scelta al primo avvio. Il database persiste
nel volume Docker e la gara in diretta termina tre ore dopo il primo avvio.

L'anteprima mostra testi in PDF e risultati simulati. Per valutare nuovi
programmi servono anche worker, Isolate e servizi di valutazione e punteggio.
Lo script [seed.py](../docker/magicp/seed.py) accetta soltanto un database
chiamato `previewfortesting`. L'opzione `--extend` serve per la precedente
demo a cinque gare e ne controlla utenti e problemi prima di aggiungere dati.

## Installazione su Linux

1. Prepara Linux, PostgreSQL, Python 3.11 o successivo, Isolate con cgroup v2 e
   i compilatori ammessi. Segui [Installazione di CMS](Installation.rst) per
   i pacchetti e l'utente di sistema. Per creare il ruolo PostgreSQL e il
   database consulta [Avvio di CMS](Running%20CMS.rst).
2. Dalla radice di **questo fork**, come utente di servizio, installa CMS e
   attiva il relativo ambiente. Scegli una cartella diversa dai sorgenti.

```bash
python3 install.py --dir="$HOME/cms" cms
source "$HOME/cms/bin/activate"
export CMS_CONFIG="$HOME/cms/etc/cms.toml"
```

3. In `cms.toml` imposta `[database].url`, gli indirizzi in `[services]` e una
   chiave privata per `[web_server].secret_key`. Usa su tutti i nodi la stessa
   configurazione e la stessa versione di CMS. Puoi generare la chiave con

```bash
python -c 'from cmscommon.crypto import get_hex_random_key; print(get_hex_random_key())'
```

4. Per un **database vuoto** inizializza lo schema e crea gli account di
   gestione. Gli ultimi due comandi stampano password generate. Custodiscile
   e cambiale al primo accesso.

```bash
cmsInitDB
cmsAddAdmin gestione
cmsAddUser --bcrypt Nome Cognome responsabile
```

`gestione` accede al pannello amministrativo CMS. `responsabile` è un utente
del portale che può ricevere il badge **ADMIN** e pubblicare gli allenamenti
se lo aggiungi a `portal_admins`. Sostituisci i nomi di esempio con quelli
effettivi. Gli account in `portal_admins` sono riservati e vanno creati
dall'organizzatore.

### Aggiornamento di un impianto esistente

Prima dell'aggiornamento ferma i servizi, esegui un backup completo PostgreSQL
comprensivo dei large object e prova il ripristino su una copia. Conserva
anche la configurazione. Il solo export delle gare può tralasciare gli avatar,
i profili pubblici, i collegamenti tra problemi e i tag.

Per una precedente installazione di **cms-enchanted con lo stesso schema CMS**
che manca solo delle tabelle MagiCP, installa il codice aggiornato nell'ambiente
esistente. Verifica che `CMS_CONFIG` punti alla configurazione giusta.
Il server web multigara crea le tabelle accessorie mancanti all'avvio.
Se il ruolo in uso non può creare tabelle, esegui prima il seguente comando
con un ruolo autorizzato e assegna al ruolo di servizio i permessi di lettura
e scrittura. Le tabelle esistenti vengono lasciate intatte.

```bash
python - <<'PY'
from cms.db import engine
from cms.db.user import user_avatars, user_profiles, training_problems, training_tags

with engine.begin() as conn:
    for table in (user_avatars, user_profiles, training_problems, training_tags):
        table.create(bind=conn, checkfirst=True)
PY
```

Se parti da CMS 1.5, valuta sulla copia la
[migrazione completa da 1.5](../cmscontrib/updaters/update_from_1.5.sql), che
include le quattro tabelle. Usala solo sullo schema di partenza previsto. Per
altre versioni segui le istruzioni della sezione *Updating CMS* in
[Installation.rst](Installation.rst). Verifica risultati e file prima di
mettere in servizio la nuova istanza. Con la nuova firma dei cookie gli
utenti dovranno rieffettuare l'accesso.

## Configurazione del portale

Aggiorna le voci nella sezione esistente di `cms.toml`. Il seguente esempio
mostra il punteggio dei soli test pubblici durante la gara e quello completo
dopo la chiusura dell'ultimo gruppo.

```toml
[contest_web_server]
listen_address = ["127.0.0.1"]
listen_port = [8888]
portal_registration = true
portal_admins = ["responsabile"]
ranking_mode = "public"
public_archive = true
archive_official_scores = true
```

| Impostazione | Effetto |
|---|---|
| `portal_cookie_duration` | Durata in secondi dell’accesso a MagiCP. Il valore predefinito è 604800 (7 giorni dal login). Le singole gare e il pannello admin mantengono le proprie durate. |
| `portal_registration` | Consente la creazione di nuovi account dalla homepage. Ogni gara gestisce le proprie iscrizioni con `allow_registration`. |
| `portal_admins` | Nomi utente esatti dei responsabili fidati che possono iscrivere partecipanti, pubblicare esercizi e gestire i tag. Il ruolo non assegna permessi nel pannello amministrativo CMS. |
| `ranking_mode` | `public` usa i test pubblici, `official` include anche i test privati fin dalla diretta, `disabled` nasconde le classifiche delle gare in diretta e in archivio. |
| `public_archive` | Rende consultabili dopo la chiusura i titoli dei problemi e le classifiche abilitate. Il calendario mantiene visibili anche le gare senza classifica. |
| `archive_official_scores` | Con archivio pubblico e classifiche abilitate, mostra i punteggi completi alla fine di tutti i gruppi, inclusi ritardi e tempi aggiuntivi. |

**Visibilità dei dati.** La classifica in diretta è consultabile anche da chi
non ha effettuato l'accesso. Mostra nomi utente, avatar e punti. Le colonne
dei problemi usano lettere fino alla chiusura. Le partecipazioni nascoste
sono escluse. Se la gara deve essere privata, imposta `ranking_mode = "disabled"`
e `public_archive = false` e limita l'accesso all'istanza. Le opzioni sono
globali per il server. Controlla anche `allow_registration` nelle singole
gare per impedire nuove iscrizioni dalla pagina nativa di CMS.

I valori del [file di esempio](../config/cms.sample.toml) attivano la
registrazione e l'archivio. I vecchi file di configurazione che omettono le
nuove opzioni mantengono disattivate entrambe le funzioni.

## Avvio e gestione delle gare

Avvia `cmsLogService` e, in un secondo terminale con lo stesso ambiente e
configurazione, `cmsResourceService -a ALL`. Per avviare soltanto il portale
quando gli altri servizi sono già in esecuzione usa `cmsContestWebServer -c ALL`.
Un identificativo numerico apre direttamente la singola gara.

- Il [portale](http://127.0.0.1:8888/) elenca le gare del database.
  Il [pannello CMS](http://127.0.0.1:8889/) gestisce problemi, gruppi,
  orari, iscrizioni e valutazioni. Queste sono le porte predefinite.
- In produzione esponi il portale attraverso HTTPS e mantieni il pannello
  amministrativo ad accesso limitato. Imposta `num_proxies_used` sul numero
  effettivo di proxy e configura l'inoltro del protocollo e dell'IP. Per gli
  avatar consenti richieste multipart con un'immagine fino a 2 MiB più i
  dati del modulo.
- Crea la gara in CMS, imposta il gruppo principale con data, ora e fuso
  orario, assegna i problemi e scegli un dataset attivo per ognuno. Verifica
  che i test pubblici attribuiscano i punti previsti per la diretta. Con
  `ranking_mode = "public"` e soli test privati si possono vedere tutti zeri.
- Con **Gare → Crea torneo** puoi anche creare la gara dal portale.
  Configura problemi e dataset dal pannello CMS. In **Formato e iscrizioni**
  puoi aprire o chiudere le richieste e scegliere il formato prima della prima iscrizione.
  L'admin conferma con **Accetta** nella scheda della gara. Fino a quel momento
  la richiesta resta in attesa e non dà accesso alla prova.
- Nei tornei a squadre il capitano invita gli altri componenti per username
  o tramite gli amici. Ogni invitato conferma dalla campanella **Notifiche**.
  L'admin può accettare il team quando tutti hanno confermato. Ciascuno usa
  il proprio account e per ogni problema vale il miglior punteggio fra i membri.
- Dalla classifica finale pubblicata scegli **Assegna medaglie**. Imposta
  le quantità, premi **Applica quantità** e controlla i pari merito. Puoi cambiare
  ogni riga o scegliere **Nessuna**. **Pubblica medaglie** aggiorna la classifica
  e il medagliere di ogni premiato, inclusi tutti i membri delle squadre.
  A parità di punti, la classifica della singola gara ordina oro, argento,
  bronzo, menzione e nessun premio. A parità di premio resta il pari merito.
  Puoi vedere in anteprima i piazzamenti mentre scegli le medaglie.
- Per una gara individuale a inviti lascia disattivato `allow_registration`. Accedi al
  portale con un account fidato indicato in `portal_admins`, apri la gara
  e scegli **Aggiungi partecipante**. Inserisci il nome utente di un
  account CMS esistente. Se hai configurato
  squadre, seleziona quella del partecipante. L'iscrizione manuale assegna
  l'utente al gruppo principale e resta disponibile fino alla fine di quel
  gruppo, anche a gara iniziata. Non puoi iscrivere due volte la stessa
  persona né usare questa funzione per il training.
- Prima della gara, prova con un account ordinario la lettura del PDF, un
  invio corretto e uno errato. Conferma la valutazione nei worker e il
  punteggio nella classifica. La pagina attiva controlla gli aggiornamenti
  ogni cinque secondi. Dopo l'ultimo tempo supplementare verifica il risultato
  anche da una finestra anonima.

## Profilo pubblico

La gemma in basso a destra sull’avatar nella barra di navigazione indica
il rank dell’account. Apri **Impostazioni → Cambia banner** per scegliere una
delle dodici illustrazioni di MagiCP o caricare un PNG, JPEG o WebP statico
fino a 2 MiB. Il banner è visibile sul profilo pubblico. Puoi ripristinare
il panorama originale dallo stesso menu. Il server multigara crea la tabella
`user_banners` al primo avvio dopo l’aggiornamento.

Da **Impostazioni → Cambia username** inserisci il nuovo nome e conferma
con la password attuale. Puoi usare da 1 a 50 lettere ASCII, cifre, trattini
e underscore. I nomi precedenti restano riservati allo stesso account anche
con maiuscole diverse. Per accedere usa il nuovo nome, rispettando le
maiuscole. Aggiorna i link al profilo e rientra dal portale nelle gare
già aperte. Iscrizioni, invii, punti, rank e dati del profilo restano invariati.

Se cambi il nome di un amministratore dal portale, mantieni in `portal_admins`
il nome configurato al momento del cambio. Il portale lo associa all'ID dello
stesso account. Rimuovi la voce per revocare il ruolo. Il login del pannello
amministrativo CMS resta separato.

In `#/profilo` puoi modificare la bio (fino a 500 caratteri) e indicare i
nomi utente su GitHub, Instagram, Olinfo, YouTube, Codeforces e Discord.
Inserisci solo il nome utente, con o senza `@`, e svuota il campo per
rimuoverlo. Sono dati pubblici dichiarati dall'utente, senza verifica
della titolarità o accesso agli account esterni.

Il profilo `#/profilo/<username>` mostra avatar, bio, riferimenti social,
statistiche di training e risultati delle gare concluse e pubblicate.
Nome, cognome ed email restano privati. Il calendario conta gli invii
ufficiali degli ultimi 365 giorni per giorno UTC. Sono esclusi gli invii
di gare ancora in corso, partecipazioni nascoste e problemi di training
ritirati. I punti e le posizioni seguono le stesse regole delle classifiche.

## Classifiche e rank

In **Classifiche** puoi confrontare quattro viste. Ogni account ha un
unico rank, calcolato sommando i punti ottenuti in tutte le gare concluse
e pubblicate a cui ha partecipato. I punti del training influiscono solo
sul punteggio e sulla posizione nel training e nella generale.

| Vista | Quali punti contano |
|---|---|
| Generale | Somma dei punti training e dei punti gare pubblicati. |
| Punti training | Miglior risultato di ogni esercizio, pesato per la difficoltà. |
| Punti gare | Totale cumulativo dei punti gara e numero di gare disputate. |
| Singole gare | Classifica di un evento in diretta o concluso, con il dettaglio per problema. |

Una gara entra nel totale soltanto dopo la fine di tutti i gruppi, inclusi
ritardi e tempi supplementari. Se la riapri, i punti spariscono dal totale
fino alla nuova chiusura. Ogni gara contribuisce con il punteggio mostrato
in archivio, già arrotondato secondo la sua configurazione CMS. Una
partecipazione visibile a zero punti conta nel numero di gare. Le assenze
e le partecipazioni nascoste restano escluse. A parità di punti si condivide
la posizione, quindi dopo due primi classificati viene il terzo.

Con `public_archive = false` o `ranking_mode = "disabled"` la vista
**Punti gare** è vuota e la classifica generale comprende soltanto il training.

| Rank dell'account | Punti gara necessari |
|---|---:|
| Novizio | 0 |
| Apprendista | 400 |
| Esperto | 1.500 |
| Maestro | 3.500 |
| Arcimago | 7.000 |
| Leggenda | 12.000 |

## Iscrizione automatica e pubblicazione nel training

La prima pubblicazione crea il contest di training e iscrive gli account CMS
già esistenti. Il portale iscrive i nuovi utenti alla registrazione. A ogni
avvio e ogni cinque minuti il server in modalità multi-contest recupera le
iscrizioni mancanti, ad esempio dopo un’importazione. Chi non ha ancora
inviato soluzioni compare con zero punti. Le partecipazioni nascoste nel
training restano escluse dalla classifica e dal calcolo della difficoltà.
L’iscrizione alle gare rimane separata.

Per fornire un testo leggibile anche nei browser senza lettore PDF integrato,
aggiungi al problema un allegato UTF-8 chiamato `statement.txt`. Con al massimo
una versione del PDF, la scheda mostra questo testo e mantiene il link al PDF.
Puoi iniziare i titoli con `## ` e indentare le righe degli esempi di quattro
spazi. Il testo viene mostrato senza interpretare HTML.

1. Entra nel portale con un account indicato in `portal_admins`. Apri il
   training oppure seleziona **Pubblica nel training** accanto a un problema
   nell'archivio.
2. Seleziona un problema di una gara conclusa con dataset attivo. La
   pubblicazione crea una copia indipendente nella gara riservata
   `magicp_training`. Lascia questo nome libero. La copia contiene testi,
   allegati, dataset, test e programmi di supporto. Gli invii di gara e la
   classifica originale rimangono nella gara di provenienza.
3. Verifica il testo e prova una soluzione dalla pagina **Training**. I
   tentativi di allenamento sono illimitati. Se riapri la gara originale,
   il problema resta sospeso fino alla nuova chiusura. Lo stesso problema
   può essere pubblicato una sola volta.

Per ogni esercizio conta il miglior punteggio ottenuto sul dataset attivo.
La difficoltà da 1 a 10 dipende dalla quota di utenti che lo risolvono
sul totale degli utenti visibili, compresi quelli senza invii. Per stabilizzare
la stima si aggiungono quattro partecipanti virtuali, due dei quali risolvono
il problema. Ogni esercizio vale fino a 100 punti per
livello di difficoltà e il credito parziale è proporzionale. Con nuovi
risultati cambiano quindi anche i punti del training e della classifica generale.
La pagina **Rank e badge** spiega i traguardi. Dal livello Esperto
(1.500 punti gara) si possono aggiungere e rimuovere tag. Gli amministratori
del portale hanno sempre questa facoltà.

## Grafica del portale

Le illustrazioni sono state generate con lo strumento integrato ImageGen e
salvate in WebP. Queste sono le indicazioni grafiche dei prompt in sintesi.

- [Homepage](../cms/server/contest/static/magicp/hero.webp) — Panorama in
  pixel art in formato 3:1. Un mago con il portatile, un castello illuminato
  sul lago, montagne e cielo stellato nei toni del viola. Spazio scuro a
  sinistra per il titolo. Le animazioni sono in `sky.js`.
- [Copertine](../cms/server/contest/static/magicp/covers.webp) — Sei paesaggi
  quadrati in pixel art in una griglia di tre colonne e due righe, con
  ambientazioni stagionali diverse e senza testo.
- [Avatar](../cms/server/contest/static/magicp/avatars.webp) — Dodici ritratti
  di personaggi e animali fantastici, centrati su una griglia di quattro
  colonne e tre righe per il ritaglio circolare del profilo.

Il [marchio](../cms/server/static/magicp.svg) riprende il logo di MagiCP.
Il carattere Manrope è incluso con la [licenza OFL](../cms/server/static/manrope-LICENSE.txt).

## Controlli delle classifiche

Con il database di test CMS configurato, esegui la suite del server di gara.
I test JavaScript della classifica generale usano Node.js senza dipendenze aggiuntive.

```bash
python -m pytest cmstestsuite/unit_tests/server/contest
node --test cmstestsuite/unit_tests/server/contest/rankings.test.cjs
```
