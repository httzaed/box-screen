// Local API requests run in the extension context with host_permissions.
// 'boxscreen-position' : la position de la vidéo en lecture. 'boxscreen-alive' : l'onglet existe mais rien ne joue.
const ROUTES = {'boxscreen-position': 'youtube-position', 'boxscreen-alive': 'youtube-alive'};
chrome.runtime.onMessage.addListener((message, sender, respond) => {
    const route = ROUTES[message?.type];
    const mixer = message?.type === 'boxscreen-piste' || message?.type === 'boxscreen-mixage-etat';
    if (!route && !mixer) return;
    if (!sender.url || !/^https?:\/\/(www|music)\.youtube\.com\//.test(sender.url)) {
        respond({ok: false, error: 'Unsupported sender'});
        return;
    }
    if (mixer) {
        const {id, piste} = message;
        const audio = message.type === 'boxscreen-piste';
        if (!/^[\w-]{11}$/.test(id) || (audio && !['vocals','bass','drums','other'].includes(piste))) {
            respond({error: 'Piste inconnue'});
            return;
        }
        fetch('http://localhost:7420/api/mixage/' + id + '/' + (audio ? piste : 'etat'))
            .then(async r => {
                if (!r.ok) throw Error('Piste indisponible');
                if (!audio) return {etat: await r.json()};
                const blob = await r.blob();
                return await new Promise((resolve, reject) => {
                    const reader = new FileReader();
                    reader.onload = () => resolve({data: reader.result});
                    reader.onerror = reject;
                    reader.readAsDataURL(blob);
                });
            }).then(respond, () => respond({error: 'Box Screen est inaccessible.'}));
        return true;
    }
    fetch('http://localhost:7420/api/' + route, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(message.data || {}),
        signal: AbortSignal.timeout(3000)
    }).then(async response => {
        // Phospho DJ : Box Screen peut répondre avec une vidéo à ouvrir dans cet onglet.
        // Extraits : « pause » ou « reprise » de la vidéo en cours. Radio de Phospho : « baisse » (0 à 1) et
        // « remonte » le son pendant qu'il parle.
        let reply = {};
        try { reply = await response.json() || {}; } catch (e) {}
        respond({ok: response.ok, mixage: !!reply.mixage, error: response.ok ? null : `HTTP ${response.status}`,
                 navigate: reply.navigate || null, pause: !!reply.pause, reprise: !!reply.reprise,
                 baisse: typeof reply.baisse === 'number' ? reply.baisse : null, remonte: !!reply.remonte});
    }).catch(error => respond({ok: false, error: error.message}));
    return true;
});
