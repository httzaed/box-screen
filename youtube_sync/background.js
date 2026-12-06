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
        // Phospho DJ : Box Screen peut répondre avec une vidéo à ouvrir dans cet onglet
        let navigate = null;
        try { navigate = (await response.json()).navigate || null; } catch (e) {}
        respond({ok: response.ok, error: response.ok ? null : `HTTP ${response.status}`, navigate});
    }).catch(error => respond({ok: false, error: error.message}));
    return true;
});
