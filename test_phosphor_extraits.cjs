// Extraits de 15 s dans la page (ui/extraits/extraits.html) : lecture par Web Audio, pause et reprise de YouTube.
// Lancer : node --test test_phosphor_extraits.cjs
const assert = require('node:assert/strict');
const test = require('node:test');
const vm = require('node:vm');

const page = require('./ui_assemble.cjs').page();   // la page du dashboard, assemblée depuis ui/
const start = page.indexOf('<!-- ── Extraits de 15 s');
assert.ok(start > 0, 'le bloc « Extraits de 15 s » doit rester dans la page');
const script = page.slice(start).match(/<script>\r?\n([\s\S]+?)<\/script>/);
assert.ok(script, 'le script des extraits doit rester lisible');

// Faux Web Audio : on note ce qui est joué et arrêté.
function monde() {
    const journal = { fetch: [], joues: [], arretes: [], beacons: [], decodes: 0 };
    class Source {
        constructor() { this.onended = null; }
        connect() {}
        start() { journal.joues.push(this.buffer.n); }
        stop() { journal.arretes.push(this.buffer.n); }
    }
    class AudioContext {
        constructor() { this.state = 'running'; this.currentTime = 0; this.destination = {}; }
        createBufferSource() { return new Source(); }
        createGain() {
            const gain = { value: 1, cancelScheduledValues() {}, setValueAtTime() {}, linearRampToValueAtTime() {} };
            return { gain, connect() {} };
        }
        decodeAudioData(buf) { journal.decodes++; return Promise.resolve({ n: buf.n, duration: 15 }); }
        resume() { return Promise.resolve(); }
    }
    const window = {
        AudioContext,
        listeners: {},
        addEventListener(type, fn) { this.listeners[type] = fn; },
    };
    const reponses = { pause: { ok: true }, reprise: { ok: true } };
    const fetch = async (url, opts = {}) => {
        journal.fetch.push([url, opts.body ? JSON.parse(opts.body) : null]);
        if (url.startsWith('/extraits/')) {
            const n = url.slice(10, 16);
            if (n === '999999') return { ok: false, status: 404 };
            return { ok: true, arrayBuffer: async () => ({ n }) };
        }
        if (url === '/api/extraits/youtube') return { json: async () => reponses[JSON.parse(opts.body).action] };
        return { json: async () => ({ prets: 3 }) };
    };
    const navigator = { sendBeacon: (url, blob) => { journal.beacons.push(url); return true; } };
    const ctx = { window, fetch, navigator, Blob: class { constructor(p, o) { this.p = p; this.o = o; } },
                  setTimeout: (fn) => { fn(); return 0; }, JSON, Promise, Map, Math, String, Error };
    vm.runInNewContext(script[1], ctx);
    return { ex: window.extraits, journal, window, reponses };
}

test('un extrait se joue par son numéro, jamais par une balise audio', async () => {
    const { ex, journal } = monde();
    assert.ok(!/new Audio\(|createElement\(['"]audio/.test(script[1]), 'pas de balise <audio> (session média Windows)');
    const lecture = await ex.jouer('123456');
    assert.deepEqual(journal.joues, ['123456']);
    assert.equal(lecture.duree, 15);
    assert.equal(ex.joue, true);
    assert.equal(journal.fetch[0][0], '/extraits/123456.ogg');
});

test('un numéro qui n\'en est pas un est refusé sans appel au serveur', async () => {
    const { ex, journal } = monde();
    for (const mauvais of ['../index', '12345', 'abc', '1234567'])
        await assert.rejects(ex.jouer(mauvais));
    assert.equal(journal.fetch.length, 0);
    await assert.rejects(ex.jouer('999999'), /404/);
});

test('un nouvel extrait coupe le précédent, et la fin est annoncée', async () => {
    const { ex, journal } = monde();
    const premier = await ex.jouer('111111');
    await ex.jouer('222222');
    assert.deepEqual(journal.arretes, ['111111']);
    assert.equal(await premier.fin, 'arrêt');
    ex.arreter();
    assert.equal(ex.joue, false);
});

test('un extrait déjà chargé n\'est pas redemandé', async () => {
    const { ex, journal } = monde();
    await ex.charger('111111');
    await ex.jouer('111111');
    assert.equal(journal.decodes, 1);
    assert.equal(journal.fetch.filter(f => f[0].startsWith('/extraits/')).length, 1);
});

test('YouTube en pause puis relancé ; page fermée : la reprise part quand même', async () => {
    const { ex, journal, window } = monde();
    assert.equal(await ex.pauseMusique(), true);
    assert.deepEqual(journal.fetch.at(-1), ['/api/extraits/youtube', { action: 'pause' }]);
    window.listeners.pagehide();
    assert.deepEqual(journal.beacons, ['/api/extraits/youtube']);
    await ex.jouer('111111');
    assert.equal(await ex.reprendreMusique(), true);
    assert.equal(ex.joue, false, 'la reprise coupe l\'extrait en cours');
    assert.deepEqual(journal.fetch.at(-1), ['/api/extraits/youtube', { action: 'reprise' }]);
    window.listeners.pagehide();
    assert.equal(journal.beacons.length, 1, 'plus rien à relancer');
});

test('rien ne jouait : pas de reprise à la fermeture', async () => {
    const { ex, journal, window, reponses } = monde();
    reponses.pause = { ok: false };
    assert.equal(await ex.pauseMusique(), false);
    window.listeners.pagehide();
    assert.equal(journal.beacons.length, 0);
});
