// Local API requests run in the extension context with host_permissions.
chrome.runtime.onMessage.addListener((message, sender, respond) => {
    if (message?.type !== 'boxscreen-position') return;
    if (!sender.url || !/^https?:\/\/(www|music)\.youtube\.com\//.test(sender.url)) {
        respond({ok: false, error: 'Unsupported sender'});
        return;
    }
    fetch('http://localhost:7420/api/youtube-position', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(message.data),
        signal: AbortSignal.timeout(3000)
    }).then(async response => {
        // Phospho DJ : Box Screen peut répondre avec une vidéo à ouvrir dans cet onglet
        let navigate = null;
        try { navigate = (await response.json()).navigate || null; } catch (e) {}
        respond({ok: response.ok, error: response.ok ? null : `HTTP ${response.status}`, navigate});
    }).catch(error => respond({ok: false, error: error.message}));
    return true;
});
