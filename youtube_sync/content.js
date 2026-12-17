// content.js — Box Screen Lyrics Sync
// Reads YouTube video time and sends to localhost:7420

console.log('[BoxScreen] Lyrics sync loaded');

let lastPosition = -1;
let lastArtist = '';
let lastTitle = '';
let lastVideoId = '';

// music.youtube.com : une autre page, lue par musique.js
const SUR_MUSIC = window.location.hostname === 'music.youtube.com';

function getVideoId() {
    if (SUR_MUSIC && !document.querySelector('.ad-showing')) {
        const id = youtubeMusic.numero(document, window.location.href);
        if (id) return id;
    }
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

// Le temps dans le morceau : sur YouTube Music, pas celui de la vidéo (voir horloge() de musique.js)
function positionMorceau(video) {
    return SUR_MUSIC ? youtubeMusic.horloge(document, video, getVideoId()).position : video.currentTime;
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
// Seule une adresse de vidéo YouTube est acceptée. Sur YouTube Music, on reste sur YouTube Music.
function openIfAsked(response) {
    const id = (/^https:\/\/www\.youtube\.com\/watch\?v=([A-Za-z0-9_-]{11})$/.exec(response?.navigate || '') || [])[1];
    if (!id) return;
    const adresse = SUR_MUSIC ? 'https://music.youtube.com/watch?v=' + id : response.navigate;
    if (adresse === window.location.href) return;
    console.log('[BoxScreen] Phospho DJ:', adresse);
    // YouTube Music demande « Quitter le site ? » quand un morceau joue : Phospho resterait bloqué dessus
    if (SUR_MUSIC) window.addEventListener('beforeunload', e => e.stopImmediatePropagation(), {capture: true, once: true});
    window.location.href = adresse;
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
    let position = getPlaybackPosition();
    if (position === null) { sayAlive(); return; }

    const info = SUR_MUSIC ? youtubeMusic.stable(document, window.location.href) : getVideoInfo();
    if (!info) { sayAlive(); return; }   // YouTube Music : une pub, ou le morceau est en train de changer
    const videoId = info.videoId;
    const video = document.querySelector('video.html5-main-video');
    let duree = video?.duration;
    if (SUR_MUSIC) ({position, duree} = youtubeMusic.horloge(document, video, videoId));

    if (videoId !== lastVideoId) {
        console.log('[BoxScreen] Video:', videoId, 'Channel:', info.artist || info.channel, 'Title:', info.title);
    }

    const positionChanged = Math.abs(position - lastPosition) > 0.3;
    const videoChanged = videoId && videoId !== lastVideoId;

    if (!positionChanged && !videoChanged) return;

    let rawChannel = info.channel || '';
    let rawTitle = info.title || '';
    let artist = info.artist || '';      // YouTube Music donne l'artiste ; ailleurs, on le cherche plus bas
    let title = rawTitle;

    // Clean title first (remove YouTube/Music suffixes)
    title = title.replace(' - YouTube', '').replace(' | YouTube Music', '').trim();

    // Check if channel looks like an official artist channel
    const isOfficialChannel = rawChannel.includes('Topic') ||
                              rawChannel.includes('VEVO') ||
                              rawChannel.includes('Music');

    // Try to extract artist from title "Artist - Song" format
    if (!artist && title.includes(' - ')) {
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

    // « ft. X ft. X » → « ft. X ». Le nom de l'invité n'est jamais coupé ni déplacé (avant la 1.5, seul son
    // premier mot était gardé, à la fin : « ft. Ravyn Lenae » → « Lenae ft. ravyn », voir titres.py).
    title = title.replace(/(\bft\.\s+[^()\[\]]+?)(?:\s+\1)+(?=\s|$)/gi, '$1');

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
        duration: Math.round(duree || 0),
        music: SUR_MUSIC,                // la version de YouTube Music n'est pas toujours celle du clip
        timestamp: Date.now()
    });

    lastPosition = position;
    lastVideoId = videoId;
}, 500);

console.log('[BoxScreen] Watching YouTube...');
