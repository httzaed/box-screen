const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const page = fs.readFileSync(path.join(__dirname, 'phosphor_ui.html'), 'utf8');
const watcher = page.match(/  window\.valoWatchPc = function \(d\) \{[\s\S]+?\n  \};/);
assert.ok(watcher, 'le surveillant CPU doit rester accessible au dashboard');

function dashboard() {
    const calls = [];
    const window = {};
    vm.runInNewContext(watcher[0], {
        window,
        Q: { cpuMax: 'cpu', gpuHot: 'gpu', ramFull: 'ram' },
        quip: (...args) => calls.push(args),
    });
    return { calls, update: window.valoWatchPc };
}

test('attend trois mesures CPU consécutives au seuil ou au-dessus', () => {
    const { calls, update } = dashboard();
    for (const cpu of [[40, 50, 97], [50, 97, 98], [97, 98, 96], [98, null, 99], [99], [99]]) {
        update({ ok: true, cpu: { pct: cpu.at(-1) }, hist: { cpu } });
        assert.equal(calls.length, 0);
    }
    update({ ok: true, cpu: { pct: 99 }, hist: { cpu: [96, 97, 98, 99] } });
    assert.deepEqual(calls.map(call => call[0]), ['cpumax']);
    assert.equal(calls[0][2].p, 99);
    assert.equal(calls[0][4], 900000);
});

test('GPU et RAM peuvent encore déclencher dès une mesure', () => {
    const { calls, update } = dashboard();
    update({ ok: true, cpu: { pct: 99 }, gpu: { temp: 83 }, ram: { pct: 92 } });
    assert.deepEqual(calls.map(call => call[0]), ['gpuhot', 'ramfull']);
});
