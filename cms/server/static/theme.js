(function () {
    "use strict";
    var root = document.documentElement;
    var systemTheme = window.matchMedia("(prefers-color-scheme: dark)");
    var preference;
    try { preference = localStorage.getItem("cms-theme"); } catch (error) {}

    function applyTheme() {
        var theme = preference || root.dataset.defaultTheme || (systemTheme.matches ? "dark" : "light");
        root.dataset.theme = theme;
        document.querySelectorAll("[data-theme-toggle]").forEach(function (button) {
            button.setAttribute("aria-pressed", String(theme === "dark"));
        });
    }

    applyTheme();
    systemTheme.addEventListener("change", applyTheme);
    document.addEventListener("DOMContentLoaded", function () {
        applyTheme();
        document.querySelectorAll("[data-theme-toggle]").forEach(function (button) {
            button.addEventListener("click", function () {
                preference = root.dataset.theme === "dark" ? "light" : "dark";
                try { localStorage.setItem("cms-theme", preference); } catch (error) {}
                applyTheme();
            });
        });
        document.querySelectorAll("[data-nav-toggle]").forEach(function (button) {
            var menu = document.getElementById(button.dataset.navToggle);
            button.setAttribute("aria-controls", menu.id);
            button.addEventListener("click", function () {
                var open = menu.classList.toggle("nav-open");
                button.setAttribute("aria-expanded", String(open));
            });
        });
        document.querySelectorAll("#sidebar a.menu_link").forEach(function (link) {
            if (link.pathname === location.pathname) link.setAttribute("aria-current", "page");
        });
    });
    root.classList.add("js");
}());
