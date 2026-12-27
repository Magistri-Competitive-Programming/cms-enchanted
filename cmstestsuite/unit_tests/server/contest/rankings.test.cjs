// SPDX-License-Identifier: AGPL-3.0-or-later
// Run with node --test cmstestsuite/unit_tests/server/contest/rankings.test.cjs
const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {resolve} = require("node:path");
const test = require("node:test");
const {runInNewContext} = require("node:vm");

const script = resolve(__dirname, "../../../../cms/server/contest/static/magicp/training.js");
const createTraining = runInNewContext(readFileSync(script, "utf8") + "\ncreateTraining");

function leaderboard(training, races) {
    return createTraining({
        icon: () => "",
        request: async path => {
            if (path === "training") return {
                tiers: [{name: "Novizio", points: 0}, {name: "Apprendista", points: 400},
                    {name: "Esperto", points: 1500}],
                ranking: training, canTag: false
            };
            assert.equal(path, "competitions");
            return {precision: 2, rows: races};
        }
    });
}

test("combined points merge by username, preserve ties and keep privileges separate", async () => {
    const training = [{username: "Anna", points: 1350, contestPoints: 150, tier: "Novizio"},
        {username: "Bruno", points: 1500, contestPoints: 0, tier: "Novizio"}];
    const races = [
        {username: "Carla", total: 773.25, tier: "Apprendista", events: 3, admin: true},
        {username: "Anna", total: 150, tier: "Novizio", events: 1}
    ];
    const board = leaderboard(training, races);
    const result = await board.board("total", false, 1);
    assert.deepEqual(Array.from(result.rows, r => [r.username, r.rank, r.total, r.tier]), [
        ["Anna", 1, 1500, "Novizio"], ["Bruno", 1, 1500, "Novizio"], ["Carla", 3, 773.25, "Apprendista"]
    ]);
    assert.deepEqual(Array.from(result.rows, r => r.contestPoints), [150, 0, 773.25]);
    assert.equal(result.rows[2].admin, true);
    assert.equal(result.data.canTag, false);
    assert.equal((await board.board("training", false, 1)).rows[0].points, 1350);
});

test("the same account tier follows contest points across training and overall standings", async () => {
    const training = [{username: "Anna", points: 5800, contestPoints: 1415, tier: "Apprendista"}];
    const races = [{username: "Anna", total: 1415, tier: "Apprendista", events: 4}];
    const board = leaderboard(training, races);
    const practice = await board.board("training", false, 1);
    const overall = await board.board("total", false, 1);
    assert.equal(practice.rows[0].tier, "Apprendista");
    assert.equal(overall.rows[0].total, 7215);
    assert.equal(overall.rows[0].tier, practice.rows[0].tier);
});

test("preview pagination keeps absolute ranks and clamps stale page requests", async () => {
    const entries = Array.from({length: 7}, (_, i) => ({username: String(i), points: i}));
    const result = await leaderboard(entries, []).board("total", true, 9);
    assert.equal(result.count, 7);
    assert.equal(result.page, 2);
    assert.deepEqual(Array.from(result.rows, r => r.rank), [6, 7]);
    const empty = await leaderboard([], []).board("total", true, 1);
    assert.equal(empty.count, 0);
    assert.equal(empty.page, 1);
});
