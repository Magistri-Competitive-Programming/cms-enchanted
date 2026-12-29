// SPDX-License-Identifier: AGPL-3.0-or-later
function createTraining(options) {
    "use strict";
    const {$, modal, page, closeButton, esc, request, avatar, adminBadge, searchField,
        select, icon, empty, failure, toast, loadCatalog, currentUser} = options;
    const milestones = {
        "Primo AC": ["check", "Risolvi il primo problema al 100%."],
        "Cinquina": ["swords", "Risolvi 5 problemi."],
        "Maratoneta": ["clock", "Risolvi 25 problemi."],
        "Centenario": ["trophy", "Risolvi 100 problemi."],
        "Fuoriclasse": ["medal", "Risolvi un problema di difficoltà 8 o superiore."]
    };
    const number = value => value.toLocaleString("it-IT", {maximumFractionDigits: 12});
    const back = '<a class="link" href="#/training">← Tutti i problemi</a>';
    const ranks = `<a class="link" href="#/rank">${icon("medal")}Rank e badge</a>`;
    const ranking = `<a class="link" href="#/classifiche/training">${icon("trophy")}Classifica training</a>`;
    const tag = text => `<span class="tag">${esc(text)}</span>`;

    function tier(name, compact = false) {
        return `<span class="tier" data-tier="${esc(name)}">
            <svg width="24" height="25" viewBox="0 0 30 32" fill="currentColor" aria-hidden="true">
                <path d="M15 1 28 8v13L15 31 2 21V8Z" opacity=".22"/>
                <path d="m15 4 10 5v10l-10 8L5 19V9Z" fill="none" stroke="currentColor" stroke-width="2"/>
                <path d="m15 7 6 7-6 10-6-10Z"/><path d="M15 7v17l6-10Z" fill="#14142a" opacity=".33"/>
            </svg>${compact ? "" : esc(name)}</span>`;
    }

    function medal(name, compact = false) {
        const [glyph, hint] = milestones[name];
        return `<span class="award" title="${esc(name)} · ${hint}" aria-label="${esc(name)}">${icon(glyph, 16)}${compact ? "" : esc(name)}</span>`;
    }

    function progress(data, row, personal = false) {
        const racePoints = row.contestPoints;
        const next = data.tiers.find(t => t.points > racePoints);
        return `<div class="summary-points">${tier(row.tier)}
            <strong>${number(racePoints)} pt gara</strong></div>
            <div class="breakdown">
                <div>${next ? `<span>Mancano ${number(next.points - racePoints)} punti gara per ${esc(next.name)}</span>
                    <progress aria-label="Verso ${esc(next.name)}" max="${next.points}" value="${racePoints}"></progress>` : "Rank massimo raggiunto"}</div>
                ${personal ? "" : `<div><strong>#${row.rank} · ${row.training !== undefined ? "Generale" : "Training"}</strong><b>${number(row.points)} pt</b></div>`}
                <div><strong>Training · ${number(row.training ?? row.points)} pt</strong>
                    <span>${row.solved} risolti su ${row.attempted} tentati</span></div>
            </div>
            <div class="chips">${row.badges.map(b => medal(b)).join("") || "<p>Risolvi un problema per il primo badge.</p>"}</div>`;
    }

    // Overall points determine placement. Only the server assigns the account tier.
    function combined(data, races) {
        const people = new Map(data.ranking.map(p => [p.username, {
            ...p, training: p.points, competitions: 0, events: 0
        }]));
        for (const race of races.rows) {
            const row = people.get(race.username) || {
                username: race.username, avatar: race.avatar, admin: race.admin,
                training: 0, solved: 0, attempted: 0, badges: []
            };
            row.events = race.events;
            row.medalCounts = race.medalCounts;
            row.competitions = race.total;
            row.contestPoints = race.total;
            row.tier = race.tier;
            people.set(row.username, row);
        }
        const entries = Array.from(people.values());
        for (const row of entries) {
            row.points = Number((row.training + row.competitions).toFixed(Math.min(races.precision, 20)));
        }
        entries.sort((a, b) => b.points - a.points || a.username.localeCompare(b.username, "it"));
        entries.forEach((row, i) => {
            row.rank = i && row.points === entries[i - 1].points ? entries[i - 1].rank : i + 1;
        });
        return entries;
    }

    async function profile(target) {
        try {
            const [data, races] = await Promise.all([request("training"), request("competitions")]);
            if (!target.isConnected || !data.me) return;
            const own = combined(data, races).find(p => p.username === data.me.username);
            const race = races.rows.find(p => p.username === data.me.username);
            target.innerHTML = `<section class="panel practice"><div class="section-title"><h2>I miei punti</h2>${ranks}</div>
                <div class="personal-points">${[
                    ["total", "Generale", own, own?.points],
                    ["training", "Training", data.me, data.me.points],
                    ["competitions", "Gare", race, race?.total]
                ].map(([id, name, row, points]) => `<a href="#/classifiche/${id}">
                    <strong>${name} ${row?.rank ? `· #${row.rank}` : ""}</strong>
                    <b>${number(points || 0)} pt</b></a>`).join("")}</div>
                <h3>Rank dell’account</h3>
                ${progress(data, data.me, true)}<div class="actions-row">${ranking}${back}</div></section>`;
        } catch (error) {
            target.innerHTML = failure(error);
        }
    }

    async function board(id, preview, pageNumber) {
        if (id === "competitions") {
            return request("competitions" + (preview ? "?view=preview&page=" + pageNumber : ""));
        }
        const [data, races] = await Promise.all([
            request("training"), id === "total" ? request("competitions") : null
        ]);
        const ranking = races ? combined(data, races) : data.ranking;
        const count = ranking.length;
        const page = Math.max(1, Math.min(pageNumber, Math.ceil(count / 5)));
        const entries = preview ? ranking.slice((page - 1) * 5, page * 5) : ranking;
        return {id, data, page, count, tasks: [], precision: races?.precision || 0,
            rows: entries.map(row => ({...row, total: row.points, scores: []}))};
    }

    function columns(id) {
        const names = {training: ["Risolti", "Badge"], competitions: ["Gare"],
            total: ["Punti training", "Punti gare", "Badge"]};
        return ["Rank", ...names[id]].map(n => `<th scope="col">${n}</th>`).join("");
    }

    function cells(id, row, score) {
        const rank = `<td>${tier(row.tier)}</td>`;
        if (id === "competitions") return `${rank}<td>${row.events}</td>`;
        const values = id === "total"
            ? `<td>${score(row.training)}</td><td>${score(row.competitions)}</td>`
            : `<td>${row.solved}</td>`;
        return `${rank}${values}<td>${row.badges.map(name => medal(name, true)).join("") || "—"}</td>`;
    }

    function player(data, row) {
        modal.innerHTML = `${closeButton}
            <h2 class="identity" id="modal-title">${avatar(row)}${esc(row.username)}${adminBadge(row)}</h2>
            ${progress(data, row)}${ranks}`;
        modal.showModal();
    }

    function guide(data) {
        return `<div class="actions-row">${back}${ranking}</div>
            <div class="tier-grid">${data.tiers.map(t => `<div class="panel ${t.name === data.me?.tier ? "me" : ""}">
                ${tier(t.name)}<strong>${number(t.points)} pt</strong>
                ${t.name === data.me?.tier ? "<small>Il tuo rank</small>" : ""}
            </div>`).join("")}</div>
            <div class="panel practice">
                <h2>Un solo rank per account</h2>
                <p>Il rank dipende dalla somma dei punti che hai ottenuto in tutte le gare concluse e pubblicate.
                Lo ritrovi nel profilo e nelle classifiche. Con 1.500 punti gara diventi Esperto e puoi gestire i tag.</p>
                <h3>Punti training</h3>
                <p>Vale il tuo invio migliore per ogni problema di training. Ogni livello di difficoltà vale 100 punti.
                Se ottieni 75 su 100 a livello 4, guadagni 300 punti su 400. I punti si arrotondano per difetto.</p>
                <h3>Come cambia la difficoltà</h3>
                <p>Il livello va da 1 a 10. Più alta è la percentuale di utenti che risolvono il problema, più il livello scende.
                Contano tutti gli account visibili, anche senza invii. Per attenuare le variazioni iniziali il calcolo aggiunge quattro partecipanti virtuali, di cui due hanno risolto il problema.</p>
                <p>I punti del training si aggiornano con la difficoltà e concorrono alla classifica generale insieme ai punti gara.
                I badge premiano i problemi risolti in allenamento.</p>
                <h2>Badge</h2>
                ${Object.entries(milestones).map(([name, [, hint]]) =>
                    `<div class="milestone">${medal(name)}<p>${hint}</p>${data.me?.badges.includes(name) ? '<span class="joined">Ottenuto</span>' : ""}</div>`).join("")}
            </div>`;
    }

    function level(task) {
        const n = task.difficulty;
        return `<span class="level ${n < 4 ? "easy" : n > 7 ? "hard" : ""}" title="Difficoltà ${n} su 10">
            <span class="meter" aria-hidden="true">${"<i></i>".repeat(n)}</span>${n}/10</span>`;
    }

    function resultStyle(task) {
        if (task.score === null) return "fresh";
        return task.solved ? "complete" : task.score > 0 ? "partial" : "zero";
    }

    function problemRow(task, signedIn) {
        const status = task.solved ? "Risolto" : task.score === null ? "Da provare" : task.score === 0 ? "Da riprovare" : "Parziale";
        return `<a class="task-row" href="#/training/${encodeURIComponent(task.name)}">
            <div class="task-name"><h3>${esc(task.title)}</h3>
                ${task.source ? `<small>${esc(task.source)}</small>` : ""}
                ${task.tags.length ? `<div class="chips">${task.tags.map(tag).join("")}</div>` : ""}</div>
            <div>${level(task)}</div>
            <span title="Risolto da ${task.solvedCount} su ${task.participantCount} partecipanti">${icon("users", 16)} ${task.solvedCount} / ${task.participantCount}</span>
            <div class="task-value ${resultStyle(task)}"><strong class="points">${signedIn ? `${task.earned} / ` : ""}${task.points} pt</strong>
                ${signedIn ? `<progress value="${task.earned}" max="${task.points}" aria-label="Punti training"></progress>
                    <small>${task.solved ? icon("check", 14) : ""} ${status}</small>` : ""}</div>
            ${icon("next")}
        </a>`;
    }

    function list(target, data) {
        const me = data.me;
        const tags = [...new Set(data.problems.flatMap(p => p.tags))].sort();
        target.innerHTML = `<div class="actions-row">
                ${me ? `<a class="my-tier" href="#/profilo">${tier(me.tier)} · ${number(me.points)} pt training</a>` : ""}
                ${ranking}${ranks}
                ${data.admin ? `<a class="btn" href="#/pubblica">${icon("archive")} Pubblica problemi</a>` : ""}
            </div>
            <div class="filters">
                ${searchField("Cerca problema o gara")}
                ${select("Difficoltà", '<option value="">Difficoltà</option>' +
                    Array.from({length: 10}, (_, i) => `<option value="${i + 1}">Livello ${i + 1}</option>`).join(""), "difficulty")}
                ${select("Tag", '<option value="">Tutti i tag</option>' + tags.map(t => `<option>${esc(t)}</option>`).join(""), "tag")}
                ${me ? select("Stato", '<option value="">Tutti gli stati</option><option value="new">Da provare</option><option value="started">In corso</option><option value="done">Risolti</option>', "status") : ""}
            </div>
            <div id="task-list"></div>`;
        const filter = () => {
            const term = $(".search input", target).value.trim().toLowerCase();
            const level = Number($("#difficulty").value);
            const tag = $("#tag").value;
            const status = $("#status")?.value;
            const matches = data.problems.filter(t =>
                (!level || level === t.difficulty) && (!tag || t.tags.includes(tag)) &&
                (!status || status === (t.solved ? "done" : t.score === null ? "new" : "started")) &&
                `${t.name} ${t.title} ${t.source || ""} ${t.tags.join(" ")}`.toLowerCase().includes(term));
            $("#task-list").innerHTML = matches.length ? `<div class="panel">
                <div class="task-row task-heading"><span>Problemi (${matches.length})</span><span>Difficoltà</span>
                <span>Risolutori / utenti</span><span>${me ? "Punti ottenuti" : "Punti"}</span></div>
                ${matches.map(p => problemRow(p, me)).join("")}</div>
                <p class="caption">La difficoltà dipende da quanti utenti hanno risolto il problema sul totale degli iscritti visibili, inclusi quelli senza invii.</p>` :
                data.problems.length ? empty("Nessuna corrispondenza", "Prova a cambiare i filtri.") :
                empty("Nessun problema pubblicato", "Qui troverai i problemi delle gare concluse scelti per il training.");
        };
        $(".filters", target).oninput = filter;
        filter();
    }

    function detail(target, data, task) {
        if (!task) {
            target.innerHTML = empty("Problema non disponibile", "", back);
            return;
        }
        $("h1", target.parentNode).textContent = task.title;
        document.title = `${task.title} · Training · MagiCP`;
        target.innerHTML = `<div class="actions-row">${back}${ranking}</div>
            <article class="panel practice">
                <div class="section-title"><h2>${esc(task.source || "Training")}</h2>${level(task)}</div>
                <dl>
                    <div><dt>Punti disponibili</dt><dd class="points">${task.points} pt</dd></div>
                    <div><dt>Risolto da</dt><dd>${task.solvedCount} su ${task.participantCount}</dd></div>
                    ${data.me ? `<div class="practice-result ${resultStyle(task)}"><dt>Il tuo risultato</dt>
                        <dd>${task.score === null ? "Da provare" : `${task.earned} pt · ${task.score}/${task.maxScore}`}</dd>
                        <progress value="${task.earned}" max="${task.points}" aria-label="Punti training"></progress></div>` :
                        `<div><dt>Hanno provato</dt><dd>${task.attemptedCount}</dd></div>`}
                </dl>
                ${data.me ? `<button class="btn primary" id="train">Apri problema ${icon("arrow")}</button>` :
                    '<button class="btn primary" data-action="login">Accedi per allenarti</button>'}
            </article>
            <section class="panel practice">
                <h2>Tag</h2><div class="chips" id="tags"></div>
                ${data.canTag ? `<form id="tag-form"><input name="tag" aria-label="Nuovo tag" maxlength="32" required placeholder="Nuovo tag" autocomplete="off">
                    <button class="btn">Aggiungi</button></form>` :
                `<p>Puoi modificare i tag dal rank Esperto. ${ranks}</p>`}
            </section>`;
        if (data.me) {
            $("#train").onclick = async function () {
                this.disabled = true;
                try {
                    const result = await request("train", new URLSearchParams({task: task.name}));
                    if (this.isConnected) location.assign(`./${encodeURIComponent(result.contest)}/tasks/${encodeURIComponent(result.task)}/description`);
                } catch (error) {
                    toast(error.message);
                    this.disabled = false;
                }
            };
        }
        const box = $("#tags");
        const showTags = () => {
            box.innerHTML = task.tags.map(t => data.canTag ?
                `<button class="tag" data-remove="${esc(t)}" aria-label="Rimuovi ${esc(t)}">${esc(t)}${icon("close", 15)}</button>` :
                tag(t)).join("") || "<p>Nessun tag assegnato</p>";
        };
        showTags();
        if (!data.canTag) return;
        const form = $("#tag-form");
        async function edit(action, tag) {
            const controls = target.querySelectorAll("#tag-form button, #tags button, #tag-form input");
            controls.forEach(button => { button.disabled = true; });
            try {
                const result = await request("tags", new URLSearchParams({taskId: task.id, action, tag}));
                task.tags = result.tags;
                showTags();
                if (action === "add") form.reset();
            } catch (error) {
                toast(error.message);
            } finally {
                controls.forEach(button => { button.disabled = false; });
            }
        }
        form.onsubmit = event => {
            event.preventDefault();
            edit("add", form.elements.tag.value);
        };
        box.onclick = event => {
            const remove = event.target.closest("[data-remove]");
            if (remove) edit("remove", remove.dataset.remove);
        };
    }

    function publish(target, data, id) {
        if (!data.admin) {
            target.innerHTML = empty("Accesso riservato agli amministratori", "",
                currentUser() ? back : '<button class="btn" data-action="login">Accedi</button>');
            return;
        }
        target.innerHTML = `<div class="actions-row">${back}</div>
            <div class="panel practice">
                <h2>Dall’archivio al training</h2>
                <p>Pubblica una copia di un problema concluso con testo, allegati e test. Gli invii e la classifica della gara rimangono invariati.
                Nel training i partecipanti vedranno il punteggio di tutti i test.</p>
                ${data.sources.length ? `<form id="publish">
                    ${select("Problema da pubblicare", '<option value="">Scegli un problema…</option>' +
                        data.sources.map(p => `<option value="${p.id}"${String(p.id) === id ? " selected" : ""}>${esc(p.source)} · ${esc(p.title)} (${esc(p.name)})</option>`).join(""), "source")}
                    <div><button class="btn primary">Pubblica nel training ${icon("arrow")}</button></div>
                </form>` : empty("Nessun problema da pubblicare", "Sono disponibili solo i problemi con dataset attivo delle gare terminate per tutti.")}</div>`;
        const form = $("#publish");
        if (!form) return;
        const source = $("#source");
        source.required = true;
        form.onsubmit = async event => {
            event.preventDefault();
            const button = $("button", form);
            button.disabled = true;
            try {
                const result = await request("publish", new URLSearchParams({taskId: source.value}));
                toast(result.published ? "Problema pubblicato" : "Problema già disponibile");
                await loadCatalog();
                if (form.isConnected) location.hash = `#/training/${encodeURIComponent(result.task)}`;
            } catch (error) {
                toast(error.message);
            } finally {
                button.disabled = false;
            }
        };
    }

    async function render(name, id) {
        const title = {training: "Training", rank: "Rank e badge", pubblica: "Pubblica problemi"}[name];
        const description = name === "training" && !id ? "Scegli un problema, invia la soluzione e guadagna punti." : "";
        page(title, description, '<div id="practice"><p class="loading" role="status">Caricamento…</p></div>');
        const target = $("#practice");
        try {
            const data = await request("training");
            if (!target.isConnected) return;
            if (name === "rank") target.innerHTML = guide(data);
            else if (name === "pubblica") publish(target, data, id);
            else if (!id) list(target, data);
            else detail(target, data, data.problems.find(p => encodeURIComponent(p.name) === id));
        } catch (error) {
            target.innerHTML = failure(error);
        }
    }

    return {profile, render, board, columns, cells, player, tier};
}
