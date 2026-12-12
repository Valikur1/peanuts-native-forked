"""An encrypted IoStore container gets a key from main, or from the pak beside it (uepak.find_toc_key, Toc.read).

DRAGON QUEST MONSTERS: The Withered World is one encrypted .utoc beside one .pak with an encrypted index, both opened with a key main holds. Before this, uepak.io_tocs returned every
container keyless, so the first shader library chunk raised "the container is encrypted and no key was given" and the whole split ended with code 1.

The real aes_decrypt goes through _nxaes on the phone and CommonCrypto on the Mac; neither exists in a test sandbox, so it is replaced here with AES-256 ECB from `cryptography`, which is the
same cipher. Everything else is the module's own code.
"""
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / 'dm/gfx/tools'))
import uepak

# no _nxaes and no CommonCrypto in a test sandbox: the same cipher from `cryptography`
uepak.aes_decrypt = lambda key, data: (lambda d: d.update(data) + d.finalize())(Cipher(algorithms.AES(key), modes.ECB()).decryptor())

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_uepak_iostore import chunk_id, library, LIB, GROUP   # noqa: E402  the same synthetic ChunkIDs and library

KEY = bytes(range(32))
OTHER_KEY = bytes(range(32, 64))


def ecb_encrypt(key, data):
    pad = -len(data) % 16
    e = Cipher(algorithms.AES(key), modes.ECB()).encryptor()
    return e.update(data + bytes(pad)) + e.finalize()


def ecb_decrypt(key, data):
    d = Cipher(algorithms.AES(key), modes.ECB()).decryptor()
    return d.update(data) + d.finalize()


GAME_GUID = bytes(range(16, 32))   # a game's key GUID: the all-zero one means Unreal's default key


def encrypted_container(root, name, chunks, key, guid=GAME_GUID, version=8, block=4096):
    """A minimal encrypted TOC: every chunk in its own block, each block AES-256-ECB encrypted like Unreal writes it (padded to 16 bytes)."""
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    head = bytearray(144)
    head[:16] = uepak.TOC_MAGIC
    head[16] = version
    struct.pack_into('<9I', head, 20, 144, len(chunks), len(chunks), 12, 0, 32, block, 0, 1)
    head[64:80] = guid
    head[80] = 2                      # encrypted
    ids, ranges, blocks, data = bytearray(), bytearray(), bytearray(), bytearray()
    for i, (gid, raw) in enumerate(chunks):
        ids += gid
        ranges += (i * block).to_bytes(5, 'big') + len(raw).to_bytes(5, 'big')
        stored = ecb_encrypt(key, raw) if key else raw
        blocks += len(data).to_bytes(5, 'little') + len(raw).to_bytes(3, 'little') + len(raw).to_bytes(3, 'little') + bytes([0])
        data += stored + bytes(block - len(stored))   # one block each, as the block size above says
    path.write_bytes(head + ids + ranges + blocks)
    path.with_suffix('.ucas').write_bytes(data)
    return path


def plain_container(root, name, chunks, version=8, block=4096):
    """The same layout, unencrypted (a control)."""
    return encrypted_container(root, name, chunks, None, guid=bytes(16), version=version, block=block)


class TocKey(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name); self.romfs = self.root / 'RomFS'; self.romfs.mkdir()

    def test_opens_with_the_key_of_the_pak_beside_it(self):
        """The Square Enix shape: pakchunk0-Switch.pak and pakchunk0-Switch.utoc share one key, which Keys reads out of main."""
        encrypted_container(self.romfs / 'Blossom/Content/Paks', 'pakchunk0-Switch.utoc',
                            [(GROUP, b'LSLG' + bytes(60)), (LIB, library([(GROUP, b'x' * 64, b'x' * 64)]))], KEY)
        toc = uepak.Toc(str(self.romfs / 'Blossom/Content/Paks/pakchunk0-Switch.utoc'))
        self.assertTrue(toc.encrypted and toc.key is None)
        self.assertFalse(uepak.toc_opens(OTHER_KEY, toc), 'a key that is not the one it was written with must not be taken')
        self.assertTrue(uepak.toc_opens(KEY, toc), 'the key it was written with opens it')

    def test_a_keyless_container_no_longer_kills_the_build(self):
        """break_ok: the chunk read says which container, as an exception job can catch, instead of ending the tool."""
        toc = uepak.Toc(str(encrypted_container(self.romfs, 'Game.utoc', [(LIB, library([]))], KEY)))
        with self.assertRaises(uepak.TocKeyless) as cm:
            toc.read(0, break_ok=True)
        self.assertIn('Game.utoc', str(cm.exception))
        self.assertIn('no key of this game opens it', str(cm.exception))
        with self.assertRaises(ValueError):          # without break_ok it stays the old hard error
            toc.read(0)

    def test_unreal_default_key_guid_is_never_given_a_game_key(self):
        """A container whose header names the all-zero GUID was written with Unreal's default key; a game's main does not hold it."""
        encrypted_container(self.romfs, 'Default.utoc', [(LIB, library([]))], None, guid=bytes(16))

        class Keys:                                  # main that holds KEY, and would happily hand it out
            mains, imgs = ['main'], {}
            def __call__(self, pak): return KEY

        with patch.object(uepak, 'nso_image', side_effect=AssertionError('must not search main for a default-key container')):
            found = uepak.find_toc_key(Keys(), uepak.io_tocs(self.romfs))
        self.assertEqual(found, {str(self.romfs / 'Default.utoc'): None})

    def test_find_toc_key_tries_the_pak_beside_it_first(self):
        """DRAGON QUEST MONSTERS: the .pak's index key is the container's key, so Keys is asked about the pak and the container is checked against it."""
        d = self.romfs / 'Blossom/Content/Paks'
        encrypted_container(d, 'pakchunk0-Switch.utoc', [(GROUP, b'LSLG'), (LIB, library([]))], KEY)
        asked = []

        class Keys:
            mains, imgs = ['main'], {}
            def __call__(self, pak):
                asked.append(Path(pak).name)
                return KEY if Path(pak).name == 'pakchunk0-Switch.pak' else OTHER_KEY

        (d / 'pakchunk0-Switch.pak').write_bytes(b'not really a pak')   # exists, so Keys is asked about it
        found = uepak.find_toc_key(Keys(), uepak.io_tocs(self.romfs))
        self.assertEqual(asked, ['pakchunk0-Switch.pak'], 'the pak beside the container is the first source')
        self.assertEqual(found, {str(d / 'pakchunk0-Switch.utoc'): KEY})

    def test_two_containers_share_the_key_found_once(self):
        """A second encrypted container tries the key the first one opened with before searching main again."""
        d = self.romfs / 'Paks'
        encrypted_container(d, 'a-Switch.utoc', [(LIB, library([]))], KEY)
        encrypted_container(d, 'b-Switch.utoc', [(LIB, library([]))], KEY)
        tocs = uepak.io_tocs(self.romfs)
        self.assertEqual([t.key for t in tocs], [None, None], 'io_tocs alone gives no key')

        searches = []
        class Keys:
            mains, imgs = ['main'], {}
            def __call__(self, pak): raise AssertionError('no pak beside these containers')

        with patch.object(uepak, 'nso_image', return_value=(b'\0' * 64, 0, 64)):
            with patch.object(uepak, 'toc_code_keys', side_effect=lambda *a: iter([KEY])) as cc:
                found = uepak.find_toc_key(Keys(), tocs)
                self.assertEqual(cc.call_count, 1, 'main is searched once; the second container reuses the key')
        self.assertEqual(found, {str(d / 'a-Switch.utoc'): KEY, str(d / 'b-Switch.utoc'): KEY})


if __name__ == '__main__':
    unittest.main()
