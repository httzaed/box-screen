// lecteur.js : tourne dans la page de music.youtube.com (« world: MAIN »), pas à côté comme les autres fichiers.
// C'est la seule façon de parler au lecteur lui-même : il sait quel morceau joue et où il en est.
// musique.js envoie l'évènement « boxscreen-lire » ; la réponse est posée tout de suite sur <html data-boxscreen>.
document.addEventListener('boxscreen-lire', () => {
    let r = {};
    try {
        const p = document.querySelector('#movie_player');
        const t = p.getCurrentTime(), duree = p.getDuration();
        r = {id: String(p.getVideoData().video_id || ''), t: Number(t) || 0, duree: Number(duree) || 0};
    } catch (e) {}
    document.documentElement.setAttribute('data-boxscreen', JSON.stringify(r));
});
