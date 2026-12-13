#!/usr/bin/env python3
"""Refuse to sign a fork APK with a key that is not the fork's.

WHY THIS EXISTS
---------------
fix_dex_and_sign.py falls back to *generating* a key when the one it was given is missing
(load_or_create_key). In CI that fallback is dangerous: a run whose secret failed to arrive
would still produce a signed APK, and Android would refuse it with the same "package conflicts
with an existing package" the whole signing step exists to prevent. A wrong-key APK is worse
than no APK, because it looks like a finished build.

So the private key the workflow holds is compared with the certificate checked in at
peanuts/fork-signing/peanuts-forked.crt before anything is signed. The certificate is not a
secret -- it ships inside every APK it signs -- and it names the key the installed fork builds
already use, so this also catches a secret pasted from the wrong file.

Usage: check_fork_key.py <private key PEM> <certificate PEM>
Exit 0 when they are a pair, 1 with the reason when they are not.
"""
import sys

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization

FINGERPRINT = 'E55CE541325CB620946543426E452A30222C94BAADBC344F6EDE58C9DB4B0CFC'
# google_drive/key/README.txt: the fork keystore's password. Not a secret in any meaningful
# sense -- it protects a key that repository secrets already hold -- and it lets the p12 work.
P12_PASSWORD = b'peanutsforked'


def public_der(key):
    return key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)


def load_key(raw, path):
    """The private key, from a PEM key (BEGIN PRIVATE KEY) or a base64 PKCS#12.

    Both forms were handed out for this key -- google_drive/key/README.txt says "use
    peanuts-forked.p12", while fix_dex_and_sign.py reads a PEM pair -- so a secret holding
    either must work, and one holding the wrong this is what the error has to say. Without
    this, a correctly-pasted p12 fails as "not a PEM private key", which reads like no secret
    was set at all.
    """
    import base64
    from cryptography.hazmat.primitives.serialization import pkcs12
    import binascii

    text = raw.strip()
    if b'-----BEGIN' in text:
        kind = text.split(b'-----')[1].decode('ascii', 'replace')
        try:
            return serialization.load_pem_private_key(text, None)
        except Exception as e:
            raise SystemExit(f'{path}: a PEM {kind} that does not load ({e})')
    # not PEM: try base64 PKCS#12, which is what a .p12 file base64'd looks like
    try:
        blob = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError):
        head = text[:40].decode('utf-8', 'replace')
        raise SystemExit(f'{path}: neither a PEM key nor base64 PKCS#12 (starts {head!r})')
    for password in (P12_PASSWORD, None):
        try:
            key, _cert, _extra = pkcs12.load_key_and_certificates(blob, password)
        except Exception:
            continue
        if key is not None:
            return key
    raise SystemExit(f'{path}: base64 PKCS#12 that does not load with the fork keystore password')


def main(argv):
    if len(argv) != 3:
        raise SystemExit(__doc__)
    key_path, cert_path = argv[1], argv[2]
    raw = open(key_path, 'rb').read()
    key = load_key(raw, key_path)
    cert = x509.load_pem_x509_certificate(open(cert_path, 'rb').read())
    fp = cert.fingerprint(hashes.SHA256()).hex().upper()
    print(f'  fork key : {fp}')
    if fp != FINGERPRINT:
        raise SystemExit(f'{cert_path} is not the fork certificate ({fp}, expected {FINGERPRINT})')
    if public_der(key) != public_der(cert):
        raise SystemExit(f'{key_path} is not the private key of {fp}: refusing to sign')
    print('  secret   : matches the certificate')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
