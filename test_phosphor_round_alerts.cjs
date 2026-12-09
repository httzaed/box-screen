const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const page = require('./ui_assemble.cjs').page();   // la page du dashboard, assemblée depuis ui/
const start = page.indexOf('  const fmtCr =');
const alerts = page.slice(start, page.indexOf('  setInterval(async () => {', start));
const watch = alerts.slice(0, alerts.lastIndexOf('\n  }') + 4);
const clock = page.match(/  function igScreen\(v, a, b\) \{[\s\S]+?\n  \}/)[0];

function dashboard() {
    const calls = [];
    let now = 0;
    const box = {
        Date: { now: () => now * 1000 },
        Q: {}, quip: (...args) => calls.push({ label: args[5], vars: args[2], event: args[8] }),
        window: { dispatchEvent() {} }, CustomEvent: class {},
        quipMode: () => 'rounds', igOk: live => live.state === 'INGAME',
        igTarget: () => 13, igSideAt: side => side,
    };
    vm.runInNewContext(`${clock}\n${watch}\nthis.update = watchScreen; this.current = clutchCurrent;`, box);
    function update(at, score, hud, { screenAt = at, round = score[0] + score[1] + 1, match = 'm1', post = false } = {}) {
        now = at;
        box.last = { live: { state: 'INGAME', match_id: 'm1', score_ally: score[0], score_enemy: score[1], side: 'attack' },
            screen: { match, round, active: true, fresh: true, updated: screenAt, post_round: post,
                hud: { score, timer: 50, health: 100, spectating: false, ...hud } } };
        box.update(box.last);
    }
    return { calls, update, current: box.current };
}

test('Sunset: le clutch en cours expire dès la lecture du 12–9, avant le score Riot', () => {
    const { calls, update, current } = dashboard();
    update(40.956, [12, 8], { alive: [1, 4], spike: true });
    update(41.5, [12, 8], { alive: [1, 4], spike: true }, { screenAt: 40.956 });
    assert.equal(calls.length, 0, 'relire la même capture ne confirme pas le clutch');
    update(42, [12, 8], { alive: [1, 4], spike: true });
    const clutch = calls.find(call => call.label === 'Clutch en cours');
    assert.equal(clutch.event.round, 21);
    assert.equal(current(clutch.event), true);
    update(42.838, [12, 8], { score: [12, 9], alive: [1, 3] }, { post: true });
    assert.equal(current(clutch.event), false);
    update(48.126, [12, 9], { alive: [5, 3], timer: null }, { round: 21, post: true });
    assert.equal(calls.some(call => call.label === 'Save'), false);
});

test('une fin lue à 3v0 ne donne aucun avantage gâché, un vrai 5v2 en donne un', () => {
    for (const [alive, expected] of [[[3, 0], false], [[5, 2], true]]) {
        const { calls, update } = dashboard();
        update(100, [3, 3], { alive });
        update(101, [3, 3], { alive });
        update(102, [3, 3], { score: [3, 4], alive }, { post: true });
        update(103, [3, 4], { alive: [5, 5], shop: true });
        const advantage = calls.find(call => call.label === 'Avantage gâché');
        assert.equal(!!advantage, expected);
        if (advantage) assert.equal(advantage.event.round, 7);
    }
});

test('une ancienne manche ne transmet ni spike ni spectateur à la suivante', () => {
    const { calls, update } = dashboard();
    update(100, [6, 1], { alive: [4, 4] });
    update(101, [6, 1], { alive: [4, 4] });
    update(102, [6, 2], { alive: [4, 4], timer: null, spike: true, spectating: true }, { round: 8, post: true });
    update(108, [6, 2], { alive: [2, 2] });
    update(109, [6, 2], { alive: [2, 2] });
    update(110, [6, 2], { alive: [2, 2], health: null });
    update(111, [6, 3], { alive: [5, 5], shop: true });
    assert.equal(calls.some(call => ['Post-plant', 'Sans toi', 'Save'].includes(call.label) && call.event.round === 9), false);
});
