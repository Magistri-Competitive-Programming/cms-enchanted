// SPDX-License-Identifier: AGPL-3.0-or-later
(function () {
    "use strict";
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

    // Only offer the inline editor when a file can be generated unambiguously.
    // Other tasks keep CMS's original multi-file or zip workflow.
    const files = document.querySelectorAll("#submit_solution input[type=file]");
    const language = document.getElementById("solution-language");
    if (files.length !== 1 || !files[0].name.endsWith(".%l") || !language ||
        !language.options.length || !("onformdata" in document.createElement("form"))) return;
    const file = files[0];
    const form = file.form;
    const upload = file.closest(".control-group");
    const extension = () => Object.keys(TASK_LANGUAGES[language.value] || {})[0];
    if (!extension()) return;
    upload.insertAdjacentHTML("beforebegin", `
        <div class="editor-mode">
            <button type="button" class="btn" aria-pressed="true">Carica file</button>
            <button type="button" class="btn" aria-pressed="false">Scrivi codice</button>
        </div>
        <div class="control-group" id="source-entry" hidden>
            <label for="source-code" class="control-label">Codice sorgente</label>
            <textarea id="source-code" rows="15" wrap="off" autocomplete="off" autocapitalize="off"
                spellcheck="false" disabled required aria-describedby="editor-note"></textarea>
            <small id="editor-note">La bozza resta solo in questa pagina. Prima di uscire, salvane una copia.</small>
        </div>`);
    const editor = document.getElementById("source-entry");
    const code = document.getElementById("source-code");
    const [uploadMode, codeMode] = form.querySelectorAll(".editor-mode button");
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
