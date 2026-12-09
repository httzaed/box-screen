"""Tests de phospho_https.py : certificats et serveur en https pour la page /phospho.

Lancer : python3 -m unittest test_phospho_https
"""
import http.client
import ssl
import tempfile
import unittest
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from unittest import mock

import phospho_https

try:
    import cryptography  # noqa: F401
    AVEC = True
except ImportError:
    AVEC = False


class _Bonjour(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        corps = b"bonjour"
        self.send_response(200)
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)


class AdressesTest(unittest.TestCase):
    def test_pas_de_boucle_locale(self):
        for a in phospho_https.adresses():
            self.assertFalse(a.startswith("127.") or a.startswith("169.254."), a)


@unittest.skipUnless(AVEC, "paquet cryptography absent")
class CertificatsTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        p = mock.patch.object(phospho_https, "DIR", Path(self.d.name) / "https")
        p.start()
        self.addCleanup(p.stop)

    def test_pas_de_certificat_avant(self):
        self.assertIsNone(phospho_https.certificat_autorite())

    def test_faits_une_fois_puis_gardes(self):
        cf, kf = phospho_https.preparer(["192.168.1.23"])
        ca = phospho_https.certificat_autorite()
        self.assertTrue(ca.startswith(b"-----BEGIN CERTIFICATE-----"))
        avant = cf.read_bytes()
        phospho_https.preparer(["192.168.1.23"])
        self.assertEqual(cf.read_bytes(), avant)
        self.assertEqual(phospho_https.certificat_autorite(), ca)

    def test_nouvelle_adresse_nouveau_certificat_meme_autorite(self):
        from cryptography import x509
        cf, _ = phospho_https.preparer(["192.168.1.23"])
        ca = phospho_https.certificat_autorite()
        phospho_https.preparer(["192.168.1.40"])
        self.assertEqual(phospho_https.certificat_autorite(), ca)   # l'iPhone n'a rien à refaire
        cert = x509.load_pem_x509_certificate(cf.read_bytes())
        _, ips = phospho_https._noms(cert)
        self.assertIn("192.168.1.40", ips)
        self.assertLessEqual((cert.not_valid_after - cert.not_valid_before).days, 825)   # limite de l'iPhone

    def test_echange_chiffre_de_bout_en_bout(self):
        with mock.patch.object(phospho_https, "adresses", return_value=[]):
            serveur = phospho_https.start(_Bonjour, port=0)
        self.assertIsNotNone(serveur)
        self.addCleanup(serveur.server_close)
        self.addCleanup(serveur.shutdown)
        port = serveur.server_address[1]
        ctx = ssl.create_default_context(cadata=phospho_https.certificat_autorite().decode())
        c = http.client.HTTPSConnection("127.0.0.1", port, context=ctx, timeout=10)
        c.request("GET", "/phospho")
        r = c.getresponse()
        self.assertEqual((r.status, r.read()), (200, b"bonjour"))
        c.close()
        # Un client qui ne connaît pas le certificat est refusé, et le serveur répond encore après
        with self.assertRaises(ssl.SSLError):
            c2 = http.client.HTTPSConnection("127.0.0.1", port, context=ssl.create_default_context(), timeout=10)
            c2.request("GET", "/")
        c3 = http.client.HTTPSConnection("127.0.0.1", port, context=ctx, timeout=10)
        c3.request("GET", "/")
        self.assertEqual(c3.getresponse().status, 200)
        c3.close()


class SansPaquetTest(unittest.TestCase):
    def test_sans_cryptography_rien_ne_casse(self):
        with mock.patch.object(phospho_https, "preparer", side_effect=ImportError("cryptography")):
            self.assertIsNone(phospho_https.start(_Bonjour, port=0))


if __name__ == "__main__":
    unittest.main()
