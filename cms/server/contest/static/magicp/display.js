// SPDX-License-Identifier: AGPL-3.0-or-later
function createContestDisplay(options) {
    "use strict";
    const {$, content, esc, icon, request, hour, day} = options;
    const scenes = {magicp: "MagiCP", befana: "Befana", pasqua: "Pasqua", estate: "Estate", natale: "Natale"};
    const points = new Intl.NumberFormat("it-IT", {maximumFractionDigits: 20});
    const laurel = `<svg aria-hidden="true" viewBox="0 0 20 40" fill="currentColor">
        <path d="M5 11Q3 5 10 1q1 7-5 10M4 20Q-1 16 1 9q6 5 3 11m2 0q-1-7 6-10 0 7-6 10M7 29q-7-2-7-9 7 3 7 9m2-1q-4-6 2-10 2 6-2 10m5 7Q5 36 3 29q7 0 11 6m2-1q-7-3-4-10 6 4 4 10M20 39Q8 40 8 36q7-1 12 3"/>
    </svg>`;
    let audio;
    let muted = false;
    let dispose;

    function defaultScene(contest) {
        const name = `${contest.name} ${contest.title}`;
        if (/befan|epifani/i.test(name)) return "befana";
        if (/pasqu|easter/i.test(name)) return "pasqua";
        if (/estate|estiv|summer/i.test(name)) return "estate";
        if (/natal|xmas|christmas/i.test(name)) return "natale";
        return "magicp";
    }

    function controls() {
        const sound = $("#display-sound");
        if (!sound) return;
        const enabled = !muted && audio?.state === "running";
        sound.innerHTML = enabled ? icon("sound", 20) : icon("muted", 20) + "<span>Attiva audio</span>";
        sound.title = enabled ? "Disattiva audio" : "Attiva audio";
        sound.setAttribute("aria-label", sound.title);
        const full = $("#display-full");
        full.hidden = !document.fullscreenEnabled;
        full.innerHTML = icon(document.fullscreenElement ? "shrink" : "expand", 20);
        full.title = document.fullscreenElement ? "Esci da schermo intero" : "Schermo intero";
        full.setAttribute("aria-label", full.title);
    }

    async function enableSound() {
        try {
            audio ??= new AudioContext();
            audio.onstatechange = controls;
            await audio.resume();
        } catch {
            // The timer is also usable in browsers with audio disabled.
            muted = true;
        }
        controls();
    }

    function present() {
        if (!muted) enableSound();
        if (document.fullscreenEnabled && !document.fullscreenElement) {
            content.requestFullscreen().catch(controls);
        }
    }

    function beep(frequency, length, delay = 0) {
        if (muted || audio?.state !== "running") return;
        const start = audio.currentTime + delay;
        const tone = audio.createOscillator();
        const volume = audio.createGain();
        tone.frequency.value = frequency;
        volume.gain.setValueAtTime(0, start);
        volume.gain.linearRampToValueAtTime(.22, start + .012);
        volume.gain.exponentialRampToValueAtTime(.001, start + length);
        tone.connect(volume).connect(audio.destination);
        tone.start(start);
        tone.stop(start + length);
    }

    function open(contest, scene) {
        if (dispose) return;
        document.title = `${contest.title} · Timer e classifica · MagiCP`;
        document.body.classList.add("projecting");
        content.innerHTML = `<section class="contest-display" aria-labelledby="display-title">
            <canvas aria-hidden="true"></canvas>
            <div class="display-bar">
                ${$(".top .brand").outerHTML}
                <div class="display-tools">
                    <button popovertarget="display-scenes" aria-label="Scegli sfondo" title="Scegli sfondo">
                        ${icon("landscape", 20)}<span>Sfondo</span>
                    </button>
                    <div id="display-scenes" popover>
                        ${Object.entries(scenes).map(([key, name]) =>
                            `<button data-landscape="${key}"><i></i>${name}${icon("check")}</button>`).join("")}
                    </div>
                    <button id="display-sound"></button>
                    <button id="display-full"></button>
                    <a href="#/gara/${contest.id}" aria-label="Torna alla gara" title="Torna alla gara">${icon("close", 22)}</a>
                </div>
            </div>
            <div class="display-stage">
                <h1 id="display-title">${esc(contest.title)}</h1>
                <div class="display-phase" role="status">Sincronizzazione…</div>
                <div class="display-time" role="timer" aria-labelledby="display-title">
                    <small hidden></small><span>––</span><i>:</i><span>––</span><i>:</i><span>––</span>
                </div>
                <div class="display-schedule" hidden>
                    <div class="display-track"><i></i></div>
                    <span>Inizio <b></b></span><span>Fine <b></b></span>
                </div>
                <ol class="display-board" aria-label="Prime cinque posizioni" hidden></ol>
                <p class="display-note" hidden></p>
            </div>
            <div class="display-error" role="status" hidden>Aggiornamento in attesa. Riprovo…</div>
        </section>`;
        const root = $(".contest-display");
        const scenesMenu = $("#display-scenes");
        function chooseScene(key) {
            root.dataset.landscape = key;
            for (const button of scenesMenu.children) {
                button.setAttribute("aria-pressed", String(button.dataset.landscape === key));
            }
        }
        chooseScene(Object.hasOwn(scenes, scene) ? scene : defaultScene(contest));
        scenesMenu.onclick = event => {
            const choice = event.target.closest("button");
            if (!choice) return;
            chooseScene(choice.dataset.landscape);
            history.replaceState(null, "", `#/diretta/${contest.id}/${choice.dataset.landscape}`);
            scenesMenu.hidePopover();
        };
        $("#display-sound").onclick = () => {
            muted = !muted && audio?.state === "running";
            if (!muted) enableSound();
            controls();
        };
        $("#display-full").onclick = () => {
            if (document.fullscreenElement) document.exitFullscreen();
            else present();
        };
        controls();
        document.addEventListener("fullscreenchange", controls);
        const stopSky = animateDisplaySky($("canvas", root));

        const schedule = $(".display-schedule");
        const clock = $(".display-time");
        const digits = clock.querySelectorAll("span");
        const days = $("small", clock);
        const phaseLabel = $(".display-phase");
        const board = $(".display-board");
        const note = $(".display-note");
        const error = $(".display-error");
        let start, end, offset, phase, seconds, lastBoard;
        let pollTimer, fetching = false;
        const controller = new AbortController();
        const now = () => Date.now() + offset;

        function updateBoard(data) {
            const rows = data.rows;
            const message = phase === "upcoming" ? "In attesa dell’inizio della gara" :
                data.rankingMode === "disabled" ? "Classifica non pubblicata" : "Nessun partecipante in classifica";
            const fingerprint = rows.length ? JSON.stringify(rows) : message;
            if (lastBoard === fingerprint) return;
            lastBoard = fingerprint;
            board.hidden = !rows.length;
            note.hidden = !!rows.length;
            note.textContent = message;
            board.innerHTML = rows.map((row, i) => `<li data-rank="${row.rank}">
                <span class="display-rank">${i < 3 ? laurel : ""}${row.rank}${i < 3 ? laurel : ""}</span>
                <bdi title="${esc(row.name)}">${esc(row.name)}</bdi>
                <strong>${points.format(row.total)} <small>pt</small></strong>
            </li>`).join("");
        }

        // Derive every tick from the public deadline, even after a tab was suspended.
        function tick() {
            if (start === undefined) return;
            const time = now();
            const next = time < start ? "upcoming" : time < end ? "live" : "ended";
            const left = Math.max(0, Math.ceil(((next === "upcoming" ? start : end) - time) / 1000));
            if (next === phase && seconds === left) return;
            if (phase && next !== phase) {
                if (next === "ended") {
                    beep(880, .45);
                    beep(880, 1.4, .45);
                } else if (next === "live") beep(880, .85);
                if (phase === "upcoming") note.hidden = true;
                poll();
            } else if (next === "live" && left <= 3 && left < seconds) {
                beep(660, .25);
            }
            if (next !== phase) {
                phase = root.dataset.phase = next;
                phaseLabel.textContent = {upcoming: "Inizia tra", live: "Tempo rimanente", ended: "Gara conclusa"}[phase];
            }
            seconds = left;
            root.classList.toggle("urgent", phase === "live" && seconds <= 300);
            days.hidden = seconds < 86400;
            const n = Math.floor(seconds / 86400);
            days.textContent = n + (n === 1 ? " giorno" : " giorni");
            const values = [Math.floor(seconds / 3600) % 24, Math.floor(seconds / 60) % 60, seconds % 60];
            digits.forEach((element, i) => { element.textContent = String(values[i]).padStart(2, "0"); });
            const elapsed = (time - start) / Math.max(1, end - start);
            $(".display-track i", root).style.transform = `scaleX(${Math.min(1, Math.max(0, elapsed))})`;
        }

        function sync(data, sent) {
            offset = Date.parse(data.now) - (sent + Date.now()) / 2;
            if (start !== Date.parse(data.start) || end !== Date.parse(data.end)) {
                start = Date.parse(data.start);
                end = Date.parse(data.end);
                const showDate = day(start) !== day(end) || day(start) !== day(now());
                const formatTime = time => (showDate ? day(time) + " · " : "") + hour(time);
                $("span:first-of-type b", schedule).textContent = formatTime(start);
                $("span:last-of-type b", schedule).textContent = formatTime(end);
                schedule.hidden = false;
                seconds = undefined;
            }
            $("#display-title").textContent = data.title;
            tick();
            updateBoard(data);
        }

        async function poll() {
            if (fetching || controller.signal.aborted) return;
            fetching = true;
            clearTimeout(pollTimer);
            let delay = 5000;
            const sent = Date.now();
            try {
                const signal = AbortSignal.any
                    ? AbortSignal.any([controller.signal, AbortSignal.timeout(12000)]) : controller.signal;
                const data = await request(`standings/${contest.id}?view=display`, null, signal);
                if (controller.signal.aborted) return;
                sync(data, sent);
                error.hidden = true;
                // Allow the last submissions to finish grading after the buzzer.
                if (!data.live && (phase === "upcoming" || now() - end > 60000)) delay = 30000;
            } catch {
                error.hidden = false;
            } finally {
                fetching = false;
            }
            if (!controller.signal.aborted) {
                pollTimer = setTimeout(poll, document.hidden ? Math.max(15000, delay) : delay);
            }
        }

        function resume() {
            if (!document.hidden) {
                tick();
                poll();
            }
        }
        const clockTimer = setInterval(tick, 150);
        document.addEventListener("visibilitychange", resume);
        poll();
        dispose = () => {
            controller.abort();
            clearTimeout(pollTimer);
            clearInterval(clockTimer);
            document.removeEventListener("visibilitychange", resume);
            document.removeEventListener("fullscreenchange", controls);
            stopSky();
            if (document.fullscreenElement === content) document.exitFullscreen();
            if (audio) {
                audio.onstatechange = null;
                audio.close();
                audio = null;
            }
            document.body.classList.remove("projecting");
            root.remove();
        };
    }

    function close() {
        if (!dispose) return false;
        dispose();
        dispose = null;
        return true;
    }

    return {open, close, present};
}
