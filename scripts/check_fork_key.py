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


def public_der(key):
    return key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)


def main(argv):
    if len(argv) != 3:
        raise SystemExit(__doc__)
    key_path, cert_path = argv[1], argv[2]
    try:
        key = serialization.load_pem_private_key(open(key_path, 'rb').read(), None)
    except Exception as e:
        raise SystemExit(f'{key_path}: not a PEM private key ({e})')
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
