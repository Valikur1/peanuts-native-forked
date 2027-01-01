"""Chunked shader package indexing against the original non-overlapping marker semantics."""
import ast
import os
from pathlib import Path
import random
import re
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]

class Records(unittest.TestCase):
    def test_chunk_boundaries_and_overlap(self):
        source = (ROOT / 'dm/gfx/tools/dmsh_build.py').read_text()
        fn = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == 'record_index')
        ns = {'os': os, 're': re}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[fn], type_ignores=[])), '<builder>', 'exec'), ns)
        marker = b'BTCDBTCD'; chunk = 1 << 20; rng = random.Random(84519)
        fixtures = [b'', marker, b'BTCDBTCDBTCD', marker + b'x' * (chunk - len(marker)) + marker,
                    b'x' * (chunk - 4) + marker + marker]
        for i in range(100):
            data = bytearray(b'x' * (chunk + 120))
            for p in [rng.randrange(100), *(chunk + rng.randrange(-30, 30) for _ in range(25)), chunk + 100]:
                data[p:p + len(marker)] = marker
            if i % 3 == 0: data[chunk - 8:chunk + 4] = b'BTCDBTCDBTCD'
            fixtures.append(bytes(data))
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / 'package'
            for data in fixtures:
                path.write_bytes(data)
                fd, offsets = ns['record_index'](str(path))
                try: self.assertEqual(offsets, [m.start() for m in re.finditer(marker, data)] + [len(data)])
                finally: os.close(fd)

if __name__ == '__main__': unittest.main()
