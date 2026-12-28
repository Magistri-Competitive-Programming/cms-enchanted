// SPDX-License-Identifier: AGPL-3.0-or-later
const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {resolve} = require("node:path");
const test = require("node:test");
const {runInNewContext} = require("node:vm");

const script = resolve(__dirname, "../../../../cms/server/contest/static/magicp/profile.js");
const source = readFileSync(script, "utf8");

function profile(changes = {}) {
    const target = {isConnected: true, querySelector: () => ({addEventListener() {}})};
    const createProfiles = runInNewContext(source + "\ncreateProfiles", {document: {createElement: () => target}});
    const data = {
        username: "coder", bio: "", socials: {}, today: "2026-04-04",
        competitions: {points: 0, count: 0, participants: 0, rank: null},
        training: {points: 0, solved: 0, attempted: 0, total: 0, badges: [], byDifficulty: []},
        tiers: [{name: "Novizio", points: 0}, {name: "Esperto", points: 1500}],
        tier: "Novizio", history: [], activity: [], ...changes
    };
    const profiles = createProfiles({
        content: {replaceChildren() {}}, request: async path => {
            assert.equal(path, "profile/coder");
            return data;
        },
        currentUser: () => null, avatar: () => "", adminBadge: () => "", icon: () => "",
        tier: name => name, failure: error => { throw error; },
        esc: text => String(text).replaceAll("<", "&lt;").replaceAll('"', "&quot;")
    });
    return {profiles, target};
}

test("empty profiles have no invented placements, scores or contest chart", async () => {
    const {profiles, target} = profile();
    await profiles.render("coder");
    assert.match(target.innerHTML, /Non in classifica/);
    assert.match(target.innerHTML, /0 invii in 0 giorni/);
    assert.doesNotMatch(target.innerHTML, /player-chart|NaN|undefined|Gestisci profilo/);
});

test("profile charts are compatible with the portal CSP and render only escaped public text", async () => {
    const {profiles, target} = profile({
        bio: "<img>", socials: {github: "cod3r"}, email: "private@example.org",
        history: [{id: 4, title: "<test>", date: "2026-01-02T00:00:00Z", rank: 1, participants: 5, points: 70}],
        competitions: {points: 70, count: 1, rank: 2, participants: 9},
        activity: [{date: "2026-04-04", count: 9}],
        training: {points: 50, rank: 1, participants: 10, solved: 1, attempted: 1, total: 2,
            badges: ["Primo AC"], byDifficulty: [{difficulty: 5, solved: 1, total: 2}]}
    });
    await profiles.render("coder");
    const html = target.innerHTML;
    assert.doesNotMatch(html, /<img>|<test>|private@example| style=|NaN|undefined/);
    assert.match(html, /&lt;img>/);
    assert.match(html, /@cod3r/);
    assert.match(html, /#2 su 9/);
    assert.match(html, /9 invii in 1 giorno/);
    assert.match(html, /Difficoltà 5 · 1 su 2 risolti/);
    assert.match(html, /#\/classifiche\/4/);
    assert.equal(html.match(/<i class="activity-/g).length, 369); // 365 days and four legend swatches
    const form = profiles.fields({bio: "</textarea><img>", socials: {github: '"quoted'}});
    assert.doesNotMatch(form, /<img>|""quoted/);
    for (const key of ["bio", "github", "olinfo", "instagram", "youtube", "discord", "codeforces"]) {
        assert.ok(form.includes(`name="${key}"`));
    }
});
