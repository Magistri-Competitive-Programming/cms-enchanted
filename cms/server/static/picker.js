// SPDX-License-Identifier: AGPL-3.0-or-later
(function () {
    "use strict";

    // Keep the original selects as the source for CMS form submission, language
    // filtering, validation and reset. Only the visible control is replaced.
    const controls = new WeakMap();
    let serial = 0;
    let active;

    function element(tag, className, value) {
        const node = document.createElement(tag);
        node.className = className;
        if (value) node.textContent = value;
        return node;
    }

    function caption(container, option) {
        if (option?.hasAttribute("data-live")) {
            container.append(element("span", "mp-live", "Live"));
        }
        container.append(element("span", "mp-caption", option?.label || "—"));
    }

    function close() {
        if (!active) return;
        const {button, list} = active;
        active = null;
        list.remove();
        button.setAttribute("aria-expanded", "false");
        button.removeAttribute("aria-controls");
        button.removeAttribute("aria-activedescendant");
    }

    function position() {
        if (!active) return;
        const {button, list} = active;
        const rect = button.getBoundingClientRect();
        const width = document.documentElement.clientWidth;
        const height = document.documentElement.clientHeight;
        if (rect.bottom < 0 || rect.top > height || !rect.width) return close();
        const above = rect.top - 14;
        const below = height - rect.bottom - 14;
        const up = below < Math.min(list.scrollHeight, 300) && above > below;
        list.style.width = `${Math.min(width - 20, Math.max(rect.width, 226))}px`;
        list.style.maxHeight = `${Math.min(352, Math.max(70, up ? above : below))}px`;
        list.style.left = `${Math.max(10, Math.min(rect.left, width - list.offsetWidth - 10))}px`;
        list.style.top = `${up ? rect.top - list.offsetHeight - 6 : rect.bottom + 6}px`;
        list.classList.toggle("mp-up", up);
    }

    function highlight(item, scroll = true) {
        if (!item || !active) return;
        active.item?.classList.remove("mp-focus");
        active.item = item;
        item.classList.add("mp-focus");
        active.button.setAttribute("aria-activedescendant", item.id);
        if (!scroll) return;
        const {list} = active;
        if (item.offsetTop < list.scrollTop) list.scrollTop = item.offsetTop - 5;
        else if (item.offsetTop + item.offsetHeight > list.scrollTop + list.clientHeight) {
            list.scrollTop = item.offsetTop + item.offsetHeight - list.clientHeight + 5;
        }
    }

    function choose(item) {
        if (!active || !item || item.hasAttribute("aria-disabled")) return;
        const {select, button} = active;
        close();
        button.focus({preventScroll: true});
        const index = Number(item.dataset.index);
        if (select.disabled || select.selectedIndex === index) return;
        select.selectedIndex = index;
        select.dispatchEvent(new Event("input", {bubbles: true}));
        select.dispatchEvent(new Event("change", {bubbles: true}));
    }

    function open(control) {
        const {select, button} = control;
        close();
        if (select.disabled) return;
        const list = element("div", "mp-list");
        list.id = `mp-list-${++serial}`;
        list.setAttribute("role", "listbox");
        list.setAttribute("aria-label", button.getAttribute("aria-label"));
        const items = [];
        let group;
        for (const option of select.options) {
            const parent = option.parentElement;
            if (option.hidden || parent.tagName === "OPTGROUP" && parent.hidden) continue;
            if (parent.tagName === "OPTGROUP" && parent !== group) {
                group = parent;
                list.append(element("div", "mp-group", group.label));
            }
            const item = element("div", "mp-option");
            item.id = `${list.id}-${option.index}`;
            item.dataset.index = option.index;
            item.setAttribute("role", "option");
            item.setAttribute("aria-selected", String(option.selected));
            if (option.disabled || parent.disabled) item.setAttribute("aria-disabled", "true");
            else items.push(item);
            caption(item, option);
            list.append(item);
        }
        if (!items.length) return;
        active = {select, button, list, items, query: "", typedAt: 0};
        // Mount outside scrolling panels, inside a modal's focus boundary.
        (button.closest("dialog") || document.body).append(list);
        if (list.showPopover) {
            list.setAttribute("popover", "manual");
            list.showPopover();
        }
        button.setAttribute("aria-controls", list.id);
        button.setAttribute("aria-expanded", "true");
        position();
        highlight(items.find(item => item.getAttribute("aria-selected") === "true") || items[0]);
        list.onmousedown = event => event.preventDefault();
        list.onpointermove = event => {
            if (event.pointerType === "touch") return;
            highlight(event.target.closest(".mp-option:not([aria-disabled])"), false);
        };
        list.onclick = event => choose(event.target.closest(".mp-option"));
    }

    function keyboard(control, event) {
        const {key} = event;
        if (event.ctrlKey || event.metaKey || event.altKey) return;
        const expanded = active?.button === control.button;
        if (key === "Tab") return close();
        if (key === "Escape" && expanded) {
            event.preventDefault();
            event.stopPropagation();
            return close();
        }
        if (key === "Enter" || key === " ") {
            event.preventDefault();
            if (expanded) choose(active.item);
            else open(control);
            return;
        }
        if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(key) && key.length !== 1) return;
        event.preventDefault();
        if (!expanded) open(control);
        if (!active) return;
        const {items, item, select} = active;
        const index = items.indexOf(item);
        if (key === "Home") highlight(items[0]);
        else if (key === "End") highlight(items.at(-1));
        else if (key === "ArrowDown") highlight(items[index + 1]);
        else if (key === "ArrowUp") highlight(items[index - 1]);
        else {
            const now = performance.now();
            active.query = (now - active.typedAt < 700 ? active.query : "") + key.toLocaleLowerCase();
            active.typedAt = now;
            highlight(items.find(entry =>
                select.options[Number(entry.dataset.index)].label.toLocaleLowerCase().startsWith(active.query)));
        }
    }

    function enhance(select) {
        if (controls.has(select) || select.multiple || select.size > 1) return;
        const button = element("button", "mp-picker");
        const label = select.labels?.[0]?.firstChild?.textContent.trim();
        button.type = "button";
        button.setAttribute("role", "combobox");
        button.setAttribute("aria-label", select.getAttribute("aria-label") || label ||
            select.title || select.name.replaceAll("_", " ") || "Seleziona");
        button.setAttribute("aria-haspopup", "listbox");
        button.setAttribute("aria-expanded", "false");
        select.after(button);
        select.hidden = true;
        select.classList.add("mp-source");

        function sync() {
            if (active?.select === select) close();
            button.disabled = select.disabled || !select.options.length;
            button.setAttribute("aria-required", String(select.required));
            if (select.validity.valid) button.removeAttribute("aria-invalid");
            button.replaceChildren();
            caption(button, select.selectedOptions[0]);
        }
        const control = {select, button, sync};
        controls.set(select, control);
        button.onclick = () => active?.button === button ? close() : open(control);
        button.onkeydown = event => keyboard(control, event);
        select.addEventListener("change", sync);
        select.addEventListener("input", sync);
        select.addEventListener("invalid", event => {
            event.preventDefault();
            button.setAttribute("aria-invalid", "true");
            button.focus();
            open(control);
        });
        select.addEventListener("click", event => {
            // Forward a click on a linked label to the visible control.
            event.preventDefault();
            button.focus();
        });
        new MutationObserver(sync).observe(select, {
            subtree: true, childList: true, characterData: true,
            attributeFilter: ["disabled", "selected", "label", "required", "hidden"]
        });
        sync();
    }

    document.addEventListener("pointerdown", event => {
        if (active && !active.list.contains(event.target) && !active.button.contains(event.target)) close();
    }, true);
    document.addEventListener("focusin", event => {
        if (active && event.target !== active.button && !active.list.contains(event.target)) close();
    });
    document.addEventListener("reset", event => {
        const form = event.target;
        setTimeout(() => form.querySelectorAll("select").forEach(s => controls.get(s)?.sync()), 0);
    });
    document.addEventListener("close", close, true);
    document.addEventListener("scroll", event => {
        if (active && event.target !== active.list) position();
    }, true);
    window.addEventListener("resize", position);
    window.addEventListener("pagehide", close);
    window.addEventListener("pageshow", () => document.querySelectorAll("select").forEach(s => controls.get(s)?.sync()));
    document.querySelectorAll("select").forEach(enhance);
    new MutationObserver(records => {
        if (active && !active.button.isConnected) close();
        for (const record of records) {
            for (const node of record.addedNodes) {
                if (node.nodeType !== Node.ELEMENT_NODE) continue;
                if (node.matches("select")) enhance(node);
                else node.querySelectorAll("select").forEach(enhance);
            }
        }
    }).observe(document.body, {subtree: true, childList: true});
}());
