// musique.js : lire le morceau en cours sur music.youtube.com (17 décembre).
// La page n'est pas celle de YouTube : le titre et l'artiste sont dans la barre du lecteur, en bas.
// L'adresse de la page ne suffit pas pour le numéro de la vidéo : lecteur réduit, elle devient celle de
// l'accueil ou d'une playlist. Le lien du titre dans le lecteur, lui, suit toujours ce qui joue.
const youtubeMusic = (() => {
    const propre = s => String(s || '').replace(/\s+/g, ' ').trim();
    const idDe = url => (/[?&]v=([\w-]{11})(?![\w-])/.exec(url || '') || [])[1] || '';

    // L'artiste principal, d'après la ligne sous le titre : « Angèle, Caroline Polachek et SebastiAn • Album • 2026 ».
    // liens : les noms cliquables de cette ligne. Le premier sert s'il commence la ligne (« Tyler, The Creator »
    // reste entier) ; sinon on coupe le texte.
    function artiste(ligne, liens) {
        const noms = propre(ligne).split(' • ')[0];
        const premier = propre((liens || [])[0]);
        if (premier && noms.startsWith(premier)) return premier;
        return noms.split(/,\s(?!the\b)/i)[0].split(/\s(?:et|and)\s/)[0].trim();
    }

    // YouTube Music en français écrit « (avec JT) » pour « (feat. JT) » : remis comme ailleurs dans Box Screen.
    function titre(texte) {
        return propre(texte).replace(/([(\[])avec\s+(?!(?:toi|moi|lui|elle|nous|vous|eux)\b)/i, '$1feat. ');
    }

    // Une vidéo mise en ligne par quelqu'un : « Chaîne • 12 M de vues • 100 k J'aime ». Un morceau a un album
    // (lien browse/MPRE) ou rien ; l'année seule ne compte pas.
    function estVideo(ligne, album) {
        return !album && propre(ligne).split(' • ').slice(1).some(x => /^\d/.test(x) && !/^\d{4}$/.test(x));
    }

    function lire(doc, adresse) {
        if (doc.querySelector('.ad-showing')) return null;            // une pub : pas un morceau
        const barre = doc.querySelector('ytmusic-player-bar');
        const t = titre(barre?.querySelector('.title')?.textContent);
        const sous = barre?.querySelector('.byline');
        const ligne = propre(sous?.textContent);
        const videoId = numero(doc, adresse);
        if (!t || !ligne || !videoId) return null;
        const liens = [...sous.querySelectorAll('a')];
        const album = liens.some(a => (a.getAttribute('href') || '').includes('MPRE'));
        const r = {videoId, title: t, artist: artiste(ligne, liens.map(a => a.textContent))};
        // « Little Simz - Gorilla » mis en ligne par une chaîne : l'artiste est dans le titre
        const i = t.indexOf(' - ');
        if (i > 0 && (estVideo(ligne, album) || t.slice(0, i).toLowerCase() === r.artist.toLowerCase())) {
            r.artist = t.slice(0, i).trim();
            r.title = t.slice(i + 3).trim();
        }
        // Les invités sont à côté de l'artiste, pas dans le titre : « D GA », de LinLin et Theodora.
        // Remis dans le titre, comme sur YouTube : le dashboard et le Wrapped les lisent là.
        const noms = ligne.split(' • ')[0];
        const invites = liens.filter(a => (a.getAttribute('href') || '').includes('channel/'))
            .map(a => propre(a.textContent)).filter(n => n && n !== r.artist && noms.includes(n));
        if (noms.startsWith(r.artist) && invites.length && !/\b(?:feat|ft)\b/i.test(r.title)) {
            r.title += ' (feat. ' + invites.join(', ') + ')';
        }
        return r;
    }

    // Le lecteur de la page (lecteur.js) : {id, t, duree}, ou {} s'il ne répond pas
    function lecteur(doc) {
        try {
            doc.dispatchEvent(new Event('boxscreen-lire'));
            return JSON.parse(doc.documentElement.getAttribute('data-boxscreen')) || {};
        } catch (e) { return {}; }
    }
    function numero(doc, adresse) {
        const id = lecteur(doc).id;
        return /^[\w-]{11}$/.test(id || '') ? id : idDe(doc.querySelector('a.ytp-title-link')?.href) || idDe(adresse);
    }

    // Où en est le morceau. Avec Premium, les morceaux s'enchaînent sans coupure : video.currentTime ne revient
    // pas à zéro (« BEAT UP CHANEL$ à 406 s », 17 décembre). On prend le temps du lecteur, vérifié par la barre
    // de lecture, celle que Hedi voit. Pas d'accord : c'est la barre qui a raison. Elle ne donne que des
    // secondes entières ; le plus petit écart vu avec la vidéo dit où le morceau a vraiment commencé.
    let ecart = null, morceau = '';
    function horloge(doc, video, id) {
        const b = doc.querySelector('#progress-bar');
        const vu = parseFloat(b?.getAttribute('aria-valuenow')), fin = parseFloat(b?.getAttribute('aria-valuemax'));
        const l = lecteur(doc);
        if (!(fin > 0) || !(vu >= 0)) {
            return l.duree > 0 ? {position: l.t, duree: l.duree} : {position: video.currentTime, duree: video.duration};
        }
        const duree = l.duree > 0 && Math.abs(l.duree - fin) < 3 ? l.duree : fin;
        if (l.duree > 0 && Math.abs(l.t - vu) < 3) return {position: l.t, duree};
        const e = video.currentTime - vu;
        if (id !== morceau || ecart === null || Math.abs(e - ecart) > 2.5) ecart = e;
        morceau = id;
        ecart = Math.min(ecart, e);
        return {position: Math.max(0, video.currentTime - ecart), duree};
    }

    // Au changement de morceau, le titre, l'artiste et le numéro ne changent pas au même instant :
    // un morceau compte quand il est lu pareil deux fois de suite (0,5 s).
    let avant = '';
    function stable(doc, adresse) {
        const r = lire(doc, adresse);
        const cle = r ? JSON.stringify(r) : '';
        const pareil = cle && cle === avant;
        avant = cle;
        return pareil ? r : null;
    }

    return {lire, stable, idDe, numero, horloge};
})();
