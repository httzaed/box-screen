// L'extension sur music.youtube.com (youtube_sync/musique.js et content.js)
const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const lireFichier = nom => fs.readFileSync(__dirname + '/youtube_sync/' + nom, 'utf8');
const ACCUEIL = 'https://music.youtube.com/';

// Une fausse page : e = {titre, ligne, liens: [[nom, href]], lien (numéro dans le lecteur), pub,
//   barre: [où on en est, durée], lecteur: {id, t, duree} (ce que lecteur.js répond)}
function page(e, video = null) {
    return {title: 'YouTube Music',
        dispatchEvent() {}, documentElement: {getAttribute: () => e.lecteur ? JSON.stringify(e.lecteur) : null},
        querySelector(s) {
        if (s === '#progress-bar') return e.barre ? {getAttribute: n => String(e.barre[n === 'aria-valuenow' ? 0 : 1])} : null;
        if (s === '.ad-showing') return e.pub ? {} : null;
        if (s === 'a.ytp-title-link') return e.lien ? {href: ACCUEIL + 'watch?list=RDAMVM&v=' + e.lien} : null;
        if (s.startsWith('video')) return video;
        if (s !== 'ytmusic-player-bar') return null;
        return {querySelector: q => q === '.title' ? {textContent: e.titre} : {textContent: e.ligne,
            querySelectorAll: () => (e.liens || []).map(([textContent, href]) => ({textContent, getAttribute: () => href}))}};
    }};
}
const musique = () => vm.runInNewContext(lireFichier('musique.js') + '\nyoutubeMusic', {Event});
const lu = (e, adresse = ACCUEIL) => {
    const r = musique().lire(page({lien: 'imb-MQLbpYo', ...e}), adresse);
    return r && [r.artist, r.title, r.videoId];
};

test('titre, artiste principal et numéro, même lecteur réduit', () => {
    assert.deepEqual(lu({titre: 'Never Gonna Give You Up', ligne: 'Rick Astley • Whenever You Need Somebody • 1987',
        liens: [['Rick Astley', 'channel/UC1'], ['Whenever You Need Somebody', 'browse/MPREb_1']]}),
        ['Rick Astley', 'Never Gonna Give You Up', 'imb-MQLbpYo']);
    assert.equal(lu({titre: 'Love Triangle', ligne: 'Angèle, Caroline Polachek et SebastiAn'})[0], 'Angèle');
    assert.equal(lu({titre: 'D GA', ligne: 'LinLin et Theodora', liens: [['Theodora', 'channel/UC2']]})[0], 'LinLin');
    assert.equal(lu({titre: 'EARFQUAKE', ligne: 'Tyler, The Creator • IGOR • 2019'})[0], 'Tyler, The Creator');
    assert.equal(lu({titre: 'X', ligne: 'Bigflo et Oli', liens: [['Bigflo et Oli', 'channel/UC3']]})[0], 'Bigflo et Oli');
});

test('« (avec JT) » redevient un feat., pas « (avec toi) »', () => {
    assert.equal(lu({titre: 'Game On (avec JT)', ligne: 'Little Simz'})[1], 'Game On (feat. JT)');
    assert.equal(lu({titre: 'Danser (avec toi)', ligne: 'X'})[1], 'Danser (avec toi)');
});

test('« Artiste - Titre » : coupé pour une vidéo, pas pour un morceau d\'album', () => {
    assert.deepEqual(lu({titre: 'Little Simz - Gorilla', ligne: 'COLORS • 12 M de vues • 100 k J\'aime'}).slice(0, 2),
        ['Little Simz', 'Gorilla']);
    assert.deepEqual(lu({titre: 'Blue - Remix', ligne: 'Anna • 24 Hours • 2020',
        liens: [['Anna', 'channel/UC'], ['24 Hours', 'browse/MPREb_2']]}).slice(0, 2), ['Anna', 'Blue - Remix']);
});

test('pub, ou titre pas encore là : rien ; sans lien, le numéro vient de l\'adresse', () => {
    assert.equal(lu({titre: 'Pub', ligne: 'Google', pub: true}), null);
    assert.equal(lu({titre: '', ligne: 'Video will play after ad'}), null);
    assert.equal(lu({titre: 'A', ligne: 'B', lien: ''}, ACCUEIL + 'watch?v=lYBUbBu4W08&list=RD')[2], 'lYBUbBu4W08');
    assert.equal(lu({titre: 'A', ligne: 'B', lien: ''}), null);
});

// L'extension entière : mixage.js, musique.js et content.js dans l'ordre du manifeste
function lancer(e, hote = 'music.youtube.com', reponse = {ok: true}) {
    const envois = [], ecouteurs = [];
    let tour;
    const video = {paused: false, ended: false, currentTime: 10, duration: 225, volume: 1};
    const document = page(e, video);
    const location = {hostname: hote, href: 'https://' + hote + '/'};
    const window = {location, addEventListener: (...a) => ecouteurs.push(a)};
    const chrome = {runtime: {sendMessage(m, cb) { envois.push(m); cb?.(reponse); }}};
    const code = JSON.parse(lireFichier('manifest.json')).content_scripts.find(c => !c.world).js.map(lireFichier).join('\n');
    vm.runInNewContext(code, {document, window, chrome, Event, console: {log() {}, warn() {}},
        setInterval: f => { tour = f; }, clearInterval() {}});
    return {envois, ecouteurs, location, tour: () => { video.currentTime += .5; tour(); },
        positions: () => envois.filter(m => m.type === 'boxscreen-position').map(m => m.data)};
}

test('rien de faux n\'est envoyé pendant un changement de morceau', () => {
    const e = {titre: 'D GA', ligne: 'LinLin et Theodora', lien: 'UuirSikxXzs'};
    const x = lancer(e);
    x.tour(); x.tour();
    e.titre = 'Love Triangle';                       // le titre change d'abord
    x.tour();
    Object.assign(e, {ligne: 'Angèle, Caroline Polachek et SebastiAn', lien: 'imb-MQLbpYo'});
    x.tour(); x.tour();
    assert.deepEqual(x.positions().map(d => [d.videoId, d.artist, d.title]),
        [['UuirSikxXzs', 'LinLin', 'D GA'], ['imb-MQLbpYo', 'Angèle', 'Love Triangle']]);
});

test('Phospho DJ reste sur YouTube Music, et sur YouTube quand on est sur YouTube', () => {
    const navigate = 'https://www.youtube.com/watch?v=lYBUbBu4W08';
    const e = {titre: 'D GA', ligne: 'LinLin', lien: 'UuirSikxXzs'};
    const x = lancer(e, 'music.youtube.com', {ok: true, navigate});
    x.tour();
    assert.equal(x.location.href, 'https://music.youtube.com/watch?v=lYBUbBu4W08');
    assert.equal(x.ecouteurs[0][0], 'beforeunload');
    const y = lancer(e, 'www.youtube.com', {ok: true, navigate});
    y.tour();
    assert.equal(y.location.href, navigate);
    assert.equal(y.ecouteurs.length, 0);
    const z = lancer(e, 'music.youtube.com', {ok: true, navigate: 'https://exemple.fr/watch?v=lYBUbBu4W08'});
    z.tour();
    assert.equal(z.location.href, ACCUEIL);
});

test('les invités à côté de l\'artiste reviennent dans le titre, une seule fois', () => {
    const liens = [['Angèle', 'channel/UC1'], ['Caroline Polachek', 'channel/UC2'], ['SebastiAn', 'channel/UC3'],
        ['Love Triangle', 'browse/MPREb_1']];
    assert.equal(lu({titre: 'Love Triangle', ligne: 'Angèle, Caroline Polachek et SebastiAn • Love Triangle • 2026', liens})[1],
        'Love Triangle (feat. Caroline Polachek, SebastiAn)');
    assert.equal(lu({titre: 'Game On (avec JT)', ligne: 'Little Simz et JT',
        liens: [['Little Simz', 'channel/UC4'], ['JT', 'channel/UC5']]})[1], 'Game On (feat. JT)');
});

test('Premium : les morceaux s\'enchaînent, le temps repart quand même de zéro', () => {
    // Le vrai cas du 17 décembre : BEAT UP CHANEL$, 217e seconde de rien, vidéo à 406 s
    const e = {titre: 'BEAT UP CHANEL$', ligne: 'Slayyyter', lien: 'UyJG_OWxjMc', barre: [2, 218],
        lecteur: {id: 'UyJG_OWxjMc', t: 2.4, duree: 217.8}};
    assert.deepEqual({...musique().horloge(page(e), {currentTime: 406.3}, 'a')}, {position: 2.4, duree: 217.8});
    // Le lecteur compte aussi sans revenir à zéro, ou se tait : la barre a raison
    for (const lecteur of [{id: 'UyJG_OWxjMc', t: 406.3, duree: 604}, undefined]) {
        const m = musique(), video = {currentTime: 0};
        let r;
        for (let t = 0.3; t < 8; t += 0.43) {           // le morceau a commencé à 404 s
            video.currentTime = 404 + t;
            r = m.horloge(page({...e, lecteur: lecteur && {...lecteur, t: 404 + t}, barre: [Math.floor(t), 218]}), video, 'a');
            assert.ok(Math.abs(r.position - t) <= 1, `${r.position} pour ${t}`);
        }
        assert.ok(Math.abs(r.position - (video.currentTime - 404)) < 0.15);
        assert.equal(r.duree, 218);
    }
});

test('un retour en arrière dans le morceau est suivi', () => {
    const m = musique(), e = {barre: [100, 218]};
    m.horloge(page(e), {currentTime: 504.2}, 'a');
    assert.ok(Math.abs(m.horloge(page({barre: [10, 218]}), {currentTime: 414.2}, 'a').position - 10.2) < 0.3);
});

test('l\'extension envoie le temps du morceau, et dit que c\'est YouTube Music', () => {
    const e = {titre: 'Love Triangle', ligne: 'Angèle', lien: 'imb-MQLbpYo', barre: [5, 225],
        lecteur: {id: 'imb-MQLbpYo', t: 5.2, duree: 224.2}};
    const x = lancer(e);
    x.tour(); x.tour();
    const d = x.positions()[0];
    assert.deepEqual([d.videoId, d.position, d.duration, d.music], ['imb-MQLbpYo', 5.2, 224, true]);
});

test('lecteur.js répond tout de suite, même sans lecteur', () => {
    let ecoute, rendu, joueur = {getCurrentTime: () => 3, getDuration: () => 180, getVideoData: () => ({video_id: 'UuirSikxXzs'})};
    const document = {addEventListener: (n, f) => { ecoute = f; }, querySelector: () => joueur,
        documentElement: {setAttribute: (n, v) => { rendu = JSON.parse(v); }}};
    vm.runInNewContext(lireFichier('lecteur.js'), {document});
    ecoute();
    assert.deepEqual(rendu, {id: 'UuirSikxXzs', t: 3, duree: 180});
    joueur = null;
    ecoute();
    assert.deepEqual(rendu, {});
});
