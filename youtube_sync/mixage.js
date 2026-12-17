// Le lecteur YouTube reste l'horloge. Les quatre pistes démarrent au même
// échantillon, puis seuls les gains changent tant qu'une touche reste tenue.
const ouvrirMixage = (() => {
    const touches = {q: ['vocals', 'Voix'], s: ['bass', 'Basse'],
                     d: ['drums', 'Batterie'], f: ['other', 'Autres instruments']};
    let active;

    return function ouvrir(id) {
        if (active?.id === id) return;
        active?.fermer();
        const video = document.querySelector('video.html5-main-video');
        if (!video) return;
        const host = document.createElement('div');
        host.style.cssText = 'position:fixed;right:20px;bottom:80px;z-index:2147483647';
        const root = host.attachShadow({mode: 'closed'});
        root.innerHTML = `<style>
          section{font:15px/1.5 system-ui;color:#ecfff5;background:#13251d;border:1px solid #48856a;
          border-radius:12px;padding:14px 18px;box-shadow:0 6px 26px #0007}
          header{display:flex;justify-content:space-between;align-items:center;gap:32px}
          button{background:#203d30;border:1px solid #48856a;color:inherit;border-radius:6px;padding:3px 8px;cursor:pointer}
          p{margin:8px 0 0} output{display:block;color:#9ce8bf} kbd{padding:2px 6px;border-radius:4px}
          kbd.on{background:#a5ffd1;color:#102017}</style>
          <section aria-label="Mixage G915"><header><strong>Mixage G915</strong><button>Fermer</button></header>
          <p>Maintiens une ou plusieurs touches.</p><p class="touches"></p><output>Préparation…</output></section>`;
        document.documentElement.append(host);
        const message = root.querySelector('output');
        const labels = {}, buffers = {}, held = new Set(), nodes = new Map();
        const events = new AbortController();
        let ctx, savedMute, debut, offset, vitesse, timer;
        const courant = () => active?.fermer === fermer;
        const videoValide = () => getVideoId() === id && video.isConnected;
        // YouTube Music : le temps de la vidéo n'est pas celui du morceau (content.js, positionMorceau)
        const temps = () => typeof positionMorceau === 'function' ? positionMorceau(video) : video.currentTime;
        const jouable = () => !video.paused && !video.ended && !video.seeking && video.readyState >= 3
            && !document.querySelector('.html5-video-player.ad-showing');

        for (const [key, [, nom]] of Object.entries(touches)) {
            const label = document.createElement('kbd');
            label.textContent = key.toUpperCase() + ' · ' + nom;
            root.querySelector('.touches').append(label, ' ');
            labels[key] = label;
        }

        function stopAudio() {
            for (const {src, gain} of nodes.values()) {
                src.stop();
                src.disconnect();
                gain.disconnect();
            }
            nodes.clear();
            if (savedMute !== undefined) video.muted = savedMute;
            savedMute = undefined;
        }
        function reset() {
            held.clear();
            for (const label of Object.values(labels)) label.classList.remove('on');
            stopAudio();
        }
        function fermer() {
            events.abort();
            clearTimeout(timer);
            reset();
            ctx?.close().catch(() => {});
            host.remove();
            active = null;
        }
        function mix() {
            if (!courant() || !videoValide() || !held.size || !jouable() || ctx.state !== 'running') {
                stopAudio();
                return;
            }
            if (!nodes.size) {
                if (video.muted || temps() >= buffers.q.duration) return;
                debut = ctx.currentTime;
                offset = temps();
                vitesse = video.playbackRate;
                for (const key of Object.keys(touches)) {
                    const src = ctx.createBufferSource(), gain = ctx.createGain();
                    src.buffer = buffers[key];
                    src.playbackRate.value = vitesse;
                    gain.gain.value = held.has(key) ? video.volume : 0;
                    src.connect(gain).connect(ctx.destination);
                    src.start(debut, offset);
                    nodes.set(key, {src, gain});
                }
                savedMute = video.muted;
                video.muted = true;
            }
            for (const [key, {gain}] of nodes) {
                gain.gain.setTargetAtTime(held.has(key) ? video.volume : 0, ctx.currentTime, 0.006);
            }
        }
        function keyEvent(e) {
            const key = e.key.toLowerCase(), down = e.type === 'keydown';
            if (key === 'escape' && down) { fermer(); return; }
            if (!Object.hasOwn(touches, key) || !buffers.f || !ctx) return;
            if (down && (e.ctrlKey || e.metaKey || e.altKey || e.target?.isContentEditable
                || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target?.tagName))) return;
            if (!down && !held.has(key)) return;
            e.preventDefault();
            e.stopImmediatePropagation();
            if (e.repeat) return;
            if (down) held.add(key); else held.delete(key);
            labels[key].classList.toggle('on', down);
            if (down && ctx.state !== 'running') ctx.resume().then(mix).catch(reset);
            else mix();
        }
        active = {id, fermer};
        const listen = (target, type, fn) => target.addEventListener(type, fn, {capture: true, signal: events.signal});
        root.querySelector('button').onclick = fermer;
        listen(window, 'keydown', keyEvent);
        listen(window, 'keyup', keyEvent);
        listen(window, 'blur', reset);
        listen(window, 'pagehide', fermer);
        for (const type of ['pause', 'waiting', 'seeking', 'ended', 'ratechange']) listen(video, type, reset);
        listen(document, 'visibilitychange', () => { if (document.hidden) reset(); });
        listen(document, 'yt-navigate-start', fermer);

        async function tick() {
            if (!courant()) return;
            if (!videoValide()) { fermer(); return; }
            try {
                if (!ctx) {
                    const reply = await chrome.runtime.sendMessage({type: 'boxscreen-mixage-etat', id});
                    if (!courant()) return;
                    if (reply.error) throw Error(reply.error);
                    message.textContent = reply.etat;
                    if (reply.etat === 'prêt') {
                        ctx = new AudioContext({sampleRate: 32000});
                        message.textContent = 'Chargement des quatre pistes…';
                        // Une piste à la fois pour limiter la mémoire de transfert.
                        for (const [key, [piste]] of Object.entries(touches)) {
                            const r = await chrome.runtime.sendMessage({type: 'boxscreen-piste', id, piste});
                            if (!courant()) return;
                            if (!r.data) throw Error(r.error || 'Piste inaccessible');
                            const bytes = Uint8Array.from(atob(r.data.split(',')[1]), c => c.charCodeAt(0));
                            buffers[key] = await ctx.decodeAudioData(bytes.buffer);
                            if (!courant()) return;
                        }
                        message.textContent = 'Prêt · Relâche tout pour retrouver le morceau entier.';
                    }
                } else if (nodes.size) {
                    const avance = offset + (ctx.currentTime - debut) * vitesse;
                    if (!jouable() || Math.abs(avance - temps()) > 0.12) {
                        stopAudio();
                        mix();
                    }
                }
            } catch (e) {
                if (courant()) { reset(); message.textContent = e.message + ' · Rouvre le mixeur pour réessayer.'; }
                return;
            }
            if (courant()) timer = setTimeout(tick, ctx ? 200 : 1200);
        }
        tick();
    };
})();
