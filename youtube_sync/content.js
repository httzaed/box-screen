// content.js — Box Screen Lyrics Sync
// Reads YouTube video time and sends to localhost:7420

console.log('[BoxScreen] Lyrics sync loaded');

let lastPosition = -1;
let lastArtist = '';
let lastTitle = '';
let lastVideoId = '';

function getVideoId() {
    const patterns = [
        /[?&]v=([^&]+)/,
        /\/embed\/([^/?]+)/,
        /\/shorts\/([^/?]+)/,
    ];
    for (const pattern of patterns) {
        const match = window.location.href.match(pattern);
        if (match) return match[1];
    }
    return '';
}

function getVideoInfo() {
    const videoId = getVideoId();
    let title = '';
    let channel = '';

    // Try yt player response
    try {
        if (typeof window.ytplayer !== 'undefined') {
            if (window.ytplayer.getPlayerResponse && typeof window.ytplayer.getPlayerResponse === 'function') {
                const response = window.ytplayer.getPlayerResponse();
                if (response?.videoDetails) {
                    title = response.videoDetails.title || '';
                    channel = response.videoDetails.author || '';
                }
            }
            if (!title && window.ytplayer.config?.args?.title) {
                title = window.ytplayer.config.args.title;
            }
            if (!channel && window.ytplayer.config?.args?.author) {
                channel = window.ytplayer.config.args.author;
            }
        }
    } catch (e) {}

    // Try DOM
    if (!title) {
        const el = document.querySelector('h1.ytd-video-primary-info-renderer') ||
                  document.querySelector('h1.ytd-watch-metadata');
        if (el) title = el.textContent.trim();
    }
    if (!channel) {
        const el = document.querySelector('ytd-channel-name #text a') ||
                  document.querySelector('ytd-video-owner-renderer #text');
        if (el) channel = el.textContent.trim();
    }

    // Fallback
    if (!title) title = document.title?.replace(' - YouTube', '').replace(' | YouTube Music', '').trim();

    return { videoId, title, channel };
}

function getPlaybackPosition() {
    const video = document.querySelector('video.html5-main-video');
    if (video && !video.paused && !video.ended) {
        return video.currentTime;
    }
    return null;
}

let lastSendWarning = 0;
let syncConnected = false;
function sendToBoxScreen(data) {
    chrome.runtime.sendMessage({type: 'boxscreen-position', data}, response => {
        const error = chrome.runtime.lastError?.message ||
                      (!response?.ok ? response?.error || 'No response' : null);
        if (error) {
            syncConnected = false;
            if (Date.now() - lastSendWarning > 10000) {
                console.warn('[BoxScreen] Sync failed:', error);
                lastSendWarning = Date.now();
            }
        } else if (!syncConnected) {
            console.log('[BoxScreen] Timecode connected to localhost:7420');
            syncConnected = true;
        }
        if (response?.mixage && data.videoId === getVideoId()) ouvrirMixage(data.videoId);
        openIfAsked(response);
        obey(response);
    });
}

// Phospho DJ : « mets du Peggy Gou » → Box Screen renvoie la vidéo à lancer, on change dans le même onglet.
// Seule une adresse de vidéo YouTube est acceptée.
function openIfAsked(response) {
    if (response?.navigate && /^https:\/\/www\.youtube\.com\/watch\?v=[A-Za-z0-9_-]{11}$/.test(response.navigate)
            && response.navigate !== window.location.href) {
        console.log('[BoxScreen] Phospho DJ:', response.navigate);
        window.location.href = response.navigate;
    }
}

// Extraits du blind test (Box Screen joue 15 s d'un morceau) : « pause » met la vidéo en pause,
// « reprise » la relance. Box Screen ne relance que ce qu'il a mis en pause lui-même.
// Radio de Phospho : « baisse » met le son à cette part (0,3 = 30 %) pendant qu'il parle, « remonte » le remet.
// Le volume d'avant est gardé ; les deux passent en douceur (0,6 s).
let volumeAvant = null, fondu = null;
function fondre(video, vers) {
    clearInterval(fondu);
    const depart = video.volume, debut = Date.now();
    fondu = setInterval(() => {
        const k = Math.min(1, (Date.now() - debut) / 600);
        video.volume = Math.max(0, Math.min(1, depart + (vers - depart) * k));
        if (k >= 1) clearInterval(fondu);
    }, 40);
}
function radio(video, response) {
    if (typeof response?.baisse === 'number' && response.baisse >= 0 && response.baisse <= 1) {
        if (volumeAvant === null) volumeAvant = video.volume;
        console.log('[BoxScreen] Radio : Phospho parle, son à', response.baisse);
        fondre(video, volumeAvant * response.baisse);
    }
    if (response?.remonte && volumeAvant !== null) {
        fondre(video, volumeAvant);
        volumeAvant = null;
    }
}

function obey(response) {
    const video = document.querySelector('video.html5-main-video');
    if (!video) return;
    radio(video, response);
    if (response?.pause && !video.paused) {
        console.log('[BoxScreen] Pause pour un extrait');
        video.pause();
    } else if (response?.reprise && video.paused && !video.ended) {
        console.log('[BoxScreen] Reprise après les extraits');
        video.play().catch(e => console.warn('[BoxScreen] Reprise refusée :', e.message));
    }
}

// Vidéo en pause, finie, ou page sans vidéo : aucune position ne part. On envoie alors un simple signe de vie
// toutes les 1,5 s, pour que Phospho DJ sache que cet onglet existe et le réutilise au lieu d'en ouvrir un autre.
let lastAlive = 0;
function sayAlive() {
    if (Date.now() - lastAlive < 1500) return;
    lastAlive = Date.now();
    try {
        chrome.runtime.sendMessage({type: 'boxscreen-alive'}, response => {
            if (chrome.runtime.lastError) return;
            openIfAsked(response);
            obey(response);
        });
    } catch (e) {}
}

setInterval(() => {
    const position = getPlaybackPosition();
    if (position === null) { sayAlive(); return; }

    const info = getVideoInfo();
    const videoId = info.videoId;

    if (videoId !== lastVideoId) {
        console.log('[BoxScreen] Video:', videoId, 'Channel:', info.channel, 'Title:', info.title);
    }

    const positionChanged = Math.abs(position - lastPosition) > 0.3;
    const videoChanged = videoId && videoId !== lastVideoId;

    if (!positionChanged && !videoChanged) return;

    let rawChannel = info.channel || '';
    let rawTitle = info.title || '';
    let artist = '';
    let title = rawTitle;

    // Clean title first (remove YouTube/Music suffixes)
    title = title.replace(' - YouTube', '').replace(' | YouTube Music', '').trim();

    // Check if channel looks like an official artist channel
    const isOfficialChannel = rawChannel.includes('Topic') ||
                              rawChannel.includes('VEVO') ||
                              rawChannel.includes('Music');

    // Try to extract artist from title "Artist - Song" format
    if (title.includes(' - ')) {
        const parts = title.split(' - ');
        const potentialArtist = parts[0].trim();

        // Use title's artist if:
        // 1. Channel is NOT official, OR
        // 2. Channel name matches potential artist (case-insensitive)
        if (!isOfficialChannel ||
            rawChannel.toLowerCase().includes(potentialArtist.toLowerCase())) {
            artist = potentialArtist;
            title = parts.slice(1).join(' - ').trim();
        }
    }

    // Fallback to channel if no artist found and channel is official
    if (!artist && isOfficialChannel) {
        artist = rawChannel.replace(' - Topic', '')
                          .replace('VEVO', '')
                          .replace('Topic', '')
                          .replace(/\s+/g, ' ')
                          .trim();
    }

    // Final fallback: use channel as artist
    if (!artist) {
        artist = rawChannel || 'Unknown';
    }

    // Clean up any remaining duplicates in title (e.g. "ft. X ft. X")
    const featPattern = /ft\.\s+[^\s,]+/gi;
    const feats = title.match(featPattern) || [];
    if (feats.length > 0) {
        const uniqueFeats = [...new Set(feats.map(f => f.toLowerCase()))];
        // Replace all with unique set
        title = title.replace(featPattern, '');
        if (uniqueFeats.length > 0) {
            title = title.trim() + ' ' + uniqueFeats.map(f => {
                // Capitalize properly
                const parts = f.split('.');
                return parts[0] + '. ' + parts[1].charAt(0).toUpperCase() + parts[1].slice(1);
            }).join(' ');
        }
    }

    // Remove any trailing junk
    title = title.replace(/\s*\(Official[^)]*\)/gi, '')
                 .replace(/\s*\(Audio[^)]*\)/gi, '')
                 .replace(/\s*\(Video[^)]*\)/gi, '')
                 .trim();

    sendToBoxScreen({
        videoId,
        artist: artist || 'Unknown',
        title: title || 'Unknown',
        position: Math.round(position * 10) / 10,
        duration: Math.round(document.querySelector('video.html5-main-video')?.duration || 0),
        timestamp: Date.now()
    });

    lastPosition = position;
    lastVideoId = videoId;
}, 500);

console.log('[BoxScreen] Watching YouTube...');
