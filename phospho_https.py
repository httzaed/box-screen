"""Le serveur en https (port 7443), pour que la page /phospho garde l'écran de l'iPhone allumé.

Pourquoi : la fonction « garder l'écran allumé » des navigateurs (wakeLock) n'existe que sur une adresse
en https. Sur le wifi, la page est en http (http://<adresse du PC>:7420/phospho) : elle n'y a pas droit.

Comment :
1. Une autorité locale (dossier `https/`, hors git) : `ca.crt` (public) et `ca.key` (secret, ne quitte
   jamais le PC). Elle est faite une seule fois.
2. Un certificat pour le serveur, signé par cette autorité, valable pour les adresses actuelles du PC.
   Refait tout seul si l'adresse du PC change ou s'il expire bientôt. L'iPhone n'a rien à refaire.
3. L'iPhone installe `ca.crt` une seule fois : http://<adresse du PC>:7420/phospho/certificat
   (puis Réglages : installer le profil, et activer la confiance totale).
4. Même serveur que le port 7420 (mêmes routes), mais en https sur le port 7443.

Il faut le paquet `cryptography` (python3 -m pip install cryptography). Sans lui, pas de https,
le reste marche comme avant.

Test : python3 -m unittest test_phospho_https
"""
import datetime
import ipaddress
import re
import socket
import ssl
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

ICI = Path(__file__).parent
DIR = ICI / "https"
PORT = 7443
NOM = "Box Screen (Phospho)"
DUREE_SERVEUR = 800          # jours : l'iPhone refuse plus de 825 jours
MARGE = 30                   # jours : refait le certificat s'il expire avant


def adresses():
    """Les adresses IPv4 du PC sur le réseau de la maison (sans 127.x ni 169.254.x)."""
    vues = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("192.0.2.1", 9))          # rien n'est envoyé : ça choisit juste la carte réseau
            vues.add(s.getsockname()[0])
        finally:
            s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            vues.add(info[4][0])
    except OSError:
        pass
    garde = []
    for a in vues:
        try:
            ip = ipaddress.ip_address(a)
        except ValueError:
            continue
        if not ip.is_loopback and not ip.is_link_local:
            garde.append(a)
    return sorted(garde)


def _noms(cert):
    from cryptography import x509
    try:
        ext = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except x509.ExtensionNotFound:
        return set(), set()
    return set(ext.get_values_for_type(x509.DNSName)), {str(i) for i in ext.get_values_for_type(x509.IPAddress)}


def _ecrire(path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


def _maintenant():
    return datetime.datetime.now(datetime.timezone.utc)


def _autorite():
    """Charge l'autorité locale, ou la crée la première fois. Rend (clé, certificat)."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    kf, cf = DIR / "ca.key", DIR / "ca.crt"
    if kf.is_file() and cf.is_file():
        return (serialization.load_pem_private_key(kf.read_bytes(), None), x509.load_pem_x509_certificate(cf.read_bytes()))
    cle = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    nom = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, NOM), x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Box Screen")])
    t = _maintenant()
    cert = (x509.CertificateBuilder().subject_name(nom).issuer_name(nom).public_key(cle.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(t - datetime.timedelta(days=1)).not_valid_after(t + datetime.timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True, content_commitment=False,
                                         key_encipherment=False, data_encipherment=False, key_agreement=False,
                                         encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(cle.public_key()), critical=False)
            .sign(cle, hashes.SHA256()))
    DIR.mkdir(exist_ok=True)
    _ecrire(kf, cle.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                  serialization.NoEncryption()))
    _ecrire(cf, cert.public_bytes(serialization.Encoding.PEM))
    return cle, cert


def preparer(ips=None):
    """Prépare les certificats. Rend (certificat du serveur, clé du serveur) en chemins. Exige `cryptography`."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
    ips = sorted(set(adresses() if ips is None else ips) | {"127.0.0.1"})
    dns = {"localhost"}
    hote = socket.gethostname().lower()
    if re.fullmatch(r"[a-z0-9-]{1,63}", hote):            # nom du PC (ex. desktop-abc.local), s'il est simple
        dns.add(hote + ".local")
    ca_cle, ca = _autorite()
    cf, kf = DIR / "serveur.crt", DIR / "serveur.key"
    if cf.is_file() and kf.is_file():
        try:
            vieux = x509.load_pem_x509_certificate(cf.read_bytes())
            n_dns, n_ips = _noms(vieux)
            fin = getattr(vieux, "not_valid_after_utc", None) or vieux.not_valid_after.replace(tzinfo=datetime.timezone.utc)
            if set(ips) <= n_ips and dns <= n_dns and fin - _maintenant() > datetime.timedelta(days=MARGE) \
                    and vieux.issuer == ca.subject:
                return cf, kf
        except Exception:
            pass
    cle = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    t = _maintenant()
    noms = [x509.DNSName(d) for d in sorted(dns)] + [x509.IPAddress(ipaddress.ip_address(i)) for i in ips]
    cert = (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Box Screen")]))
            .issuer_name(ca.subject).public_key(cle.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(t - datetime.timedelta(days=1)).not_valid_after(t + datetime.timedelta(days=DUREE_SERVEUR))
            .add_extension(x509.SubjectAlternativeName(noms), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.KeyUsage(digital_signature=True, key_encipherment=True, content_commitment=False,
                                         data_encipherment=False, key_agreement=False, key_cert_sign=False, crl_sign=False,
                                         encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_cle.public_key()), critical=False)
            .sign(ca_cle, hashes.SHA256()))
    _ecrire(kf, cle.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                  serialization.NoEncryption()))
    _ecrire(cf, cert.public_bytes(serialization.Encoding.PEM) + ca.public_bytes(serialization.Encoding.PEM))
    return cf, kf


def certificat_autorite():
    """Le certificat public de l'autorité (à installer sur l'iPhone), ou None s'il n'existe pas encore."""
    try:
        return (DIR / "ca.crt").read_bytes()
    except OSError:
        return None


class _ServeurTLS(ThreadingHTTPServer):
    """Le même serveur, en https. La poignée de main se fait dans le fil de chaque requête : un client
    lent ou qui refuse le certificat ne bloque pas les autres."""
    daemon_threads = True

    def __init__(self, adresse, handler, contexte):
        self.contexte = contexte
        super().__init__(adresse, handler)

    def finish_request(self, request, client_address):
        request.settimeout(15)
        try:
            tls = self.contexte.wrap_socket(request, server_side=True)
        except (ssl.SSLError, OSError):
            return
        try:
            tls.settimeout(None)
            super().finish_request(tls, client_address)
        finally:
            try:
                tls.close()
            except OSError:
                pass


def start(handler, port=PORT):
    """Lance le serveur https dans un fil. Rend le serveur, ou None (pas de `cryptography`, erreur)."""
    ip = (adresses() or ["<adresse du PC>"])[0]
    sans = f"[IPHONE] Ouvre : http://{ip}:7420/phospho"
    try:
        cf, kf = preparer()
    except ImportError:
        print(sans)
        print("[IPHONE CERT] Pas de https (écran qui s'éteint) : python3 -m pip install cryptography")
        return None
    except Exception as e:
        print(sans)
        print(f"[IPHONE CERT] Certificats impossibles : {e}")
        return None
    try:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(str(cf), str(kf))
        serveur = _ServeurTLS(("0.0.0.0", port), handler, ctx)
    except Exception as e:
        print(sans)
        print(f"[IPHONE CERT] https impossible sur le port {port} : {e}")
        return None
    threading.Thread(target=serveur.serve_forever, daemon=True, name="https_server").start()
    # Le cadre IPHONE de la console (launcher_console.py)
    print(f"[IPHONE] Ouvre : https://{ip}:{port}/phospho")
    print(f"[IPHONE CERT] Certificat, une seule fois : http://{ip}:7420/phospho/certificat")
    return serveur
