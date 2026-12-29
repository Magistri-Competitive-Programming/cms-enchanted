// SPDX-License-Identifier: AGPL-3.0-or-later
function createProfiles(options) {
    "use strict";
    const {content, esc, request, avatar, adminBadge, icon, failure, currentUser, tier} = options;
    const networks = {
        github: ["GitHub", '<path d="M8 21v-3q-4 1-5-3m5 3 1-2c-5-1-7-5-4-9l-.2-4Q7 3 9 5q3-1 6 0 2-2 4.2-2L19 7c3 4 1 8-4 9l1 2v3"/>'],
        instagram: ["Instagram", '<rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17.5" cy="6.5" r=".5"/>'],
        olinfo: ["Training Olinfo", '<path d="m7 7-5 5 5 5m10-10 5 5-5 5m-3-13-4 16"/>'],
        youtube: ["YouTube", '<rect x="2" y="5" width="20" height="14" rx="4"/><path d="m10 9 5 3-5 3Z"/>'],
        codeforces: ["Codeforces", '<path d="M3 19V9h4v10Zm7 0V4h4v15Zm7 0v-7h4v7Z"/>'],
        discord: ["Discord", '<path d="M8 5a8 8 0 0 0-3.5 1.5Q2 11 2 17l5 2 1.5-2q3.5 1 7 0l1.5 2 5-2q0-6-2.5-10.5A8 8 0 0 0 16 5l-1 1q-3-.6-6 0Z"/><circle cx="8.5" cy="12" r="1"/><circle cx="15.5" cy="12" r="1"/>']
    };
    const number = value => value.toLocaleString("it-IT", {maximumFractionDigits: 12});
    const dateLabel = new Intl.DateTimeFormat("it-IT", {
        timeZone: "UTC", day: "numeric", month: "short", year: "numeric"
    });
    const quantity = (n, singular, plural) => `${number(n)} ${n === 1 ? singular : plural}`;
    const place = rank => rank ? `#${number(rank)}` : "—";

    function networkIcon(key) {
        return `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
            stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${networks[key][1]}</svg>`;
    }

    function fields(user) {
        return `<fieldset class="player-fields"><legend>Profilo pubblico</legend>
            <p>La bio e gli username sono facoltativi e visibili a tutti.</p>
            <label>Bio<textarea name="bio" rows="3" maxlength="500"
                placeholder="Cosa ti piace programmare?">${esc(user?.bio || "")}</textarea></label>
            <div class="player-inputs">${Object.keys(networks).map(key =>
                `<label><span>${networkIcon(key)}${networks[key][0]}</span>
                <input type="text" name="${key}" value="${esc(user?.socials?.[key] || "")}"
                    autocomplete="off" autocapitalize="none" spellcheck="false"
                    placeholder="@username" maxlength="50"></label>`).join("")}</div>
            </fieldset>`;
    }

    function portrait(data) {
        return `<div class="player-portrait">
            ${avatar(data)}
            <svg viewBox="0 0 152 152" aria-hidden="true" fill="none">
                <defs>
                    <linearGradient id="portrait-ring" x1="0" y1="0" x2="1" y2="1">
                        <stop stop-color="#fff5c3"/><stop offset=".35" stop-color="#f0beff"/>
                        <stop offset=".7" stop-color="#8551e5"/><stop offset="1" stop-color="#8ae6ff"/>
                    </linearGradient>
                    <path id="portrait-star" d="M0-12 3-3 12 0 3 3 0 12-3 3-12 0-3-3Z"/>
                </defs>
                <circle cx="76" cy="76" r="63" stroke="url(#portrait-ring)" stroke-width="2.5"/>
                <circle cx="76" cy="76" r="69" stroke="#dac6ff" stroke-opacity=".48" stroke-dasharray="2 6" />
                <use href="#portrait-star" x="30" y="30" fill="#ffe991"/>
                <use href="#portrait-star" x="126" y="117" fill="#eedfff"/>
                <use href="#portrait-star" transform="translate(137 100) scale(.5)" fill="#b0edff"/>
            </svg>
        </div>`;
    }

    function identity(data) {
        const {competitions, training} = data;
        const own = data.username === currentUser()?.username;
        const next = data.tiers.find(t => t.points > competitions.points);
        const social = Object.keys(networks).filter(key => data.socials[key]).map(key =>
            `<span>${networkIcon(key)}${networks[key][0]} <bdi>@${esc(data.socials[key])}</bdi></span>`).join("");
        const podiums = data.history.filter(event => event.rank && event.rank <= 3).length;
        return `<header class="panel player-head">
            <div class="player-banner">
                ${options.profileArt?.(data.banner) || ""}
                ${portrait(data)}
                <div class="player-name">
                    <div>${tier(data.tier)} ${adminBadge(data)}</div>
                    <h1><bdi>${esc(data.username)}</bdi></h1>
                    <a href="#/rank">${next
                        ? `<progress aria-label="Verso ${esc(next.name)}" value="${competitions.points}" max="${next.points}"></progress>
                           <span>${number(next.points - competitions.points)} pt gara per <strong>${esc(next.name)}</strong> ${icon("next", 14)}</span>`
                        : "Rank massimo raggiunto"}</a>
                </div>
                ${own ? `<a href="#/profilo" class="btn glass">${icon("edit", 16)} Impostazioni</a>` : options.events?.profileAction(data) || ""}
            </div>
            ${data.bio || social ? `<div class="player-about">
                ${data.bio ? `<p dir="auto">${esc(data.bio)}</p>` : ""}
                ${social ? `<div class="player-social">${social}</div>` : ""}
            </div>` : ""}
            <div class="player-stats">
                ${standing("competitions", "Punti gare", "trophy", competitions)}
                ${standing("training", "Punti training", "code", training)}
                <div><span>${icon("swords")} Gare disputate</span><strong>${number(competitions.count)}</strong></div>
                <div><span>${icon("medal")} Podi</span><strong>${number(podiums)}</strong></div>
            </div></header>`;
    }

    function standing(id, title, symbol, row) {
        return `<a href="#/classifiche/${id}"><span>${icon(symbol)}${title}${icon("external", 14)}</span>
            <strong>${number(row.points)}</strong>
            <small>${row.rank ? `${place(row.rank)} su ${number(row.participants)}` : "Non in classifica"}</small></a>`;
    }

    // Work in UTC from the server's date, even across daylight saving time changes.
    function activity(data) {
        const last = Date.parse(data.today);
        const day = 86400000;
        const first = last - 364 * day;
        const offset = (new Date(first).getUTCDay() + 6) % 7;
        const counts = new Map(data.activity.map(x => [x.date, x.count]));
        const total = data.activity.reduce((n, d) => n + d.count, 0);
        const cells = Array(offset).fill("<span></span>");
        const months = Array(53).fill("");
        for (let i = 0; i < 365; i++) {
            const date = new Date(first + i * day);
            const count = counts.get(date.toISOString().slice(0, 10)) || 0;
            const week = Math.floor((i + offset) / 7) + 1;
            if (date.getUTCDate() === 1 && week < 52) {
                const month = date.toLocaleString("it-IT", {month: "short", timeZone: "UTC"});
                months[week - 1] = month;
            }
            const label = `${dateLabel.format(date)} · ${quantity(count, "invio", "invii")}`;
            const level = count >= 10 ? 4 : count >= 5 ? 3 : count >= 2 ? 2 : count;
            cells.push(`<i class="activity-${level}" title="${label}"></i>`);
        }
        const summary = `${quantity(total, "invio", "invii")} in ${quantity(counts.size, "giorno", "giorni")}`;
        return `<section class="panel player-activity">
            <h2>${icon("calendar", 22)} Attività <small>Ultimi 365 giorni</small></h2>
            <div class="player-calendar" tabindex="0" role="group" aria-label="Attività giornaliera in UTC">
                <div class="player-dates" aria-hidden="true">
                    <div class="player-months">${months.map(m => `<span>${m}</span>`).join("")}</div>
                    <div class="player-weekdays"><span>lun</span><span>mer</span><span>ven</span><span>dom</span></div>
                    <div class="player-days">${cells.join("")}</div>
                </div>
            </div>
            <div class="player-key">
                <span data-summary="${summary}" aria-live="polite">${summary}</span>
                <span aria-hidden="true">Meno <i></i><i class="activity-1"></i><i class="activity-2"></i><i class="activity-3"></i><i class="activity-4"></i> Più</span>
            </div></section>`;
    }

    function trainingStats({byDifficulty, solved, attempted, total, badges}) {
        const peak = Math.max(1, ...byDifficulty.map(d => d.total));
        return `<section class="panel player-practice">
            <h2>${icon("code", 22)} Training <a href="#/training" class="link">Problemi ${icon("arrow", 16)}</a></h2>
            <div class="player-practice-totals"><span><strong>${solved}</strong> / ${total} risolti</span><span>${attempted} tentati</span></div>
            <div class="player-bars" role="list" aria-label="Problemi risolti per difficoltà">
                ${byDifficulty.map(d => {
                    const title = `Difficoltà ${d.difficulty} · ${d.solved} su ${d.total} risolti`;
                    return `<div role="listitem" aria-label="${title}" title="${title}">
                        <svg viewBox="0 0 1 ${peak}" preserveAspectRatio="none" aria-hidden="true">
                            <rect y="${peak - d.total}" width="1" height="${d.total}" fill="var(--border)"/>
                            <rect y="${peak - d.solved}" width="1" height="${d.solved}" fill="currentColor"/>
                        </svg>
                        ${d.difficulty}</div>`;
                }).join("")}
            </div>
            <div class="player-legend"><span>Risolti</span><span>Disponibili</span><span>Difficoltà</span></div>
            ${badges.length ? `<a class="player-awards" href="#/rank">${badges.map(b =>
                `<span class="award">${icon("medal", 15)} ${esc(b)}</span>`).join("")}</a>` : ""}
        </section>`;
    }

    function trend(history, points) {
        const values = [0];
        for (const race of history.slice().reverse()) values.push(values.at(-1) + race.points);
        const max = Math.max(...values, 1);
        const coords = values.map((value, i) => `${1000 * i / history.length},${92 - 84 * value / max}`).join(" ");
        return `<div class="player-chart">
            <p>Punti gara cumulativi <strong>${number(points)} pt</strong></p>
            <svg viewBox="0 0 1000 100" preserveAspectRatio="none" role="img"
                 aria-label="Progressione da zero a ${number(points)} punti gara">
                <defs><linearGradient id="playerFill" x2="0" y2="1">
                    <stop stop-color="currentColor" stop-opacity=".35"/>
                    <stop offset="1" stop-color="currentColor" stop-opacity=".02"/>
                </linearGradient></defs>
                <polygon points="${coords} 1000,100 0,100" fill="url(#playerFill)"/>
                <polyline points="${coords}" stroke="currentColor" fill="none" stroke-width="3"
                    stroke-linejoin="round" vector-effect="non-scaling-stroke"/>
            </svg>
        </div>`;
    }

    function raceResult(race) {
        const contest = options.byId?.(race.id);
        const art = contest && options.cover ? options.cover(contest) : "";
        return `<a class="player-race" href="#/classifiche/${encodeURIComponent(race.id)}">
            <div class="player-race-title">${art}
                <div><strong>${esc(race.title)}</strong>
                <small>${dateLabel.format(new Date(race.date))}${race.team ? " · " + esc(race.team) : ""}</small></div>
            </div>
            <div class="player-prize">${options.events?.medal(race.medal, true) || ""}</div>
            <div class="player-place"><strong>${options.events?.placement(place(race.rank), race.medal) ?? place(race.rank)}</strong> <small>su ${race.participants}</small></div>
            <strong>${number(race.points)} pt</strong>${icon("next")}
        </a>`;
    }

    function contests(data) {
        const history = data.history;
        return `<section class="panel player-history"><h2>${icon("trophy", 22)} Storico gare
            <a href="#/archivio" class="link">Archivio ${icon("arrow", 16)}</a></h2>
            ${history.length ? trend(history, data.competitions.points) + history.map(raceResult).join("") :
                "<p>Ancora nessun risultato nelle gare concluse.</p>"}
        </section>`;
    }

    async function render(id) {
        document.title = "Profilo · MagiCP";
        const target = document.createElement("article");
        target.className = "wrap player-page";
        target.innerHTML = '<p class="loading" role="status">Caricamento profilo…</p>';
        content.replaceChildren(target);
        try {
            const data = await request(`profile/${encodeURIComponent(decodeURIComponent(id))}`);
            if (!target.isConnected) return;
            document.title = `${data.username} · MagiCP`;
            target.innerHTML = `${identity(data)}${options.events?.showcase(data.history) || ""}${activity(data)}${trainingStats(data.training)}${contests(data)}`;
            const grid = target.querySelector(".player-calendar");
            grid.scrollLeft = grid.scrollWidth;
            const label = target.querySelector("[data-summary]");
            grid.addEventListener("pointerover", event => {
                label.textContent = event.target.title || label.dataset.summary;
            });
            grid.addEventListener("pointerleave", () => { label.textContent = label.dataset.summary; });
        } catch (error) {
            target.innerHTML = failure(error);
        }
    }

    return {fields, render};
}
