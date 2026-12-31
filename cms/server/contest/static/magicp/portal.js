// SPDX-License-Identifier: AGPL-3.0-or-later
(function () {
    "use strict";

    const $ = (selector, root = document) => root.querySelector(selector);
    const content = $("#content");
    const modal = $("#modal");
    const pageSize = 25;
    let catalog;
    let serverOffset = 0;
    let toastTimer;
    let refreshTimer;
    let version = 0;
    let pendingJoin;
    const paths = {
        settings: '<path d="M9 4 10 2h4l1 2 2 1 2-.3 2 3.5-1.6 1.7v4.2l1.6 1.7-2 3.5-2-.3-2 1-1 2h-4l-1-2-2-1-2 .3-2-3.5 1.6-1.7V9.9L3 8.2l2-3.5L7 5Z"/><circle cx="12" cy="12" r="3.5"/>',
        bell: '<path d="M5 10a7 7 0 1 1 14 0c0 3 1 5 2 7H3c1-2 2-4 2-7Zm5 10q2 3 4 0M12 2V1"/>',
        eye: '<path d="M2 12q10-16 20 0-10 16-20 0Z"/><circle cx="12" cy="12" r="3"/>',
        hidden: '<path d="m3 3 18 18M9 5q7-2 13 7l-3 4m-3 2Q9 21 2 12l3-4m5 2a3 3 0 0 0 4 4"/>',
        edit: '<path d="m4 16 13-13 4 4L8 20l-5 1ZM14 6l4 4"/>',
        lock: '<rect x="4" y="10" width="16" height="11" rx="3"/><path d="M7 10V7a5 5 0 1 1 10 0v3m-5 4v3"/>',
        sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/>',
        moon: '<path d="M20.5 14a9 9 0 0 1-10.6-10.6A9 9 0 1 0 20.5 14Z"/>',
        menu: '<path d="M3 6h18M3 12h18M3 18h18"/>',
        close: '<path d="m6 6 12 12M6 18 18 6"/>',
        arrow: '<path d="M3.5 12h17M14 5.5l6.5 6.5-6.5 6.5"/>',
        next: '<path d="m9 6 6 6-6 6"/>',
        down: '<path d="m6 9 6 6 6-6"/>',
        external: '<path d="M6 18 18 6M7 6h11v11"/>',
        calendar: '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7.5 3v4m9-4v4M3 10h18m-13 4h1m3 0h1m3 0h1M8 17h1m3 0h1"/>',
        clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
        display: '<rect x="2" y="3" width="20" height="14" rx="2"/><path d="M12 17v4m-5 0h10M6 13v-2m4 2V7m4 6V9m4 4v-3"/>',
        expand: '<path d="M9 3H3v6m12-6h6v6M3 15v6h6m12-6v6h-6"/>',
        shrink: '<path d="M3 9h6V3m12 6h-6V3M9 21v-6H3m12 6v-6h6"/>',
        sound: '<path d="M3 9h4l5-4v14l-5-4H3zM16 8a6 6 0 0 1 0 8m3-11a10 10 0 0 1 0 14"/>',
        muted: '<path d="M3 9h4l5-4v14l-5-4H3zM16 9l6 6m0-6-6 6"/>',
        landscape: '<rect x="2" y="3" width="20" height="18" rx="3"/><circle cx="8" cy="9" r="2"/><path d="m3 18 5-4 3 2 6-7 5 6"/>',
        users: '<circle cx="10" cy="8" r="3.5"/><path d="M3 20v-1a6 5 0 0 1 6-5h2a6 5 0 0 1 6 5v1M16 5a3 3 0 0 1 0 6m2 3a5 5 0 0 1 3 5"/>',
        user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 7 0 0 1 16 0"/>',
        code: '<path d="m7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16"/>',
        trophy: '<path d="M6 3h12v5c0 4.5-2.8 7-6 7s-6-2.5-6-7ZM6 5H2q0 7 5 7m11-7h4q0 7-5 7m-5 3v3m-5 3h10m-9 0 2-3h4l2 3"/>',
        swords: '<path d="m3 3 4 1 12 12-3 3L4 7zM14 20l6-6m-2.5 3.5 4 4M14.5 7.5 18 4l3-1-1 4-3.5 3.5M7 14l-2 2 3 3 2-2m-6-3 6 6m-3.5-2.5-4 4"/>',
        archive: '<rect x="3" y="3" width="18" height="5" rx="1"/><path d="M5 8v12h14V8m-9 4h4"/>',
        search: '<circle cx="10.5" cy="10.5" r="7"/><path d="m16 16 5 5"/>',
        refresh: '<path d="M3 11a9 9 0 1 1 2 7M3 4v7h7"/>',
        check: '<path d="m4 12 5 5L20 6"/>',
        logout: '<path d="M10 4H4v16h6m-1-8h12m-5-5 5 5-5 5"/>',
        medal: '<circle cx="12" cy="15.5" r="6" fill="currentColor"/><path d="M10 10 5 2h5l4 7m0-4 2-3h4l-5 9"/><path stroke="var(--surface)" d="m9.5 15.5 1.5 1.6 3-3.3"/>',
    };

    function icon(name, size = 18) {
        return `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${paths[name]}</svg>`;
    }

    // Every string supplied by CMS (including usernames and task names) is text.
    const entities = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
    const esc = value => String(value).replace(/[&<>"']/g, ch => entities[ch]);
    const now = () => Date.now() + serverOffset;
    const aggregateBoards = {
        total: "Generale · Training + gare",
        training: "Punti training",
        competitions: "Punti gare"
    };
    const byId = id => catalog?.contests.find(c => String(c.id) === String(id));
    const boardById = id => Object.hasOwn(aggregateBoards, id)
        ? {id, aggregate: true, title: aggregateBoards[id]} : byId(id);
    const rankings = () => catalog.contests.filter(c => c.standingsAvailable)
        .sort((a, b) => Number(b.standingsLive) - Number(a.standingsLive));
    const upcoming = () => catalog.contests.filter(c => c.status !== "ended").reverse();
    const archived = () => catalog.contests.filter(c => c.status === "ended");
    const route = () => location.hash.slice(2).split("/");
    const format = (iso, options) => new Date(iso).toLocaleString("it-IT", options);
    const day = iso => format(iso, {day: "numeric", month: "short", year: "numeric"});
    const hour = iso => format(iso, {hour: "2-digit", minute: "2-digit"});
    const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
    const adminBadge = user => user?.admin ? '<small class="admin-label">ADMIN</small>' : "";

    function duration(seconds) {
        const parts = [];
        for (const [unit, suffix] of [[86400, "g"], [3600, "h"], [60, "min"], [1, "s"]]) {
            if (seconds >= unit) parts.push(Math.floor(seconds / unit) + suffix);
            seconds %= unit;
        }
        return parts.join(" ") || "0 min";
    }

    async function request(endpoint, body, signal) {
        const options = {headers: {Accept: "application/json"}, signal};
        if (body) {
            options.method = "POST";
            options.body = body;
            options.headers["X-Xsrftoken"] = $("input[name=_xsrf]").value;
        }
        let response;
        try {
            response = await fetch(`magicp/portal/${endpoint}`, options);
        } catch {
            throw new Error("Connessione interrotta. Verifica la rete e riprova.");
        }
        const data = await response.json().catch(() => null);
        if (!response.ok || !data) {
            throw new Error(data?.error || "Richiesta non riuscita. Riprova tra poco.");
        }
        return data;
    }

    async function loadCatalog() {
        catalog = await request("catalog");
        serverOffset = Date.parse(catalog.now) - Date.now();
        clearTimeout(refreshTimer);
        const changes = upcoming().map(c => Date.parse(c.status === "live" ? c.end : c.start));
        if (changes.length) {
            const delay = Math.min(...changes) - now() + 1100;
            if (delay < 2147483647) refreshTimer = setTimeout(refresh, Math.max(delay, 1500));
        }
    }

    function toast(message) {
        const box = $("#toast");
        box.textContent = message;
        box.hidden = false;
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => { box.hidden = true; }, 4000);
    }

    function empty(title, note = "", action = "") {
        return `<div class="empty"><strong>${esc(title)}</strong>${note ? `<p>${esc(note)}</p>` : ""}${action}</div>`;
    }

    function failure(error) {
        return empty(error.message, "", '<button class="btn" data-action="refresh">Riprova</button>');
    }

    const presets = ["Volpe", "Gatto mago", "Drago", "Robot", "Coniglio", "Procione",
        "Mago", "Gufo", "Gatto", "Panda rosso", "Civetta", "Panda"];

    function avatar(user) {
        const index = [...user.username].reduce((n, ch) => (n * 31 + ch.codePointAt(0)) % presets.length, 0);
        if (!user.avatar) return `<span class="avatar sprite tone-${index}" aria-hidden="true"></span>`;
        return `<span class="avatar"><img loading="lazy" src="${esc(user.avatar)}" alt=""></span>`;
    }

    function drawAccount() {
        const {user, registrationEnabled} = catalog;
        $("#account").innerHTML = user
            ? `<a class="icon-btn inbox-bell" href="#/notifiche" aria-label="Notifiche (${catalog.notifications})" title="Notifiche e amici">
                   ${icon("bell", 21)}${catalog.notifications ? `<b>${catalog.notifications}</b>` : ""}</a>
               <details class="account-menu">
                   <summary class="identity" aria-label="Menu di ${esc(user.username)}, rank ${esc(user.tier)}">
                       <span class="nav-portrait" title="Rank · ${esc(user.tier)}">
                           ${avatar(user)}${training.tier(user.tier, true)}
                       </span>
                       <strong>${esc(user.username)}<small>${esc(user.tier)}</small></strong>${icon("down", 16)}
                   </summary>
                   <div class="account-popover">
                       <a href="#/profilo">${icon("settings")} Impostazioni</a>
                       <a href="#/profilo/${encodeURIComponent(user.username)}">${icon("user")} Profilo</a>
                       <button data-action="logout">${icon("logout")} Esci</button>
                   </div>
               </details>`
            : `<button class="${registrationEnabled ? "text-btn" : "btn primary"}" data-action="login">Accedi</button>
               ${registrationEnabled ? '<button class="btn primary signup" data-action="register">Registrati</button>' : ""}`;
    }

    function updateHeader() {
        $(".top").classList.toggle("over-hero", route()[0] === "" && window.scrollY < 10);
    }

    window.addEventListener("scroll", updateHeader, {passive: true});
    document.addEventListener("keydown", event => {
        const menu = $(".account-menu[open]");
        if (menu && event.key === "Escape") {
            menu.open = false;
            $("summary", menu).focus();
        }
    });
    document.addEventListener("focusin", event => {
        const menu = $(".account-menu[open]");
        if (menu && !menu.contains(event.target)) menu.open = false;
    });

    function cover(contest) {
        if (contest.banner?.token) {
            return `<img class="cover uploaded-cover" alt="" src="magicp/portal/banner/${encodeURIComponent(contest.banner.token)}">`;
        }
        const title = `${contest.name} ${contest.title}`;
        let type = [5, 0, 3, 4][contest.id % 4];
        if (/natal|xmas|christmas/i.test(title)) type = 1;
        else if (/halloween|spooky/i.test(title)) type = 2;
        else if (/winter|invern|gelo/i.test(title)) type = 0;
        else if (/pasqu|easter/i.test(title)) type = 6;
        else if (/primavera|spring|sakura/i.test(title)) type = 3;
        else if (/estate|estiv|summer/i.test(title)) type = 7;
        else if (/autunn|autumn|fall/i.test(title)) type = 8;
        else if (/carneval|carnival/i.test(title)) type = 9;
        else if (/capodanno|new year/i.test(title)) type = 10;
        else if (contest.teamSize > 1 || /team|squadr/i.test(title)) type = 11;
        else if (/forest/i.test(title)) type = 4;
        return `<span class="cover scene-${contest.banner?.preset ?? type}" aria-hidden="true"></span>`;
    }

    function profileArt(banner, preview) {
        const src = preview || (banner?.token && `magicp/portal/profile-banner/${encodeURIComponent(banner.token)}`);
        const image = src ? `<img src="${esc(src)}" alt="">` :
            banner?.preset != null ? cover({banner}) : "";
        return `<span class="profile-art" aria-hidden="true">${image}</span>`;
    }

    function bannerFields(owner, personal = false) {
        const scenes = ["Inverno", "Natale", "Halloween", "Primavera", "Foresta", "Notte",
            "Pasqua", "Estate", "Autunno", "Carnevale", "Capodanno", "Squadre"];
        const current = owner.banner?.preset ?? (owner.banner?.token ? "current" : "auto");
        const choice = (mode, name, art) => `<button type="button" data-scene="${mode}"
            aria-pressed="${mode === current}">${art}<span>${name}</span></button>`;
        const preview = personal
            ? `<div class="banner-preview personal-preview">${profileArt(owner.banner)}${avatar(owner)}<strong>${esc(owner.username)}</strong></div>`
            : `<input type="hidden" name="contest" value="${esc(owner.name)}">
               <div class="banner-preview">${cover(owner)}<strong>${esc(owner.title)}</strong></div>`;
        return `<input type="hidden" name="mode" value="${current}">
            ${preview}
            <div class="banner-scenes" role="group" aria-label="Copertine MagiCP">
                ${scenes.map((name, i) => choice(i, name, cover({banner: {preset: i}}))).join("")}
            </div>
            ${choice("auto", personal ? "Ripristina il panorama MagiCP" : "Usa la copertina automatica", icon("refresh"))}
            <label>Immagine personalizzata<input name="banner" type="file" accept="image/png,image/jpeg,image/webp"></label>
            <p>PNG, JPEG o WebP fino a 2 MB. ${personal ? "Consigliato il formato panoramico." :
                "Mantieni il soggetto al centro per il ritaglio sui dispositivi mobili."}</p>`;
    }

    function selectBanner(mode, url) {
        clearImage();
        const file = $('input[name="banner"]', modal);
        file.setCustomValidity("");
        if (mode !== "upload") file.value = "";
        $('input[name="mode"]', modal).value = mode;
        modal.querySelectorAll("[data-scene]").forEach(button =>
            button.setAttribute("aria-pressed", String(button.dataset.scene === mode)));
        const banner = mode === "auto" ? null : {preset: Number(mode)};
        const art = $(".personal-preview .profile-art", modal);
        if (art) {
            art.outerHTML = profileArt(banner, url);
        } else {
            const c = catalog.contests.find(item => item.name === file.form.elements.contest.value);
            $(".banner-preview .cover", modal).outerHTML = url
                ? `<img class="cover uploaded-cover" alt="Anteprima" src="${esc(url)}">`
                : cover({...c, banner});
        }
    }

    function badge(contest) {
        const label = {live: "In corso", upcoming: "In programma", ended: "Conclusa"};
        return `<span class="badge ${contest.status}">${label[contest.status]}</span>
            ${contest.teamSize > 1 ? `<span class="team-tag">${icon("users", 15)} Squadre · ${contest.teamSize === 2 ? "2" : "2–" + contest.teamSize}</span>` : ""}`;
    }

    function displayLink(c, style = "btn") {
        return `<a class="${style}" data-display href="#/diretta/${c.id}" title="Timer e classifica a schermo intero">
            ${icon("display", 20)}<span>Timer e classifica</span></a>`;
    }

    function card(c, showRanking = false) {
        const hasTable = showRanking && c.standingsAvailable;
        return `<a class="event" href="#/${hasTable ? "classifiche" : "gara"}/${c.id}">
            ${cover(c)}
            <div class="event-body">
                <div class="event-heading"><h3>${esc(c.title)}</h3>${badge(c)}</div>
                <div class="facts">
                    ${c.medal ? events.medal(c.medal, true) : ""}
                    ${c.application && !c.registered && c.status !== "ended" ? "<span>In attesa</span>" : ""}
                    ${c.pendingCount && c.canEnroll ? `<span>${c.pendingCount} in attesa</span>` : ""}
                    <span>${icon("calendar", 16)}${day(c.start)}${c.status !== "ended" ? ` · ${hour(c.start)}` : ""}</span>
                    <span>${icon("clock", 16)}${duration(c.duration)}</span>
                    <span>${icon("code", 17)}${plural(c.tasks, "problema", "problemi")}</span>
                    <span>${icon("users", 16)}${plural(c.participants, "iscritto", "iscritti")}</span>
                </div>
            </div>
            ${hasTable ? `<span class="ranking-link">${icon("trophy")}<span>Classifica</span></span>` : ""}
            ${icon("next", 21)}
        </a>`;
    }

    const hero = `
        <section class="hero">
            <canvas class="sky" aria-hidden="true"></canvas>
            <div class="wrap">
                <h1>Magi<span>CP</span><svg aria-hidden="true" width="48" height="55" viewBox="0 0 48 55" fill="currentColor"><path d="M16 2h5v9h5v5h9v5h-9v5h-5v10h-5V26h-5v-5H2v-5h9v-5h5zM37 33h3v6h6v3h-6v6h-3v-6h-6v-3h6z"/></svg></h1>
                <p>La piattaforma di programmazione competitiva della Magistri. Partecipa alle gare e scala le classifiche.</p>
                <div class="buttons">
                    <a class="btn primary" href="#/gare">Esplora le gare ${icon("arrow", 20)}</a>
                    <a class="btn glass" href="#/training">${icon("code", 19)}Training</a>
                </div>
            </div>
        </section>`;


    function featured(c) {
        const live = c.status === "live";
        return `<a class="event featured" href="#/gara/${c.id}">
            ${cover(c)}
            <div class="event-body">
                <div class="event-heading">${badge(c)}${c.registered ? `<span class="joined">${icon("check", 16)} Iscritto</span>` : ""}</div>
                <h3>${esc(c.title)}</h3>
                <div class="facts">
                    <span>${icon("calendar", 16)}${day(c.start)} · ${hour(c.start)}</span>
                    <span>${icon("clock", 16)}${duration(c.duration)}</span>
                    <span>${icon("code", 17)}${plural(c.tasks, "problema", "problemi")}</span>
                    <span>${icon("users", 16)}${plural(c.participants, "iscritto", "iscritti")}</span>
                </div>
                <div class="countdown">
                    <span>${live ? "Termina" : "Inizia"} tra <b id="timer" data-time="${Date.parse(live ? c.end : c.start)}"></b></span>
                    <span class="link">Vai alla gara ${icon("arrow", 17)}</span>
                </div>
            </div>
        </a>`;
    }

    function home() {
        const next = upcoming().find(c => c.status === "upcoming") || upcoming()[0];
        const recent = [...upcoming().filter(c => c !== next), ...archived()].slice(0, next ? 2 : 3);
        const featuredBoard = rankings().find(c => c.standingsLive) || boardById("total");
        content.innerHTML = `${hero}
        <div class="wrap dashboard">
            <section>
                <div class="section-title">
                    <h2>${icon("swords", 25)}${next?.status === "upcoming" ? "Prossima gara" : "Gare in evidenza"}</h2>
                    <a class="link" href="#/gare">Vedi tutte ${icon("arrow", 17)}</a>
                </div>
                <div class="cards">
                    ${next ? featured(next) : ""}
                    ${recent.map(c => card(c)).join("")}
                    ${!catalog.contests.length ? empty("Nessuna gara in calendario", "Le prossime sfide della Magistri appariranno qui.") : ""}
                </div>
            </section>
            <section>
                <div class="section-title">
                    <h2>${icon("trophy", 24)}Classifica</h2>
                    <a class="link" href="#/classifiche">Tutte ${icon("arrow", 17)}</a>
                </div>
                <div class="panel board">${boardPicker(featuredBoard)}<div id="results"></div></div>
            </section>
        </div>`;
        tick();
        animateSky($(".sky"));
        loadResults(featuredBoard, true);
    }

    function page(title, text, html) {
        document.title = `${title} · MagiCP`;
        content.innerHTML = `<section class="wrap inner">
            <h1>${esc(title)}</h1>${text ? `<p class="lead">${esc(text)}</p>` : ""}${html}
        </section>`;
    }

    function searchField(label) {
        return `<label class="search">${icon("search")}<input type="search" aria-label="${label}" placeholder="${label}" maxlength="100"></label>`;
    }

    function select(label, options, id) {
        return `<div class="select"><select id="${id}" aria-label="${label}">${options}</select></div>`;
    }

    function list(archive) {
        const contests = archive ? archived() : [...upcoming(), ...archived()];
        const years = [...new Set(contests.map(c => new Date(c.start).getFullYear()))].sort((a, b) => b - a);
        const options = years.map(year => `<option>${year}</option>`).join("");
        page(archive ? "Archivio gare" : "Gare",
            archive ? "Tutte le edizioni concluse, con le classifiche pubblicate." : "Consulta il calendario e scegli la tua prossima sfida.",
            `<div class="filters">
                ${searchField("Cerca una gara")}
                ${archive ? "" : select("Stato della gara", `<option value="">Tutte le gare</option>
                    <option value="live" data-live>In corso</option><option value="upcoming">In programma</option>
                    <option value="ended">Concluse</option>`, "status")}
                ${select("Anno della gara", `<option value="">Tutti gli anni</option>${options}`, "year")}
                ${!archive && catalog.user?.admin ? `<button class="btn primary" data-action="tournament">${icon("swords")} Crea torneo</button>` : ""}
            </div>
            <div class="cards" id="list"></div>`);
        function filter() {
            const term = $(".search input").value.toLowerCase().trim();
            const year = $("#year").value;
            const status = $("#status")?.value;
            const matches = contests.filter(c =>
                (!year || Number(year) === new Date(c.start).getFullYear()) &&
                (!status || c.status === status) &&
                `${c.title} ${c.name}`.toLowerCase().includes(term));
            $("#list").innerHTML = matches.map(c => c.status === "ended" ? card(c, archive) :
                `<div class="event-row">${card(c)}${displayLink(c, "link")}</div>`).join("") ||
                empty("Nessuna gara trovata", contests.length ? "Prova un nome, uno stato o un anno diverso." : "");
        }
        $(".filters").oninput = filter;
        filter();
    }

    function boardPicker(contest) {
        const general = Object.entries(aggregateBoards).map(([id, title]) =>
            `<option value="${id}"${contest.id === id ? " selected" : ""}>${title}</option>`).join("");
        const races = rankings().map(c =>
            `<option value="${c.id}"${c.id === contest.id ? " selected" : ""}${c.standingsLive ? " data-live" : ""}>${esc(c.title)}</option>`).join("");
        const options = `<optgroup label="Classifiche">${general}</optgroup>` +
            (races ? `<optgroup label="Singole gare">${races}</optgroup>` : "");
        return select("Scegli una classifica", options, "board-picker");
    }

    const closeButton = `<button type="button" class="icon-btn close" data-action="close" aria-label="Chiudi">${icon("close", 22)}</button>`;
    const scoreFormatter = board => new Intl.NumberFormat("it-IT", {
        maximumFractionDigits: Math.max(0, Math.min(20, board.precision))
    }).format;

    function showBreakdown(board, row) {
        const contest = boardById(board.id);
        const aggregate = board.id === "competitions";
        const points = scoreFormatter(board);
        modal.innerHTML = `${closeButton}
            <h2 class="identity" id="modal-title">${row.team ? icon("users") : avatar(row)}${esc(events.title(row))}${adminBadge(row)}</h2>
            ${events.medal(row.medal, true)}
            <p>${esc(contest.title)}${aggregate ? ` · ${plural(row.events, "gara", "gare")}` : ""}</p>
            <div class="summary-points"><strong>${icon("trophy")} ${events.placement(row.rank + "º", row.medal)} posto</strong>
                <strong>${points(row.total)} punti</strong></div>
            ${aggregate ? `<div class="split-score"><strong>Rank dell’account</strong>${training.tier(row.tier)}</div>` :
                board.tasks.length ? "<p>Punti per problema rispetto al miglior risultato</p>" : ""}
            <div class="breakdown">${aggregate ? "" : board.tasks.map((task, i) => `
                <div>
                    <span>${esc(task)}</span>
                    <strong>${points(row.scores[i])} / ${points(board.best[i])}</strong>
                    <progress aria-label="${esc(task)}" value="${row.scores[i]}" max="${board.best[i] || 1}"></progress>
                </div>`).join("")}
            </div>
            ${aggregate ? '<a class="link" href="#/archivio">Archivio gare →</a>' :
                `<a class="link" href="#/gara/${contest.id}">Scheda gara ${icon("arrow")}</a>`}`;
        modal.showModal();
    }

    function scoreTable(board, rows, preview) {
        const score = scoreFormatter(board);
        const tasks = preview ? [] : board.tasks;
        const general = Object.hasOwn(aggregateBoards, board.id) && !preview;
        return `<div class="scroll"><table class="${preview ? "mini" : ""}" aria-label="Classifica ${esc(boardById(board.id).title)}">
            <thead${preview ? ' class="sr-only"' : ""}><tr><th scope="col">Pos.</th><th scope="col">${rows[0]?.team ? "Squadra" : "Partecipante"}</th>
                <th scope="col">Totale</th>
                ${general ? training.columns(board.id) : ""}
                ${tasks.map(name => `<th scope="col">${esc(name)}</th>`).join("")}</tr></thead>
            <tbody>${rows.map(row => {
                const me = events.names(row).includes(catalog.user?.username);
                return `<tr${me ? ' class="me"' : ""}>
                    <td class="rank">${events.medal(row.medal)}${events.placement(row.rank, row.medal)}</td>
                    <th scope="row"><button class="identity" data-player="${esc(row.username)}" title="Dettaglio punteggi">
                        ${row.team ? icon("users", 22) : avatar(row)}<span>${esc(events.title(row))}${me ? " (tu)" : ""} ${adminBadge(row)}
                        ${row.team && !preview ? `<small class="team-members">${row.members.map((name, i) =>
                            `<span>${esc(name)}${events.medalCounts(row.memberMedals?.[i])}</span>`).join("")}</small>` :
                            events.medalCounts(row.medalCounts)}</span></button></th>
                    <td class="points">${score(row.total)}${preview ? " <small>pt</small>" : ""}</td>
                    ${general ? training.cells(board.id, row, score) : ""}
                    ${preview ? "" : row.scores.map((value, i) =>
                        `<td><span class="race-result ${value > 0 ? value === board.best[i] ? "best" : "partial" : ""}">${score(value)}</span></td>`).join("")}
                </tr>`;
            }).join("")}</tbody>
        </table></div>`;
    }


    function podium(board) {
        const points = scoreFormatter(board);
        return `<div class="podium">${board.rows.slice(0, 3).map((row, i) => `
            <button type="button" class="step step-${i}" data-player="${esc(row.username)}" data-medal="${esc(row.medal || "")}"
                title="Risultati di ${esc(events.title(row))}">
                ${row.team ? icon("users", 32) : avatar(row)}<span class="place">${events.placement(row.rank, row.medal)}</span>
                <span class="podium-name">${events.medal(row.medal)}${esc(events.title(row))}</span>
                ${events.medalCounts(row.medalCounts)}
                ${adminBadge(row)}
                <strong>${points(row.total)} pt</strong>
            </button>`).join("")}</div>`;
    }

    function podiumPage(board) {
        const pages = Math.ceil(board.count / 5);
        const first = board.page === 1;
        const href = `#/classifiche/${board.id}`;
        return `${first ? podium(board) : ""}
            ${board.rows.length > (first ? 3 : 0) ? scoreTable(board, board.rows.slice(first ? 3 : 0), true) : ""}
            <div class="preview-foot">
                <a class="link" href="${href}">Classifica completa ${icon("arrow", 16)}</a>
                ${pages > 1 ? `<div class="board-pager">
                    <button class="icon-btn prev" aria-label="Pagina precedente" ${first ? "disabled" : ""} data-board-page="${board.page - 1}">${icon("next")}</button>
                    <span>${board.page} / ${pages}</span>
                    <button class="icon-btn" aria-label="Pagina successiva" ${board.page === pages ? "disabled" : ""} data-board-page="${board.page + 1}">${icon("next")}</button>
                </div>` : ""}
            </div>`;
    }

    function archiveProblems(c) {
        if (!c.problems.length) return "";
        return `<section class="problems"><h2>${icon("code", 24)} Problemi della gara</h2>
            <div class="panel">${c.problems.map((task, i) => `<div class="problem-line">
                <small>${i + 1}</small><strong>${esc(task.title)}</strong><code>${esc(task.name)}</code>
                ${task.trainingName ? `<a class="link" href="#/training/${encodeURIComponent(task.trainingName)}">Training ${icon("arrow", 16)}</a>` :
                catalog.user?.admin ? `<a href="#/pubblica/${task.id}" class="link">Pubblica nel training</a>` : ""}
            </div>`).join("")}</div></section>`;
    }

    let pollTimer;

    // Keep filters and pagination intact while fetching live scores. Navigating
    // or choosing a different board invalidates all pending callbacks.
    function loadResults(contest, preview = false, number = 1) {
        clearTimeout(pollTimer);
        const target = $("#results");
        const current = ++version;
        const search = preview ? null : $(".search input");
        let index = 0;
        let board;
        let last = "";
        const active = () => current === version && target.isConnected;
        target.innerHTML = '<p class="loading" role="status">Caricamento classifica…</p>';

        function show() {
            if (!board.rows.length) {
                target.innerHTML = empty("Nessun partecipante in classifica");
                return;
            }
            if (preview) {
                target.innerHTML = podiumPage(board);
                return;
            }
            const term = search.value.toLowerCase().trim();
            const matches = board.rows.filter(row => [events.title(row), ...events.names(row)]
                .some(name => name.toLowerCase().includes(term)));
            index = Math.max(0, Math.min(index, Math.ceil(matches.length / pageSize) - 1));
            const start = index * pageSize;
            const rows = matches.slice(start, start + pageSize);
            target.innerHTML = rows.length ? scoreTable(board, rows, false) : empty("Nessun partecipante trovato");
            if (matches.length <= pageSize) return;
            target.insertAdjacentHTML("beforeend", `<div class="pager">
                <button class="btn prev" ${index ? "" : "disabled"}>Precedente</button>
                <span>${start + 1}–${start + rows.length} di ${matches.length}</span>
                <button class="btn next" ${start + rows.length < matches.length ? "" : "disabled"}>Successiva</button></div>`);
            for (const button of target.querySelectorAll(".pager button")) {
                button.onclick = () => {
                    index += button.classList.contains("prev") ? -1 : 1;
                    show();
                    if (target.getBoundingClientRect().top < 0) search.scrollIntoView({block: "center"});
                };
            }
        }

        function details(user) {
            if (board.data) training.player(board.data, user);
            else showBreakdown(board, user);
            modal.insertAdjacentHTML("beforeend", events.names(user).map(name =>
                `<a class="btn profile-link" href="#/profilo/${encodeURIComponent(name)}">
                ${icon("user")}${user.team ? esc(name) : "Vedi profilo pubblico"} ${icon("arrow")}</a>`).join(""));
        }

        target.onclick = event => {
            const player = event.target.closest("[data-player]");
            const pager = event.target.closest("[data-board-page]");
            if (player) details(board.rows.find(row => row.username === player.dataset.player));
            if (pager) loadResults(contest, true, Number(pager.dataset.boardPage));
        };
        if (search) search.oninput = () => {
            index = 0;
            if (board) show();
        };

        async function update() {
            if (!active()) return;
            try {
                const next = contest.aggregate
                    ? await training.board(contest.id, preview, number)
                    : await request(`standings/${contest.id}${preview ? "?view=preview&page=" + number : ""}`);
                if (!active()) return;
                if (contest?.standingsLive && !next.live) return refresh();
                const fingerprint = next.live ? JSON.stringify(next.rows) : null;
                if (last !== fingerprint) {
                    board = next;
                    last = fingerprint;
                    show();
                    if (!preview) {
                        const editor = $("#edit-medals");
                        if (editor && board.rows.length && !board.live) {
                            editor.hidden = false;
                            editor.onclick = () => events.awardEditor(board);
                        }
                        const user = board.rows.find(row => events.names(row).includes(catalog.user?.username));
                        const position = $("#position");
                        position.hidden = !user;
                        if (user) {
                            position.innerHTML = `La tua posizione · ${events.placement("#" + user.rank, user.medal)}`;
                            position.onclick = () => details(user);
                        }
                    }
                }
                target.querySelector(".poll-error")?.remove();
            } catch (error) {
                if (!active()) return;
                if (!board) target.innerHTML = failure(error);
                else if (!$(".poll-error", target)) {
                    target.insertAdjacentHTML("beforeend", '<p class="poll-error" role="status">Aggiornamento in attesa. Riprovo…</p>');
                }
            }
            if (contest?.standingsLive && active()) {
                pollTimer = setTimeout(update, document.hidden ? 15000 : 5000);
            }
        }
        update();
    }

    function standings(id) {
        const contest = boardById(id || "total");
        if (!contest?.aggregate && !contest?.standingsAvailable) {
            page("Classifiche", "", empty("Classifica non disponibile",
                "La classifica sarà visibile all’apertura della gara, se abilitata.",
                '<a class="link" href="#/archivio">Consulta l’archivio</a>'));
            return;
        }
        const label = contest?.standingsLive ? '<span class="badge live">In diretta</span>' : "";
        const summary = {
            total: "Il totale somma training e gare. Il rank dell’account dipende solo dai punti gara.",
            training: "Per ogni problema conta il tuo invio migliore. I punti training servono per la classifica e i badge.",
            competitions: "La somma dei punti di tutte le gare concluse e pubblicate determina il rank dell’account."
        };
        page("Classifiche", "", `<div class="board-tabs">${Object.entries(aggregateBoards).map(([key, title]) =>
            `<a href="#/classifiche/${key}"${key === contest.id ? ' aria-current="page"' : ""}>${title.split(" · ")[0]}</a>`).join("")}
            ${rankings().length ? `<a href="#/classifiche/${rankings()[0].id}"${!contest.aggregate ? ' aria-current="page"' : ""}>Singole gare</a>` : ""}
        </div><div class="filters">
            ${boardPicker(contest)}${searchField("Cerca partecipante")}
            <button type="button" class="btn" hidden id="position"></button>
            ${!contest.aggregate && catalog.user?.admin ? `<button type="button" class="btn primary" hidden id="edit-medals">${icon("medal")} Assegna medaglie</button>` : ""}
        </div>
        <div class="board-title">
            ${!contest.aggregate ? `<a class="link" href="#/gara/${contest.id}">Scheda gara ${icon("external", 16)}</a>
            ${displayLink(contest, "link")}
            <span>${label} ${day(contest.start)} · Punteggi ${contest.rankingMode === "official" ? "ufficiali" : "pubblici"}</span>` :
            `<span>${summary[contest.id]}</span><a class="link" href="#/rank">Rank e badge →</a>`}
        </div><div class="panel" id="results"></div>
        ${contest.aggregate ? "" : archiveProblems(contest)}`);
        document.title = `Classifica ${contest?.title || "training"} · MagiCP`;
        loadResults(contest);
    }

    function tick() {
        const counter = $("#timer");
        if (!counter) return;
        const seconds = Math.max(0, Math.ceil((Number(counter.dataset.time) - now()) / 1000));
        const minutes = Math.floor(seconds / 60);
        const hours = Math.floor(minutes / 60);
        const clock = [hours % 24, minutes % 60, seconds % 60].map(n => String(n).padStart(2, "0")).join(":");
        counter.textContent = (hours >= 24 ? `${Math.floor(hours / 24)}g ` : "") + clock;
    }

    function contestDetail(c) {
        if (!c) return missing();
        const ended = c.status === "ended";
        const dateTime = iso => `${day(iso)} · ${hour(iso)}`;
        const joinable = !c.registered && !c.application && c.registrationOpen;
        const live = c.status === "live";
        const disabled = !ended && !joinable && !c.registered && !c.application;
        const link = `./${encodeURIComponent(c.name)}`;
        const action = c.registered || !catalog.user || disabled
            ? `<a href="${link}" class="btn ${joinable || ended ? "" : "primary"}" ${catalog.user && c.registered ? `data-action="enter" data-id="${c.id}"` : ""}>
                 ${c.registered ? "Entra nella gara" : "Accesso di gara"} ${icon("external")}</a>`
            : "";
        page(c.title, "", `<article class="panel detail">
            ${cover(c)}
            <div class="summary">
                ${badge(c)}
                ${c.registered ? `<span class="joined">${icon("check")} In lista per la gara</span>` : ""}
                ${c.medal ? events.medal(c.medal, true) : ""}
                <dl>
                    <div><dt>Inizio</dt><dd>${dateTime(c.start)}</dd></div>
                    <div><dt>Fine</dt><dd>${dateTime(c.end)}</dd></div>
                    <div><dt>Durata</dt><dd>${duration(c.duration)}</dd></div>
                    <div><dt>Problemi</dt><dd>${c.tasks}</dd></div>
                    <div><dt>Iscritti</dt><dd>${c.participants}</dd></div>
                    ${ended ? "" : `<div><dt>${live ? "Termina tra" : "Inizia tra"}</dt>
                    <dd id="timer" data-time="${Date.parse(live ? c.end : c.start)}"></dd></div>`}
                </dl>
                <p>Orari locali · ${esc(Intl.DateTimeFormat().resolvedOptions().timeZone)}</p>
                ${c.teamSize > 1 ? `<p>Squadre da ${c.teamSize === 2 ? "2" : "2 a " + c.teamSize} persone. Per ogni problema conta il miglior punteggio del team.</p>` : ""}
                ${joinable ? "<p>L’iscrizione richiede l’approvazione di un amministratore.</p>" : ""}
                ${disabled ? "<p>Iscrizioni chiuse. Se hai le credenziali di gara puoi accedere direttamente.</p>" : ""}
                ${ended && !c.standingsAvailable ? "<p>La classifica di questa gara non è pubblicata.</p>" : ""}
                <div class="buttons">
                    ${c.standingsAvailable ? `<a class="btn primary" href="#/classifiche/${c.id}">${icon("trophy")}Vedi classifica</a>` : ""}
                    ${joinable ? `<button class="btn primary" data-action="join" data-id="${c.id}">${c.teamSize > 1 ? "Crea squadra" : "Iscriviti alla gara"} ${icon("arrow")}</button>` : ""}
                    ${displayLink(c)}
                    ${catalog.user?.admin ? `<button class="btn" data-action="banner" data-id="${c.id}">${icon("edit")}Modifica banner</button>` : ""}
                    ${action}
                    ${c.canEnroll ? `<button class="btn" data-action="tournament" data-id="${c.id}">${icon("edit")}Formato e iscrizioni</button>` : ""}
                    ${c.canEnroll && c.teamSize === 1 ? `<button class="btn" data-action="enroll" data-id="${c.id}">${icon("users")}Aggiungi partecipante</button>` : ""}
                </div>
            </div>
        </article><div id="event-panel"></div><div id="applications"></div>
        ${archiveProblems(c)}<a class="link back" href="#/${ended ? "archivio" : "gare"}">Torna ${ended ? "all’archivio" : "alle gare"}</a>`);
        events.eventPanel(c);
        tick();
    }

    function guide() {
        page("Come partecipare", "", `<article class="panel guide">
            <h2>1. Accedi con il tuo account</h2>
            <p>Usa il nome utente e la password di CMS. Se hai ricevuto credenziali specifiche per una gara, scegli “Accesso di gara” nella sua scheda.</p>
            <h2>2. Scegli la gara e iscriviti</h2>
            <p>Invia la richiesta dalla scheda della gara. Nei tornei a squadre invita i compagni per username. Tutti devono accettare dalle <a class="link" href="#/notifiche">notifiche</a>. Quando un amministratore approva l’iscrizione vedrai “In lista per la gara”.</p>
            <h2>3. Invia le soluzioni</h2>
            <p>Entra nell’area di gara. All’inizio della prova potrai leggere i problemi, inviare il codice nei linguaggi consentiti e controllare l’esito di ogni invio. Se la gara ha un timer personale, avvialo solo quando sei pronto.</p>
            <h2>4. Consulta i risultati</h2>
            <p>Puoi seguire la classifica in diretta anche senza iscriverti. Durante la gara i problemi sono riservati ai partecipanti. Dopo la chiusura di tutti i gruppi, trovi risultati e problemi pubblicati nell’archivio.</p>
            <h2>5. Continua ad allenarti</h2>
            <p>Nel <a class="link" href="#/training">training</a> puoi riprovare i problemi pubblicati e ottenere badge. Il tuo <a class="link" href="#/rank">rank</a> cresce con i punti delle gare. Per un confronto con la community, entra nel <a class="link" href="https://discord.gg/cyh2nGuxkN" target="_blank" rel="noopener noreferrer">Discord MagiCP</a>.</p>
            <a class="btn primary" href="#/gare">Esplora le gare ${icon("arrow")}</a>
        </article>`);
    }

    function profile() {
        const {user} = catalog;
        if (!user) {
            page("Impostazioni", "", empty("Accedi per vedere le tue gare", "",
                '<button class="btn primary" data-action="login">Accedi</button>'));
            return;
        }
        const entries = catalog.contests.filter(c => c.registered || c.application);
        page("Impostazioni", "", `<div class="panel profile">
            <div class="account-cover">${profileArt(user.banner)}
                <button class="btn glass" data-action="profile-banner">${icon("edit", 16)}Cambia banner</button>
            </div>
            <button class="portrait" data-action="avatar" aria-label="Cambia immagine">${avatar(user)}<span class="portrait-edit">${icon("edit", 15)}</span></button>
            <div class="personal"><h2>${esc(user.username)} ${adminBadge(user)}</h2>
                <button class="link change-username" data-action="username">${icon("edit", 15)}Cambia username</button>
                <p>${esc(user.firstName)} ${esc(user.lastName)}</p>
                ${user.email ? `<p>${esc(user.email)}</p>` : ""}
            </div>
            <div class="buttons">
                <a class="btn primary" href="#/profilo/${encodeURIComponent(user.username)}">${icon("user")}Profilo pubblico</a>
                <a class="btn" href="#/amici">${icon("users")}Amici</a>
                <a class="btn" href="#/notifiche">${icon("bell")}Notifiche</a>
                <button class="btn" data-action="profile">${icon("edit", 16)}Modifica profilo</button>
                <button class="btn" data-action="password">${icon("lock", 16)}Password</button>
                <button class="text-btn" data-action="logout">${icon("logout")}Esci</button>
            </div>
        </div>
        ${events.showcase(entries)}
        <div id="training-profile"></div>
        <div class="section-title"><h2>${icon("swords", 24)}Le mie gare</h2></div>
        <div class="cards">${entries.map(c => card(c, true)).join("") ||
            empty("Non hai ancora partecipato a una gara", "", '<a class="link" href="#/gare">Esplora le gare</a>')}</div>`);
        training.profile($("#training-profile"));
    }

    function field(name, label, type, value, autocomplete, attrs = "") {
        const input = `<input id="field-${name}" type="${type}" name="${name}" value="${esc(value)}"
            autocomplete="${autocomplete}" ${attrs}>`;
        if (type !== "password") return `<label>${label}${input}</label>`;
        return `<div class="secret-field"><label for="field-${name}">${label}</label>
            <div>${input}<button type="button" class="reveal" aria-label="Mostra password"
                aria-controls="field-${name}">${icon("eye", 19)}</button></div></div>`;
    }

    function openForm(action, contest) {
        const user = catalog.user;
        const signup = action === "register";
        const data = user || {firstName: "", lastName: "", email: ""};
        const names = `<div class="pair">
            ${field("firstName", "Nome", "text", data.firstName, "given-name", "required maxlength=50")}
            ${field("lastName", "Cognome", "text", data.lastName, "family-name", "required maxlength=50")}
            </div>${field("email", "Email (facoltativa)", "email", data.email, "email", "maxlength=50")}`;
        const newPassword = `${field("password", signup ? "Password" : "Nuova password", "password", "",
                "new-password", "required minlength=8 maxlength=50 placeholder='Da 8 a 50 caratteri'")}
            ${field("confirm", "Conferma password", "password", "", "new-password", "required")}`;
        const username = field("username", "Nome utente", "text", "", "username",
            signup ? "required maxlength=50 pattern='[A-Za-z0-9_\\-]+' title='Lettere, numeri, trattini e underscore'" : "required");
        const enrollment = `<input type="hidden" name="contest" value="${esc(contest?.name)}">
            ${catalog.teams.length ? `<label>Squadra<select required name="team"><option value="">Scegli una squadra</option>
                ${catalog.teams.map(team => `<option value="${esc(team.code)}">${esc(team.name)}</option>`).join("")}</select></label>` : ""}`;
        const forms = {
            username: ["Cambia username", action === "username" ? `
                <div class="rename-preview">
                    ${avatar(user)}
                    <div><strong id="new-handle">${esc(user.username)}</strong>
                        <small>Profilo pubblico · ${esc(location.host)}/#/profilo/<bdi id="new-slug">${esc(user.username)}</bdi></small>
                    </div>
                </div>
                ${field("username", "Nuovo username", "text", user.username, "username",
                    'required maxlength="50" pattern="[A-Za-z0-9_\\-]+" autocapitalize="none" spellcheck="false" aria-describedby="handle-help"')}
                <p id="handle-help">Puoi usare lettere A–Z, numeri, trattini e underscore. Il vecchio nome resterà riservato a te.</p>
                ${field("currentPassword", "Password attuale", "password", "", "current-password", "required")}
                <p>Usa il nuovo username al prossimo accesso. Punti, rank e invii restano sul tuo profilo. Se hai una gara aperta, rientra dal portale.</p>
                ` : "", "Salva username"],
            banner: ["Banner della gara", action === "banner" ? bannerFields(contest) : "", "Salva banner"],
            "profile-banner": ["Banner del profilo", action === "profile-banner" ? bannerFields(user, true) : "", "Salva banner"],
            login: ["Accedi a MagiCP", `${username}${field("password", "Password", "password", "", "current-password", "required")}`, "Accedi"],
            register: ["Crea il tuo account", `${username}${names}${newPassword}
                <p>Sei iscritto automaticamente al training. Username, foto e risultati sono pubblici.</p>`, "Registrati"],
            profile: ["Modifica profilo", `${names}${profiles.fields(user)}`, "Salva modifiche"],
            password: ["Cambia password", field("currentPassword", "Password attuale", "password", "",
                "current-password", "required") + newPassword, "Aggiorna password"],
            avatar: ["Foto profilo", `<div class="portrait">${user ? avatar(user) : ""}</div>
                <div class="presets" role="group" aria-label="Avatar MagiCP">
                    ${presets.map((name, i) => `<button type="button" class="avatar sprite tone-${i}"
                        aria-label="${name}" aria-pressed="false" data-preset="${i}"></button>`).join("")}
                </div>
                <label>Oppure carica una foto<input type="file" name="avatar" accept="image/png,image/jpeg,image/webp" required></label>
                <p>PNG, JPEG o WebP fino a 2 MB. La foto viene ritagliata al centro e appare anche in classifica.</p>`, "Salva foto"],
            tournament: [contest ? "Formato e iscrizioni" : "Crea torneo", events.tournamentFields(contest),
                contest ? "Salva impostazioni" : "Crea torneo"],
            invite: ["Invita in squadra", contest ? `<input type="hidden" name="contest" value="${esc(contest.name)}">
                <input type="hidden" name="application" value="${contest.application?.id}">
                <input type="hidden" name="action" value="invite">${events.inviteFields(contest)}` : "", "Invia inviti"],
            join: [contest?.teamSize > 1 ? "Crea squadra" : "Richiedi iscrizione",
                `<p>${esc(contest?.title)} · ${esc(user?.username)}</p>
                ${contest?.teamSize > 1 ? `<input type="hidden" name="contest" value="${esc(contest.name)}">
                    <label>Nome squadra<input name="teamName" maxlength="48" required></label>${events.inviteFields(contest)}` : enrollment}
                <p>La richiesta resterà in attesa dell’approvazione di un amministratore.</p>`,
                contest?.teamSize > 1 ? "Crea squadra e invita" : "Invia richiesta"],
            enroll: ["Aggiungi partecipante", `<p>Iscrivi un account MagiCP a <strong>${esc(contest?.title)}</strong>. Potrà leggere i problemi durante la gara e comparirà in classifica.</p>
                ${field("username", "Nome utente del partecipante", "text", "", "off", "required maxlength=50")}${enrollment}`, "Iscrivi partecipante"],
        };
        const [title, fields, submit] = forms[action];
        const auth = signup || action === "login";
        modal.innerHTML = `${closeButton}
            ${auth ? `<div class="auth-cover" aria-hidden="true"><span>Magi<b>CP</b></span></div>` : ""}
            <h2 id="modal-title">${title}</h2>
            ${auth ? `<p class="auth-text">${signup ? "Partecipa alle gare e inizia ad allenarti." :
                "Ritrova le tue gare, gli invii e i progressi."}</p>` : ""}
            <form method="post" data-endpoint="${action === "invite" ? "applications" : action}">
                ${fields}<p class="error" role="alert" hidden></p>
                <button class="btn primary" type="submit">${submit}${icon(auth ? "arrow" : "check")}</button>
                ${action === "avatar" && user?.avatar ? '<button class="text-btn" type="submit" name="remove" formnovalidate>Rimuovi foto</button>' : ""}
            </form>
            ${signup ? '<button class="link" data-action="login">Hai già un account? Accedi</button>' : ""}
            ${action === "login" && catalog.registrationEnabled ? '<button class="link" data-action="register">Crea un account</button>' : ""}`;
        if (!modal.open) modal.showModal();
        const form = $("form", modal);
        events.suggestFriends(form);
        if (action === "tournament") {
            form.elements.format.onchange = () => {
                const solo = form.elements.format.value === "solo";
                $(".team-options", form).hidden = solo;
                form.elements.namedItem("size").disabled = solo;
            };
            form.elements.format.onchange();
        }
        modal.scrollTop = 0;
        $("form input:not([type=hidden]), form select, form button", modal)?.focus({preventScroll: true});
        if (action === "username") {
            const input = $("#field-username", modal);
            input.oninput = () => {
                $("#new-handle", modal).textContent = input.value || user.username;
                $("#new-slug", modal).textContent = input.value || user.username;
                input.setCustomValidity(input.value === user.username ? "Scegli un nome diverso da quello attuale." :
                    input.validity.patternMismatch ? "Usa solo lettere A–Z, numeri, trattini o underscore." : "");
            };
            input.select();
            input.oninput();
        }
    }

    let previewUrl;
    function clearImage() {
        if (previewUrl) URL.revokeObjectURL(previewUrl);
        previewUrl = null;
    }

    modal.onchange = event => {
        if (event.target.name === "banner") {
            const input = event.target;
            const file = input.files[0];
            input.setCustomValidity("");
            if (!file || file.size > 2 * 1024 * 1024) {
                input.setCustomValidity(file ? "L’immagine non può superare 2 MB." : "Seleziona un’immagine.");
                input.reportValidity();
                return;
            }
            const url = URL.createObjectURL(file);
            selectBanner("upload", url);
            previewUrl = url;
            return;
        }
        if (event.target.name !== "avatar") return;
        $(".presets [aria-pressed=true]", modal)?.setAttribute("aria-pressed", "false");
        event.target.required = true;
        clearImage();
        const file = event.target.files[0];
        const portrait = $(".portrait", modal);
        portrait.innerHTML = avatar(catalog.user);
        event.target.setCustomValidity("");
        if (!file) return;
        if (file.size > 2 * 1024 * 1024) {
            event.target.setCustomValidity("L’immagine non può superare 2 MB.");
            event.target.reportValidity();
            return;
        }
        previewUrl = URL.createObjectURL(file);
        portrait.innerHTML = `<span class="avatar"><img src="${previewUrl}" alt="Anteprima"></span>`;
    };
    modal.onclick = event => {
        const scene = event.target.closest("[data-scene]");
        if (scene) {
            selectBanner(scene.dataset.scene);
            return;
        }
        const reveal = event.target.closest(".reveal");
        if (reveal) {
            const input = reveal.previousElementSibling;
            const show = input.type === "password";
            input.type = show ? "text" : "password";
            reveal.setAttribute("aria-label", show ? "Nascondi password" : "Mostra password");
            reveal.innerHTML = icon(show ? "hidden" : "eye", 19);
            return;
        }
        const button = event.target.closest("[data-preset]");
        if (!button) return;
        clearImage();
        const file = $("input[type=file]", modal);
        file.value = "";
        file.required = false;
        file.setCustomValidity("");
        $(".presets [aria-pressed=true]", modal)?.setAttribute("aria-pressed", "false");
        button.setAttribute("aria-pressed", "true");
        $(".portrait", modal).innerHTML = `<span class="avatar sprite tone-${button.dataset.preset}"></span>`;
    };
    modal.onclose = () => {
        clearImage();
        if (!modal.open) {
            modal.replaceChildren();
            pendingJoin = null;
        }
    };

    modal.onsubmit = async event => {
        event.preventDefault();
        const form = event.target;
        const endpoint = form.dataset.endpoint;
        const values = new FormData(form);
        if (endpoint === "medals") {
            const awards = form.awards();
            if (!awards) return;
            for (const key of [...values.keys()]) if (key.startsWith("award-")) values.delete(key);
            values.set("awards", awards);
        }
        if (endpoint === "tournament") {
            if (values.get("format") === "solo") values.set("size", "1");
            for (const key of ["start", "stop"]) {
                if (values.has(key)) values.set(key, new Date(values.get(key)).toISOString());
            }
        }
        if ((endpoint === "banner" || endpoint === "profile-banner") && values.get("mode") !== "upload") {
            if (values.get("mode") === "current") return modal.close();
            values.delete("banner");
        }
        const selected = $(".presets [aria-pressed=true]", form);
        if (selected) {
            values.delete("avatar");
            values.set("preset", selected.dataset.preset);
        }
        if (event.submitter?.name === "remove") {
            values.delete("avatar");
            values.set("remove", "1");
        }
        const alert = $(".error", form);
        alert.hidden = true;
        const buttons = form.querySelectorAll("button");
        buttons.forEach(b => { b.disabled = true; });
        try {
            if (values.has("confirm") && values.get("password") !== values.get("confirm")) {
                throw new Error("Le password non coincidono.");
            }
            values.delete("confirm");
            const result = await request(endpoint, values);
            const resume = pendingJoin;
            if (result.user) catalog.user = result.user;
            modal.close();
            await loadCatalog();
            draw();
            const c = byId(resume);
            if (result.contestId) location.hash = `#/gara/${result.contestId}`;
            if (c?.registrationOpen && !c.registered && !c.application) {
                pendingJoin = null;
                openForm("join", c);
            } else {
                toast({login: "Accesso effettuato", register: "Account creato", join: "Richiesta inviata · In attesa",
                    tournament: "Torneo salvato", applications: "Inviti inviati", medals: "Medaglie pubblicate",
                    enroll: "Partecipante iscritto", banner: "Banner aggiornato",
                    "profile-banner": "Banner del profilo aggiornato",
                    username: "Username aggiornato",
                    password: "Password aggiornata", profile: "Dati aggiornati", avatar: "Foto aggiornata"}[endpoint]);
            }
        } catch (error) {
            if (!form.isConnected || !modal.open) return showError(error);
            alert.textContent = error.message;
            alert.hidden = false;
        } finally {
            buttons.forEach(b => { b.disabled = false; });
        }
    };

    function missing() {
        page("Pagina non trovata", "", '<a class="link" href="#/">Torna alla home</a>');
    }

    function draw() {
        if (!catalog) return;
        clearTimeout(pollTimer);
        version++;
        const [name, id, scene] = route();
        if (name === "diretta" && byId(id)) {
            clearTimeout(refreshTimer);
            display.open(byId(id), scene);
            return;
        }
        updateHeader();
        drawAccount();
        const active = name === "gara" ? "gare" : ["rank", "pubblica"].includes(name) ? "training" : name;
        for (const link of $("#navigation").children) {
            if (link.hash === `#/${active}`) link.setAttribute("aria-current", "page");
            else link.removeAttribute("aria-current");
        }
        switch (name) {
            case "":
                document.title = "MagiCP · Magistri Competitive Programming";
                home();
                break;
            case "gare": list(false); break;
            case "archivio": list(true); break;
            case "gara": contestDetail(byId(id)); break;
            case "classifiche": standings(id); break;
            case "amici":
            case "notifiche": events.social(name); break;
            case "training":
            case "pubblica":
            case "rank": training.render(name, id); break;
            case "profilo":
                if (id) profiles.render(id);
                else profile();
                break;
            case "guida": guide(); break;
            default: missing();
        }
    }

    function showError(error) {
        const initial = $(".initial");
        if (initial) $(".loading, .empty", initial).outerHTML = failure(error);
        else content.innerHTML = `<div class="wrap inner">${failure(error)}</div>`;
    }

    async function refresh() {
        try {
            await loadCatalog();
            draw();
        } catch (error) {
            showError(error);
        }
    }

    document.addEventListener("click", async event => {
        if (event.target.closest("[data-display]") && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) {
            // Both native fullscreen and audio need the original user gesture.
            display.present();
        }
        const menu = $(".account-menu[open]");
        if (menu && !event.target.closest(".account-menu summary")) menu.open = false;
        const el = event.target.closest("[data-action]");
        if (!event.target.closest(".menu")) {
            $("#navigation").classList.remove("nav-open");
            $(".menu").setAttribute("aria-expanded", "false");
        }
        if (!el) return;
        event.preventDefault();
        const action = el.dataset.action;
        const contest = byId(el.dataset.id);
        try {
            if (action === "close") modal.close();
            else if (action === "refresh") await refresh();
            else if (action === "logout") {
                await request("logout", new FormData());
                catalog.user = null;
                $("#account").replaceChildren();
                location.hash = "#/";
                await refresh();
                toast("Disconnessione effettuata");
            } else if (action === "enter") {
                await request("enter", new URLSearchParams({contest: contest.name}));
                location.assign(el.href);
            } else if (action === "join" && !catalog.user) {
                pendingJoin = contest.id;
                openForm("login");
            } else openForm(action, contest);
        } catch (error) {
            toast(error.message);
            await refresh();
        }
    });
    document.addEventListener("change", event => {
        if (event.target.id !== "board-picker") return;
        if (route()[0] === "") loadResults(boardById(event.target.value), true);
        else location.hash = `#/classifiche/${event.target.value}`;
    });
    window.addEventListener("hashchange", () => {
        if (location.hash === "#content") return;
        modal.close();
        if (display.close() || (["notifiche", "gara", "profilo"].includes(route()[0]) && catalog?.user)) refresh();
        else draw();
        window.scrollTo(0, 0);
        content.focus({preventScroll: true});
    });
    window.addEventListener("pageshow", event => { if (event.persisted) refresh(); });
    $(".skip").onclick = event => {
        event.preventDefault();
        content.focus();
    };
    const display = createContestDisplay({$, content, esc, icon, request, hour, day});
    const training = createTraining({
        $, content, modal, page, closeButton, esc, request, avatar, adminBadge, searchField,
        select, icon, empty, failure, toast, loadCatalog, draw, openForm, currentUser: () => catalog.user
    });
    const events = createEvents({
        $, modal, page, closeButton, esc, request, avatar, icon, empty, failure, toast,
        refresh, byId, cover, currentUser: () => catalog.user, day, drawAccount, catalog: () => catalog
    });
    const profiles = createProfiles({
        content, esc, request, avatar, adminBadge, icon, failure,
        currentUser: () => catalog.user, tier: training.tier, events, byId, cover, profileArt
    });
    $(".theme").innerHTML = icon("sun", 21) + icon("moon", 20);
    $(".menu").innerHTML = icon("menu", 22) + icon("close", 22);
    setInterval(tick, 1000);
    refresh();
}());
