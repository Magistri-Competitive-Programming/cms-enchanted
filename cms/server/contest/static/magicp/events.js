// SPDX-License-Identifier: AGPL-3.0-or-later
function createEvents(options) {
    "use strict";
    const {$, modal, page, closeButton, esc, request, avatar, icon, empty, failure,
        toast, refresh, byId, cover, currentUser, day, drawAccount, catalog} = options;
    const labels = {gold: "Oro", silver: "Argento", bronze: "Bronzo", mention: "Menzione"};
    const types = Object.keys(labels);
    const names = row => row.members || [row.username];
    const title = row => row.team || row.username;

    function medal(type, text = false) {
        if (!types.includes(type)) return "";
        return `<span class="race-medal ${type}" title="${labels[type]}">
            <i role="img" aria-label="${labels[type]}"></i>${text ? labels[type] : ""}</span>`;
    }

    function placement(text, type) {
        const award = types.includes(type) ? ` data-medal="${type}"` : "";
        return `<span class="placing"${award}>${esc(text)}</span>`;
    }

    function medalCounts(counts) {
        const won = types.filter(type => counts?.[type] > 0);
        if (!won.length) return "";
        return `<span class="medal-counts">${won.map(type =>
            `<span class="race-medal ${type}" title="${labels[type]} · ${counts[type]}">
                <i role="img" aria-label="${labels[type]}"></i>${counts[type]}</span>`).join("")}</span>`;
    }

    function showcase(races) {
        const wins = races.filter(c => types.includes(c.medal));
        if (!wins.length) return "";
        return `<section class="panel trophy-case">
            <h2>${icon("trophy", 23)} Medagliere <small>${wins.length} ${wins.length === 1 ? "premio" : "premi"}</small></h2>
            <div class="trophy-shelf">${types.map(type => {
                const results = wins.filter(c => c.medal === type);
                return `<details class="trophy-group ${type}" ${results.length ? "" : "data-empty"}>
                    <summary>${medal(type)}<span>${labels[type]}<strong>${results.length}</strong></span></summary>
                    ${results.map(c => `<a href="#/classifiche/${c.id}">${esc(c.title)} <small>${day(c.date || c.start)}</small></a>`).join("") || "<p>Nessun premio</p>"}
                </details>`;
            }).join("")}</div>
            <div class="trophy-latest">${wins.slice(0, 3).map(c =>
                `<a href="#/classifiche/${c.id}">${medal(c.medal, true)}<span>${esc(c.title)}</span>${icon("next", 16)}</a>`).join("")}</div>
        </section>`;
    }

    function awardEditor(board) {
        const contest = byId(board.id);
        const counts = type => board.rows.filter(row => row.medal === type).length;
        const choices = [...types, ""];
        modal.innerHTML = `${closeButton}<h2 id="modal-title">Assegna medaglie</h2>
            <p>${esc(contest.title)} · ${board.rows.length} ${contest.teamSize > 1 ? "squadre" : "partecipanti"}</p>
            <form data-endpoint="medals">
                <input type="hidden" name="contest" value="${esc(contest.name)}">
                <div class="award-quantities">${types.map(type => `<label>${medal(type, true)}
                    <input type="number" min="0" max="${board.rows.length}" required data-count="${type}" value="${counts(type)}"></label>`).join("")}</div>
                <div class="award-instructions"><p>Distribuisci i premi in ordine di classifica o scegli per ogni riga. A pari punti decide la medaglia.</p>
                    <button class="btn" type="button" id="distribute">Applica quantità</button></div>
                <div class="award-preview-title"><strong>Anteprima posizioni</strong>
                    <span>Stessi punti e stesso premio, stessa posizione</span></div>
                <div class="award-list">${board.rows.map((row, i) => `<div class="award-row">
                    <div><small class="proposed-place">${placement("#" + row.rank, row.medal)}</small><strong>${esc(title(row))}</strong><small>${row.total.toLocaleString("it-IT")} pt</small></div>
                    <div class="award-picks" role="radiogroup" aria-label="Premio per ${esc(title(row))}">
                    ${choices.map(type => `<label title="${labels[type] || "Nessuna"}">
                        <input type="radio" name="award-${i}" value="${type}" aria-label="${labels[type] || "Nessuna"}"
                            ${(row.medal || "") === type ? "checked" : ""}>
                        ${type ? medal(type) : "<span>Nessuna</span>"}</label>`).join("")}</div>
                </div>`).join("")}</div>
                <p class="error" role="alert" hidden></p>
                <button class="btn primary" type="submit">${icon("check")} Pubblica medaglie</button>
            </form>`;
        const form = $("form", modal);
        const inputs = [...form.querySelectorAll("[data-count]")];
        const rows = [...form.querySelectorAll(".award-row")];
        const selected = row => $("input:checked", row).value;
        const error = $(".error", form);
        let dirty = false;
        // Keep the controls in place while showing the rank after publication.
        function preview(picks) {
            let first = 0;
            while (first < rows.length) {
                let end = first + 1;
                while (end < rows.length && board.rows[end].total === board.rows[first].total) end++;
                const present = new Set(picks.slice(first, end));
                const groups = choices.filter(type => present.has(type));
                for (let i = first; i < end; i++) {
                    const rank = first + 1 + groups.indexOf(picks[i]);
                    const place = $(".proposed-place", rows[i]);
                    place.innerHTML = placement("#" + rank, picks[i]);
                    place.classList.toggle("changed", rank !== board.rows[i].rank);
                }
                first = end;
            }
        }
        function distribute() {
            if (!form.reportValidity()) return false;
            const medals = inputs.flatMap(input => Array(input.valueAsNumber).fill(input.dataset.count));
            error.hidden = medals.length <= rows.length;
            if (!error.hidden) {
                error.textContent = "Il totale supera le righe in classifica.";
                return false;
            }
            rows.forEach((row, i) => { $(`input[value="${medals[i] || ""}"]`, row).checked = true; });
            preview(rows.map(selected));
            dirty = false;
            return true;
        }
        $("#distribute", form).onclick = distribute;
        form.oninput = event => {
            if (event.target.type === "number") {
                dirty = true;
            } else {
                const picks = rows.map(selected);
                preview(picks);
                inputs.forEach(input => { input.value = picks.filter(t => t === input.dataset.count).length; });
                dirty = false;
                error.hidden = true;
            }
        };
        form.awards = () => {
            if (dirty && !distribute()) return null;
            return JSON.stringify(board.rows.map((row, i) => ({
                names: names(row), rank: row.rank, medal: selected(rows[i])
            })));
        };
        modal.showModal();
        modal.scrollTop = 0;
    }

    function tournamentFields(c) {
        return `${c ? `<input type="hidden" name="contest" value="${esc(c.name)}"><p>${esc(c.title)}</p>` :
            `<label>Titolo<input name="title" maxlength="120" required placeholder="Coppa di Pasqua"></label>
            <label>Codice gara<input name="code" maxlength="60" required pattern="[A-Za-z0-9_\\-]+" placeholder="pasqua-2027"></label>
            <div class="dates"><label>Inizio<input type="datetime-local" name="start" required></label>
            <label>Fine<input type="datetime-local" name="stop" required></label></div>
            <p>Orari locali · ${esc(Intl.DateTimeFormat().resolvedOptions().timeZone)}</p>`}
            <label>Formato<select name="format"><option value="solo">Individuale</option>
                <option value="team" ${c?.teamSize > 1 ? "selected" : ""}>A squadre</option></select></label>
            <div class="team-options"><label>Massimo per squadra<input name="size" type="number" min="2" max="100" required value="${c?.teamSize > 1 ? c.teamSize : 3}"></label>
                <p>Minimo 2 componenti. Per ogni problema conta il migliore dei loro punteggi.</p></div>
            <label>Iscrizioni<select name="registration">
                <option value="open">Aperte con approvazione</option>
                <option value="closed" ${c && !c.registrationOpen ? "selected" : ""}>Chiuse</option>
            </select></label>
            <p>${c ? "Il formato si può cambiare fino alla prima richiesta o iscrizione." :
                "Dopo la creazione puoi scegliere il banner qui e aggiungere i problemi dal pannello CMS."}</p>`;
    }

    function inviteFields(c) {
        return `<label>Invita i compagni<input name="invitees" required autocomplete="off" placeholder="Username separati da virgole"></label>
            <p>Squadra di ${c.teamSize === 2 ? "2" : "2–" + c.teamSize} persone, te compreso. Ogni invitato deve confermare prima dell’approvazione.</p>
            <div class="friend-picks"></div>`;
    }

    async function suggestFriends(form) {
        const box = $(".friend-picks", form);
        if (!box) return;
        const data = await request("inbox").catch(() => null);
        if (!data || !box.isConnected) return;
        const friends = data.people.filter(p => p.state === "friends");
        box.innerHTML = friends.map(p => `<button type="button" class="btn" data-pick="${esc(p.username)}">${avatar(p)} ${esc(p.username)}</button>`).join("");
        box.onclick = event => {
            const button = event.target.closest("[data-pick]");
            if (!button) return;
            const input = form.elements.invitees;
            const people = input.value.split(",").map(s => s.trim()).filter(Boolean);
            if (!people.includes(button.dataset.pick)) people.push(button.dataset.pick);
            input.value = people.join(", ");
        };
    }

    function friendButton(username, action, label, style = "") {
        return `<button class="btn ${style}" data-friend="${action}" data-name="${esc(username)}">${label}</button>`;
    }

    function profileAction(data) {
        if (!currentUser() || currentUser().username === data.username) return "";
        if (data.friendship === "friends") return `<a class="btn glass" href="#/amici">${icon("check")} Amici</a>`;
        if (data.friendship === "received") return friendButton(data.username, "accept", "Accetta amicizia", "glass");
        if (data.friendship === "sent") return friendButton(data.username, "remove", "Annulla richiesta", "glass");
        return friendButton(data.username, "send", icon("users") + " Aggiungi agli amici", "glass");
    }

    function friendRow(person) {
        const {username, state} = person;
        return `<div class="friend-row" role="listitem">
            <a class="identity" href="#/profilo/${encodeURIComponent(username)}">${avatar(person)}
                <span><strong>${esc(username)}</strong><small>Vedi profilo ${icon("arrow", 14)}</small></span></a>
            <div class="buttons" role="group" aria-label="Azioni per ${esc(username)}">
            ${state === "received" ? friendButton(username, "accept", icon("check", 16) + " Accetta", "primary") : ""}
            ${friendButton(username, "remove", {friends: "Rimuovi", sent: "Annulla richiesta", received: "Rifiuta"}[state])}</div>
        </div>`;
    }

    function option(item, action, label, style = "", username = "") {
        return `<button class="btn ${style}" data-roster="${action}" data-application="${item.id}" data-race="${item.contestId}" data-name="${esc(username)}">${label}</button>`;
    }

    function rosterCard(item, admin = false) {
        const c = byId(item.contestId);
        if (!c) return "";
        const captain = item.captain === currentUser().username;
        const status = item.approved ? "In lista per la gara" : c.status === "ended" ? "Gara terminata" :
            !admin && !item.confirmed ? "Invito in squadra" : item.ready ? "In attesa di approvazione" :
            item.members.length === 1 ? "Invita un compagno" : "In attesa dei compagni";
        let actions = "";
        if (!item.approved && c.status !== "ended") {
            if (admin) {
                if (item.ready) actions = option(item, "approve", "Accetta", "primary");
            } else if (!item.confirmed) {
                if (c.registrationOpen) actions = option(item, "accept", "Accetta invito", "primary");
                actions += option(item, "leave", "Rifiuta");
            } else if (captain) {
                if (item.team && item.members.length < c.teamSize && c.registrationOpen) {
                    actions = `<button class="btn" data-action="invite" data-id="${c.id}">${icon("users")} Invita</button>`;
                }
                actions += option(item, "cancel", "Ritira richiesta");
            } else actions = option(item, "leave", "Lascia squadra");
        }
        return `<article class="social-row">
            ${admin ? "" : cover(c)}
            <div class="social-info">
                <small class="${item.approved ? "in-list" : ""}">${status}</small>
                <h3>${admin ? esc(item.team || item.captain) :
                    `<a href="#/gara/${c.id}">${esc(c.title)}${item.team ? " · " + esc(item.team) : ""}</a>`}</h3>
                ${item.team ? `<div class="roster-names">${item.members.map(m =>
                    `<span>${m.confirmed ? icon("check", 14) : icon("clock", 14)}
                        <a href="#/profilo/${encodeURIComponent(m.username)}">${esc(m.username)}</a>
                        ${m.username === item.captain ? " · capitano" : ""}
                        ${!admin && captain && !m.confirmed && c.status !== "ended" ? option(item, "revoke", "Revoca", "", m.username) : ""}</span>`).join("")}</div>` : ""}
            </div><div class="buttons">${actions}</div></article>`;
    }

    async function eventPanel(c) {
        const target = $("#event-panel");
        if (!target) return;
        if (c.application) target.innerHTML = `<section class="panel social-box">${rosterCard(c.application)}</section>`;
        if (!c.canEnroll) return;
        const admin = $("#applications");
        try {
            const data = await request("applications/" + c.id);
            if (!admin.isConnected) return;
            admin.innerHTML = `<div class="section-title"><h2>${icon("users", 22)} Richieste · ${data.requests.length}</h2>
                <button class="link" data-action="refresh">${icon("refresh")} Aggiorna</button></div>
                <section class="panel social-box">${data.requests.map(item => rosterCard(item, true)).join("") ||
                "<p>Nessuna richiesta in attesa.</p>"}</section>`;
        } catch (error) {
            admin.innerHTML = failure(error);
        }
    }

    async function social(view) {
        const friends = view === "amici";
        const heading = friends ? "Amici" : "Notifiche";
        if (!currentUser()) {
            page(heading, "", empty("Accedi al tuo account", "", '<button class="btn primary" data-action="login">Accedi</button>'));
            return;
        }
        page(heading, "", `<div class="social-tabs" role="group" aria-label="Notifiche e amici">
            <a href="#/notifiche" ${friends ? "" : 'aria-current="page"'}>${icon("bell")} Notifiche</a>
            <a href="#/amici" ${friends ? 'aria-current="page"' : ""}>${icon("users")} Amici</a>
            </div><div id="social-page"><p class="loading" role="status">Caricamento…</p></div>`);
        const box = $("#social-page");
        try {
            const data = await request("inbox");
            if (!box.isConnected) return;
            const section = (name, html) => html ? `<section class="panel social-box"><h2>${name}</h2>${html}</section>` : "";
            const people = (state, label, symbol) => {
                const rows = data.people.filter(p => p.state === state);
                if (!rows.length && state !== "friends") return "";
                const list = rows.length ? `<div class="friend-list ${state}" role="list">${rows.map(friendRow).join("")}</div>` :
                    `<div class="friends-empty">${icon("users", 32)}<strong>Ancora nessun amico</strong>
                        <p>Invia una richiesta qui sopra o dal profilo di un partecipante.</p></div>`;
                return section(`${icon(symbol, 21)} ${label} <span class="friend-count">${rows.length}</span>`, list);
            };
            const incoming = people("received", "Richieste di amicizia", "bell");
            if (friends) {
                box.innerHTML = `<form id="friend-search" class="panel" aria-labelledby="friend-title">
                    <h2 id="friend-title">Aggiungi un amico</h2>
                    <div class="friend-entry">
                        <label><span class="sr-only">Username MagiCP</span>${icon("user", 19)}
                            <input name="username" required maxlength="50" autocomplete="off" autocapitalize="none"
                                spellcheck="false" placeholder="Username MagiCP"></label>
                        <button class="btn primary">Invia richiesta ${icon("arrow", 17)}</button>
                    </div>
                    <div class="friends-sky" aria-hidden="true">
                        <svg viewBox="0 0 320 158" fill="none">
                            <path d="M56 94 156 44 263 94 56 94Z" stroke="#dac4ff" stroke-dasharray="4 5"/>
                            <ellipse cx="160" cy="79" rx="150" ry="62" transform="rotate(-8 160 79)" stroke="#d4b8ff" opacity=".36"/>
                            <path fill="#fff5ce" d="M37 20v6h6v4h-6v6h-4v-6h-6v-4h6v-6zM219 110v5h5v3h-5v5h-3v-5h-5v-3h5v-5zM270 25v4h4v3h-4v4h-3v-4h-4v-3h4v-4z"/>
                        </svg>
                        <span class="avatar sprite tone-0"></span><span class="avatar sprite tone-1"></span><span class="avatar sprite tone-2"></span>
                    </div></form>
                    ${incoming}${people("friends", "I tuoi amici", "users")}
                    ${people("sent", "Richieste inviate", "clock")}`;
                $("#friend-search").onsubmit = event => {
                    event.preventDefault();
                    friendship("send", event.target.elements.username.value);
                };
                return;
            }
            const entries = data.requests.filter(item => byId(item.contestId));
            const invites = entries.filter(item => !item.confirmed && byId(item.contestId).registrationOpen);
            const joined = entries.filter(item => item.confirmed);
            const queue = catalog().contests.filter(c => c.canEnroll && c.pendingCount);
            box.innerHTML = section("Inviti in squadra", invites.map(item => rosterCard(item)).join("")) +
                incoming + section("Iscrizioni da gestire", queue.map(c => `<a class="social-row" href="#/gara/${c.id}">
                    ${cover(c)}<strong>${esc(c.title)}</strong><span class="link">${c.pendingCount} in attesa ${icon("next")}</span></a>`).join("")) +
                section("Le tue iscrizioni", joined.map(item => rosterCard(item)).join("")) ||
                empty("Nessuna notifica", "Qui riceverai gli inviti, le richieste di amicizia e le conferme di iscrizione.");
            const unread = joined.filter(item => item.approved && !item.seen);
            if (unread.length) {
                await request("inbox", new URLSearchParams({through: Math.max(...unread.map(item => item.id))}));
                if (box.isConnected) {
                    catalog().notifications = Math.max(0, catalog().notifications - unread.length);
                    drawAccount();
                }
            }
        } catch (error) {
            box.innerHTML = failure(error);
        }
    }

    async function friendship(action, username) {
        try {
            await request("friendship", new URLSearchParams({action, username}));
            await refresh();
            toast({send: "Richiesta inviata", accept: "Amicizia confermata", remove: "Lista aggiornata"}[action]);
        } catch (error) { toast(error.message); }
    }

    document.addEventListener("click", async event => {
        const friend = event.target.closest("[data-friend]");
        if (friend) {
            if (friend.dataset.friend === "remove" && friend.textContent === "Rimuovi" &&
                !confirm("Rimuovere " + friend.dataset.name + " dagli amici?")) return;
            await friendship(friend.dataset.friend, friend.dataset.name);
        }
        const button = event.target.closest("[data-roster]");
        if (!button) return;
        const {roster: action, application, race, name} = button.dataset;
        if (action === "cancel" && !confirm("Ritirare la richiesta e annullare gli eventuali inviti?")) return;
        button.disabled = true;
        try {
            await request("applications", new URLSearchParams({
                action, application, username: name, contest: byId(race).name
            }));
            await refresh();
            toast({approve: "Iscrizione approvata", accept: "Invito accettato", cancel: "Richiesta ritirata",
                leave: "Partecipazione annullata", revoke: "Invito revocato"}[action]);
        } catch (error) {
            toast(error.message);
            button.disabled = false;
        }
    });
    return {medal, placement, medalCounts, showcase, awardEditor, tournamentFields, inviteFields, suggestFriends,
        profileAction, eventPanel, social, names, title};
}
