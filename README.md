# ![MagiCP · Magistri Competitive Programming](docs/images/magicp/banner.png)

<p align="center">
  <a href="#prova-la-demo"><strong>Prova la demo</strong></a> ·
  <a href="#organizza-un-torneo">Organizza un torneo</a> ·
  <a href="docs/MagiCP.md">Guida a MagiCP</a> ·
  <a href="docs/MagiCP.md#installazione-su-linux">Installazione</a> ·
  <a href="#il-progetto-cms">CMS originale</a>
</p>

**MagiCP** è il portale di programmazione competitiva della Magistri. Con un solo account puoi
partecipare a gare individuali o a squadre, seguire la classifica in diretta e tornare sui
problemi dopo la gara per migliorare le tue soluzioni.

Questo repository, **cms-enchanted**, è un fork di [Contest Management System (CMS)](https://github.com/cms-dev/cms).
MagiCP estende l’interfaccia di gara di CMS con un calendario condiviso, un archivio, un’area
di allenamento e i profili dei partecipanti.

![Home di MagiCP con la prossima gara, il conto alla rovescia e il podio in diretta della Speed Round](docs/images/magicp/gare.png)

## Dalla gara al training

**Iscriviti.** Apri **Gare**, scegli un torneo con le iscrizioni aperte e invia la richiesta.
Se giochi in squadra, invita i tuoi amici o cerca i compagni per nome utente. Ognuno conferma
da **Notifiche**. L’iscrizione resta in attesa finché un amministratore approva il singolo
partecipante o la squadra al completo.

**Dividetevi i problemi.** In squadra ciascuno invia le soluzioni dal proprio account.
Per ogni problema conta il miglior risultato del gruppo. Se su *Regali* e *Slitta* ottieni
100 e 40 punti e la tua compagna ne ottiene 60 e 90, la squadra totalizza **100 + 90 = 190 punti**.

<details>
<summary><strong>Guarda la classifica di MagiCP Natale 2026</strong></summary>

![Classifica di Natale con i punti sui cinque problemi, la posizione di neonbyte e i premi dei partecipanti](docs/images/magicp/classifica.png)

La medaglia accanto alla posizione è quella della gara. I piccoli badge sotto al nome
contano i premi ottenuti in tutte le gare. Qui **neonbyte** arriva secondo con 470 punti
e conquista uno dei due ori.

</details>

**Riprova dopo la gara.** Nella gara di Natale, neonbyte ha ottenuto **80/100** su *Albero*.
Quando l’organizzatore pubblica il problema nel **Training**, neonbyte può riprovarlo senza
limiti. Con una soluzione da 100/100 e una difficoltà di 9 su 10 guadagna **900 punti training**.
Il risultato di gara resta 80/100.

<details>
<summary><strong>Esplora i cinque problemi di Natale nel training</strong></summary>

![Ricerca di Natale nel training con difficoltà, tag, numero di risolutori e punti per esercizio](docs/images/magicp/training.png)

Filtra per difficoltà, argomento o stato di risoluzione. La difficoltà si aggiorna in base
a quanti utenti risolvono il problema. Per il punteggio conta la tua soluzione migliore.

</details>

## Profilo, medaglie e amici

Dal nome di un partecipante in classifica puoi aprire il suo profilo pubblico. Trovi il
medagliere, i piazzamenti, i punti e il calendario degli invii degli ultimi 365 giorni.
Per salire di **rank** contano i punti delle gare concluse e pubblicate. La classifica
**Generale** somma anche quelli del training.

![Profilo di neonbyte con progressi verso il grado Esperto e medagliere con un oro, un argento, un bronzo e una menzione](docs/images/magicp/profilo.png)

<details>
<summary><strong>Guarda la pagina Amici e le richieste in arrivo</strong></summary>

![Pagina Amici con ricerca per nome utente, due richieste in attesa e quattro amicizie confermate](docs/images/magicp/amici.png)

In **Amici** puoi inviare una richiesta, rispondere a quelle ricevute e aprire i profili
dei tuoi amici. Alla prossima gara a squadre potrai invitarli direttamente dalla lista.

</details>

*Le schermate provengono dalla demo locale. Account e risultati sono fittizi. Per gli esempi
abbiamo aggiunto medaglie e amicizie ai dati iniziali.*

## Organizza un torneo

![Sei copertine in pixel art per Pasqua, Estate, Autunno, Carnevale, Capodanno e tornei a squadre](docs/images/magicp/copertine.png)

1. **Crea l’evento** da **Gare → Crea torneo**. Scegli orari, formato e modalità di iscrizione.
   Da **Modifica banner** puoi scegliere fra [dodici copertine](docs/MagiCP.md#banner-delle-gare) o caricare un’immagine.
2. **Prepara la prova** nel pannello di amministrazione CMS. Aggiungi i problemi, configura i test
   e attiva un dataset per ciascun problema.
3. **Conferma gli iscritti** con **Accetta** nella scheda della gara. Per le squadre attendi
   che tutti gli invitati abbiano confermato.
4. **Assegna le medaglie** dalla classifica finale. Imposta le quantità o scegli il premio riga
   per riga. Controlla l’anteprima e premi **Pubblica medaglie**. Il premio di una squadra
   compare sul profilo di ogni componente.
5. **Pubblica nel training** gli esercizi che vuoi rendere disponibili per l’allenamento.
   MagiCP ne crea una copia indipendente e conserva gli invii e i risultati originali.

> **Come si risolvono i pari merito?** A parità di punti nella singola gara, l’ordine è
> oro, argento, bronzo, menzione e nessun premio. Se tre persone sono terze a pari punti
> e assegni un argento e due bronzi, ottengono rispettivamente il **3°, 4° e 4° posto**.

## Prova la demo

Servono Git, Docker Desktop in modalità Linux, Docker Compose e PowerShell 7.
Se hai già clonato il progetto, esegui gli ultimi due comandi dalla radice del repository.
Su Windows gli script Linux devono mantenere i terminatori di riga LF.

```powershell
git -c core.autocrlf=false clone https://github.com/Magistri-Competitive-Programming/cms-enchanted.git
Set-Location cms-enchanted
docker build -t magicp-cms:local .
pwsh -File docker/magicp/preview.ps1 -CmsImage magicp-cms:local
```

Apri [MagiCP in locale](http://127.0.0.1:8898/). Troverai 42 account, 6 gare e 12 problemi
di allenamento. La password per entrambi gli account qui sotto è `MagiCP-Test-2026`, solo per la demo.

| Account | Ruolo | Da provare |
| --- | --- | --- |
| `neonbyte` | Partecipante | Apri **Classifiche → Singole gare** e seleziona *MagiCP Natale 2026*. |
| `PixelPanda` | Amministratore del portale | Apri la classifica finale e prova **Assegna medaglie**. |

La demo mostra i testi dei problemi e risultati simulati. Per valutare nuovi programmi servono anche
i worker, Isolate e i servizi CMS di valutazione e punteggio. Per fermare la demo
conservando i dati, esegui `pwsh -File docker/magicp/preview.ps1 -Stop`.

## Installa MagiCP

Il portale si avvia con `cmsContestWebServer -c ALL` e usa lo stesso database PostgreSQL
del giudice. Gli utenti elencati in `portal_admins` gestiscono il portale.
L’accesso al pannello amministrativo CMS richiede credenziali separate.

- [Installazione su Linux](docs/MagiCP.md#installazione-su-linux) e [configurazione del portale](docs/MagiCP.md#configurazione-del-portale)
- [Avvio e gestione delle gare](docs/MagiCP.md#avvio-e-gestione-delle-gare) e [regole delle classifiche](docs/MagiCP.md#classifiche-e-rank)
- [Build dell’immagine Docker](.github/workflows/magicp.yml) e [pubblicazione su Coolify](docs/MagiCP.md#pubblicazione-su-coolify-senza-webhook)

## Il progetto CMS

[**Contest Management System**](https://github.com/cms-dev/cms) è il sistema distribuito
sviluppato per le Olimpiadi Internazionali di Informatica del 2012 in Italia. MagiCP usa
CMS per gestire problemi e invii, compilare ed eseguire le soluzioni sui test e calcolare
i punteggi. Grazie agli [autori e collaboratori di CMS](AUTHORS.txt) per il loro lavoro.

[Sito ufficiale di CMS](https://cms-dev.github.io/) ·
[Documentazione](https://cms.readthedocs.org/) ·
[Community Telegram](https://t.me/contestms) ·
[Segnalazioni per CMS](https://github.com/cms-dev/cms/issues)

Per segnalare una vulnerabilità, usa il canale privato nella scheda **Security** del
repository interessato. Evita di pubblicare i dettagli in una issue.

Il codice è distribuito con [licenza GNU Affero General Public License, versione 3 o successiva](LICENSE.txt).
Il carattere Manrope è incluso con [licenza SIL Open Font License](cms/server/static/manrope-LICENSE.txt).
