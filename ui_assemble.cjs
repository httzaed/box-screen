// La page du dashboard assemblée, pour les tests Node (même règle que ui_assemble.py).
//   const page = require('./ui_assemble.cjs').page();
//   node ui_assemble.cjs --verifie   vérifie que chaque <script> de la page est du JavaScript valide
//   node ui_assemble.cjs --sha       empreinte de la page (la même que python3 ui_assemble.py --sha)
const fs = require('node:fs');
const path = require('node:path');

const INCLURE = /(?:\/\*|<!--)@inclure (ui\/[A-Za-z0-9_.\/-]+)(?:\*\/|-->)(?:\r?\n)?/g;

function octets(dossier = __dirname) {
    const squelette = fs.readFileSync(path.join(dossier, 'ui', 'page.html'));
    const texte = squelette.toString('latin1');          // un octet = un caractère : les positions restent justes
    const parts = [];
    let pos = 0;
    for (const m of texte.matchAll(INCLURE)) {
        if (m[1].split('/').includes('..')) throw new Error('Chemin refusé dans ui/page.html : ' + m[1]);
        parts.push(squelette.subarray(pos, m.index));
        let data = fs.readFileSync(path.join(dossier, m[1]));
        if (data.length && data[data.length - 1] !== 10) data = Buffer.concat([data, Buffer.from('\r\n')]);
        parts.push(data);
        pos = m.index + m[0].length;
    }
    parts.push(squelette.subarray(pos));
    return Buffer.concat(parts);
}

// Le texte de la page, comme le donnait fs.readFileSync('phosphor_ui.html', 'utf8').
function page(dossier) { return octets(dossier).toString('utf8'); }

function scripts(texte) {
    const out = [];
    for (const m of texte.matchAll(/<script>([\s\S]*?)<\/script>/g)) out.push({ ligne: texte.slice(0, m.index).split('\n').length, source: m[1] });
    return out;
}

module.exports = { octets, page, scripts };

if (require.main === module) {
    const vm = require('node:vm');
    if (process.argv.includes('--sha')) {
        console.log(require('node:crypto').createHash('sha256').update(octets()).digest('hex'));
    } else if (process.argv.includes('--verifie')) {
        let soucis = 0;
        const liste = scripts(page());
        for (const s of liste) {
            try { new vm.Script(s.source); } catch (e) { soucis++; console.log(`PROBLÈME : le script qui commence ligne ${s.ligne} de la page n'est pas valide : ${e.message}`); }
        }
        if (!soucis) console.log(`OK : ${liste.length} scripts valides`);
        process.exit(soucis ? 1 : 0);
    } else {
        console.log('Usage : node ui_assemble.cjs --verifie | --sha');
    }
}
