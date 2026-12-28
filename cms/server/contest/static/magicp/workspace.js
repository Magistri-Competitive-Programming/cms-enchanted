// SPDX-License-Identifier: AGPL-3.0-or-later
(function () {
    "use strict";
    const glyphs = {
        clock: 'M12 7v5l3 2 M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0',
        memory: 'M5 5h14v14H5z M9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
        code: 'm7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16',
        chart: 'M4 20v-8h5v8zm5 0V4h6v16zm6 0V9h5v11z',
        book: 'M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14',
        award: 'M19 9a7 7 0 1 1-14 0 7 7 0 1 1 14 0M8 15l-1 7 5-3 5 3-1-7m-7-6 2 2 4-4',
        grid: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
        back: 'M20 12H4m7-7-7 7 7 7',
        message: 'M3 4h18v13H9l-6 4zM7 9h10M7 13h6',
        external: 'M5 19 19 5M7 5h12v12',
        paperclip: 'm20 11-9 9a6 6 0 0 1-8-8l9-9a4 4 0 0 1 6 6l-9 9a2 2 0 0 1-3-3l9-9',
        send: 'm3 10 18-7-7 18-3-8-8-3zm8 3L21 3',
        upload: 'M12 16V3m-6 6 6-6 6 6M4 15v5h16v-5',
        history: 'M3 10a9 9 0 1 1 2 8M3 4v6h6m3-3v5l4 2',
        expand: 'M3 9V3h6m6 0h6v6M3 15v6h6m6 0h6v-6',
        check: 'm4 12 5 5L20 6',
        down: 'm6 9 6 6 6-6'
    };
    function glyph(name) {
        const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        svg.setAttribute("class", "mp-glyph");
        svg.setAttribute("aria-hidden", "true");
        svg.setAttribute("viewBox", "0 0 24 24");
        const path = document.createElementNS(svg.namespaceURI, "path");
        path.setAttribute("d", glyphs[name]);
        svg.append(path);
        return svg;
    }
    function element(tag, cls, label) {
        const node = document.createElement(tag);
        node.className = cls;
        if (label != null) node.textContent = label;
        return node;
    }
    document.querySelectorAll("[data-glyph]").forEach(node => node.prepend(glyph(node.dataset.glyph)));

    function meter(node) {
        const max = Number(node.dataset.max);
        const value = Number(node.dataset.value);
        if (max > 0 && Number.isFinite(value)) {
            node.style.setProperty("--progress", Math.max(0, Math.min(1, value / max)) * 100 + "%");
        }
    }
    document.querySelectorAll(".task_score").forEach(meter);

    function raceScore(item) {
        const score = Number(item.dataset.value);
        const max = Number(item.dataset.max);
        // A zero in the standings also represents problems without any attempt.
        item.classList.toggle("score_100", max > 0 && score >= max);
        item.classList.toggle("score_0_100", score > 0 && score < max);
    }
    document.querySelectorAll("[data-race-score]").forEach(raceScore);

    // Keep the correct heading on narrow screens, including token-based contests
    // that display both the public and total score.
    for (const table of document.querySelectorAll(".submission_list")) {
        const headers = table.querySelectorAll("thead th");
        for (const cell of table.querySelectorAll("tbody td:not(.no_submissions)")) {
            cell.dataset.label = headers[cell.cellIndex].textContent.trim();
        }
    }

    function details(body, row) {
        const results = body.querySelector(".score_details");
        const header = element("div", "result-summary");
        const title = element("div", "");
        title.append(element("strong", "", document.querySelector(".task-header h1").textContent),
            element("small", "", [...row.querySelectorAll(".time, .datetime, .language")]
                .map(cell => cell.textContent.trim()).join(" · ")));
        header.append(title);
        // Only copy scores already visible to this participant.
        row.querySelectorAll(".points-chip").forEach(chip => {
            const score = element("span", chip.parentNode.className);
            score.append(chip.cloneNode(true));
            header.append(score);
        });
        body.prepend(header);
        body.scrollTop = 0;
        if (!results) return;
        const subtasks = results.querySelectorAll(".subtask");
        const heads = [];
        for (const [index, subtask] of subtasks.entries()) {
            const head = subtask.querySelector(".subtask-head");
            const panel = subtask.querySelector(".subtask-body");
            if (!head || !panel) continue;
            panel.id = "subtask-panel-" + index;
            head.setAttribute("role", "button");
            head.setAttribute("aria-controls", panel.id);
            head.setAttribute("aria-expanded", "false");
            head.tabIndex = 0;
            head.append(glyph("down"));
            head.onclick = () => head.setAttribute("aria-expanded", String(subtask.classList.toggle("open")));
            head.onkeydown = e => {
                if (e.key === " " || e.key === "Enter") {
                    e.preventDefault();
                    head.click();
                }
            };
            heads.push(head);
        }
        for (const table of results.querySelectorAll(".testcase-list")) {
            table.classList.add("table");
            const container = table.closest(".subtask")?.querySelector(".subtask-head");
            const strip = element("span", "test-strip");
            const rows = table.querySelectorAll("tbody tr:not(.undefined)");
            let passed = 0;
            for (const test of rows) {
                if (test.classList.contains("correct")) passed++;
                const outcome = test.querySelector("td.outcome");
                if (outcome) {
                    outcome.replaceChildren(element("span", "outcome", outcome.textContent.trim()));
                }
                strip.append(element("i", test.className));
            }
            if (!rows.length) {
                if (container) container.classList.add("no-tests");
                continue;
            }
            strip.setAttribute("aria-hidden", "true");
            const label = table.querySelector("tbody tr.undefined") ? " test visibili" : " test";
            const count = element("span", "test-count", passed + " / " + rows.length + label);
            if (container) {
                container.querySelector(".title").after(strip, count);
            } else {
                const band = element("div", "test-band");
                band.append(count, strip);
                table.before(band);
            }
        }
        if (heads.length > 1) {
            const tools = element("div", "subtask-tools");
            const toggle = element("button", "btn");
            const sync = () => {
                toggle.textContent = heads.every(h => h.getAttribute("aria-expanded") === "true")
                    ? "Comprimi tutto" : "Espandi tutto";
            };
            toggle.type = "button";
            toggle.onclick = () => {
                const expand = heads.some(h => h.getAttribute("aria-expanded") === "false");
                heads.forEach(h => { if (h.getAttribute("aria-expanded") !== String(expand)) h.click(); });
            };
            heads.forEach(h => h.addEventListener("click", sync));
            sync();
            tools.append(element("strong", "", heads.length + " subtask"), toggle);
            results.prepend(tools);
        }
    }
    window.MagiWorkspace = {meter, details, raceScore};

    const statement = document.querySelector(".statement-panel");
    if (statement) {
        const focus = element("button", "btn focus-toggle");
        focus.type = "button";
        focus.title = "Modalità lettura";
        focus.setAttribute("aria-label", focus.title);
        focus.setAttribute("aria-pressed", "false");
        focus.append(glyph("expand"));
        const tools = statement.querySelector(".pdf-tools") || statement.querySelector(".section-tools");
        tools.append(focus);
        const close = () => {
            document.body.classList.remove("reading");
            focus.setAttribute("aria-pressed", "false");
        };
        focus.onclick = () => {
            const active = document.body.classList.toggle("reading");
            focus.setAttribute("aria-pressed", String(active));
        };
        document.addEventListener("keydown", e => { if (e.key === "Escape") close(); });
        window.addEventListener("hashchange", close);
    }

    // Optional accessible alternative for devices without inline PDF support.
    // No HTML or remote resources are accepted from the statement.
    const text = document.querySelector("[data-text-url]");
    if (text) {
        fetch(text.dataset.textUrl, {redirect: "error"}).then(async response => {
            if (!response.ok || response.headers.get("Content-Type")?.includes("text/html")) return;
            const source = await response.text();
            if (!source.trim()) return;
            for (const paragraph of source.split(/\r?\n\r?\n/)) {
                const [first, ...rest] = paragraph.split(/\r?\n/);
                let body = paragraph;
                if (first.startsWith("## ")) {
                    const heading = document.createElement("h3");
                    heading.textContent = first.slice(3);
                    text.append(heading);
                    body = rest.join("\n");
                }
                if (!body) continue;
                const code = body.startsWith("    ");
                const block = document.createElement(code ? "pre" : "p");
                block.textContent = code ? body.replace(/^    /gm, "") : body;
                text.append(block);
            }
            text.hidden = false;
            document.getElementById("statement-viewer").hidden = true;
        }).catch(() => {
            // Leave the standard CMS document available when offline.
        });
    }

    const tabs = document.querySelector(".task-links");
    if (tabs) {
        const links = Array.from(tabs.querySelectorAll('a[href^="#"]'));
        const panes = document.querySelectorAll("[data-pane]");
        function select() {
            const active = links.find(link => link.hash === location.hash) || links[0];
            for (const link of links) {
                if (link === active) link.setAttribute("aria-current", "page");
                else link.removeAttribute("aria-current");
            }
            for (const pane of panes) pane.hidden = pane.id !== active.hash.slice(1);
        }
        // Keep the PDF viewer and the editor mounted when moving between tabs.
        tabs.addEventListener("click", event => {
            const link = event.target.closest("a");
            if (!links.includes(link) || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
            event.preventDefault();
            if (link.hash !== location.hash) history.pushState(null, "", link.hash);
            select();
        });
        window.addEventListener("hashchange", select);
        select();
    }

    // The full-size native input retains keyboard, click and drag/drop support.
    for (const input of document.querySelectorAll("#submit_solution input[type=file]")) {
        const box = input.parentElement;
        box.classList.add("file-zone");
        const caption = element("strong", "");
        const info = element("small", "");
        const update = () => {
            const file = input.files[0];
            caption.textContent = file ? file.name : "Trascina il file qui o selezionalo";
            info.textContent = file ? Math.ceil(file.size / 1024) + " KB · Sostituisci file" : "Sfoglia i file del dispositivo";
            box.classList.toggle("ready", !!file);
        };
        box.append(glyph("upload"), caption, info);
        input.addEventListener("change", update);
        input.form.addEventListener("reset", () => setTimeout(update, 0));
        for (const event of ["dragenter", "dragleave", "drop"]) {
            input.addEventListener(event, () => box.classList.toggle("dragging", event === "dragenter"));
        }
        update();
    }
    for (const button of document.querySelectorAll("#submit_solution [type=submit]")) {
        button.prepend(glyph("send"));
    }

    // Only offer the inline editor when a file can be generated unambiguously.
    // Other tasks keep CMS's original multi-file or zip workflow.
    const files = document.querySelectorAll("#submit_solution input[type=file]");
    const language = document.getElementById("solution-language");
    if (files.length !== 1 || !files[0].name.endsWith(".%l") || !language ||
        !language.options.length || !("onformdata" in document.createElement("form"))) return;
    const file = files[0];
    const form = file.form;
    const upload = file.closest(".control-group");
    file.required = true;
    const extension = () => Object.keys(TASK_LANGUAGES[language.value] || {})[0];
    if (!extension()) return;
    upload.insertAdjacentHTML("beforebegin", `
        <div class="editor-mode">
            <button type="button" class="btn" aria-pressed="true">Carica file</button>
            <button type="button" class="btn" aria-pressed="false">Scrivi codice</button>
        </div>
        <div class="control-group" id="source-entry" hidden>
            <label for="source-code" class="control-label">Codice sorgente</label>
            <div class="code-window"><pre aria-hidden="true" class="line-numbers">1</pre>
            <textarea id="source-code" rows="15" wrap="off" autocomplete="off" autocapitalize="off"
                spellcheck="false" disabled required aria-describedby="editor-note"></textarea></div>
            <span class="code-count"></span>
            <small id="editor-note">La bozza resta solo in questa pagina. Prima di uscire, salvane una copia.</small>
        </div>`);
    const editor = document.getElementById("source-entry");
    const code = document.getElementById("source-code");
    const [uploadMode, codeMode] = form.querySelectorAll(".editor-mode button");
    uploadMode.prepend(glyph("upload"));
    codeMode.prepend(glyph("code"));
    const lines = editor.querySelector(".line-numbers");
    const count = editor.querySelector(".code-count");
    let lastSize = 0;
    function stats() {
        const size = code.value.split("\n").length;
        if (lastSize !== size) {
            lines.textContent = Array.from({length: size}, (_, i) => i + 1).join("\n");
            lastSize = size;
        }
        count.textContent = new Blob([code.value]).size.toLocaleString("it-IT") + " byte";
        lines.scrollTop = code.scrollTop;
    }
    code.addEventListener("scroll", () => { lines.scrollTop = code.scrollTop; });
    code.addEventListener("input", stats);
    form.addEventListener("reset", () => setTimeout(stats, 0));
    stats();
    function toggle(inline) {
        editor.hidden = code.disabled = !inline;
        upload.hidden = file.disabled = inline;
        uploadMode.setAttribute("aria-pressed", String(!inline));
        codeMode.setAttribute("aria-pressed", String(inline));
        if (inline) {
            for (const option of language.options) option.disabled = false;
            code.focus();
        } else {
            file.dispatchEvent(new Event("change"));
        }
    }
    uploadMode.onclick = () => toggle(false);
    codeMode.onclick = () => toggle(true);
    form.addEventListener("formdata", event => {
        if (code.disabled) return;
        const name = file.name.replace(/\.%l$/, extension());
        event.formData.set(file.name, new File([code.value], name, {type: "text/plain"}));
    });
}());
