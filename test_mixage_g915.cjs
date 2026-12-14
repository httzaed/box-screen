const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

test('Q + S, relâchement, pause et perte de focus suivent la vidéo', async () => {
    class Element extends EventTarget {
        style = {};
        classList = {toggle() {}, remove() {}};
        append() {}
        attachShadow() { return this; }
        querySelector() { return new Element(); }
        remove() {}
    }
    const video = Object.assign(new Element(), {currentTime: 42, volume: 0.6,
        playbackRate: 1, muted: false, readyState: 4, isConnected: true});
    const window = new Element(), document = new Element();
    Object.assign(document, {documentElement: new Element(), createElement: () => new Element(),
        querySelector: s => s.startsWith('video') ? video : null});
    const gains = [], starts = [], stops = [];
    class AudioContext {
        state = 'running';
        currentTime = 3;
        async decodeAudioData() { return {duration: 120}; }
        async close() {}
        createBufferSource() {
            return {playbackRate: {}, connect: g => g, disconnect() {},
                start: (t, p) => starts.push([t, p]), stop: () => stops.push(true)};
        }
        createGain() {
            const gain = {setTargetAtTime(v) { this.value = v; }};
            gains.push(gain);
            return {gain, connect() {}, disconnect() {}};
        }
    }
    const vid = 'test0123456';
    const chrome = {runtime: {sendMessage: async msg => msg.piste
        ? {data: 'data:audio/ogg;base64,YQ=='} : {etat: 'prêt'}}};
    const env = {document, window, chrome, AudioContext, AbortController, atob,
        getVideoId: () => vid, setTimeout() {}, clearTimeout() {}};
    vm.runInNewContext(fs.readFileSync('youtube_sync/mixage.js', 'utf8') +
        '\nouvrirMixage(getVideoId())', env);
    await new Promise(resolve => setImmediate(resolve));
    const key = (type, key) => window.dispatchEvent(Object.assign(new Event(type), {key}));
    key('keydown', 'q');
    key('keydown', 's');
    assert.deepEqual(starts, Array(4).fill([3, 42]));
    assert.deepEqual(gains.map(g => g.value), [0.6, 0.6, 0, 0]);
    assert.equal(video.muted, true);
    key('keyup', 'q');
    assert.deepEqual(gains.map(g => g.value), [0, 0.6, 0, 0]);
    key('keyup', 's');
    assert.equal(video.muted, false);
    assert.equal(stops.length, 4);
    for (const [object, event] of [[window, 'blur'], [video, 'pause'], [video, 'seeking']]) {
        key('keydown', 'f');
        assert.equal(video.muted, true);
        object.dispatchEvent(new Event(event));
        assert.equal(video.muted, false);
    }
    video.muted = true;
    key('keydown', 'd');
    key('keyup', 'd');
    assert.equal(video.muted, true);
});
