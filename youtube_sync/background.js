// Local API requests run in the extension context with host_permissions.
// 'boxscreen-position' : la position de la vidéo en lecture. 'boxscreen-alive' : l'onglet existe mais rien ne joue.
const ROUTES = {'boxscreen-position': 'youtube-position', 'boxscreen-alive': 'youtube-alive'};
chrome.runtime.onMessage.addListener((message, sender, respond) => {
    const route = ROUTES[message?.type];
    if (!route) return;
    if (!sender.url || !/^https?:\/\/(www|music)\.youtube\.com\//.test(sender.url)) {
        respond({ok: false, error: 'Unsupported sender'});
        return;
    }
    fetch('http://localhost:7420/api/' + route, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(message.data || {}),
        signal: AbortSignal.timeout(3000)
    }).then(async response => {
        // Phospho DJ : Box Screen peut répondre avec une vidéo à ouvrir dans cet onglet.
        // Extraits : « pause » ou « reprise » de la vidéo en cours.
        let reply = {};
        try { reply = await response.json() || {}; } catch (e) {}
        respond({ok: response.ok, error: response.ok ? null : `HTTP ${response.status}`,
                 navigate: reply.navigate || null, pause: !!reply.pause, reprise: !!reply.reprise});
    }).catch(error => respond({ok: false, error: error.message}));
    return true;
});
