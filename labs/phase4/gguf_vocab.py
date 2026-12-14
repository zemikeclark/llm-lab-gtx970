#!/usr/bin/env python3
"""Read the tokenizer facts from a GGUF file header, with no libraries.

GGUF layout: magic 'GGUF', version u32, tensor count u64, kv count u64, then the kv pairs
(key string, value type u32, value), then tensor infos, then aligned tensor data.
Usage: gguf_vocab.py FILE...
"""
import struct, sys

SIZES = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}  # fixed-size types
FMT = {0: 'B', 1: 'b', 2: 'H', 3: 'h', 4: 'I', 5: 'i', 6: 'f', 7: '?', 10: 'Q', 11: 'q', 12: 'd'}
STRING, ARRAY = 8, 9

def rd(f, fmt):
    return struct.unpack('<' + fmt, f.read(struct.calcsize(fmt)))[0]

def rstr(f):
    return f.read(rd(f, 'Q')).decode('utf-8', 'replace')

def value(f, t):
    if t == STRING:
        return rstr(f)
    if t == ARRAY:
        et, n = rd(f, 'I'), rd(f, 'Q')
        if et == STRING:
            for _ in range(n):
                f.seek(rd(f, 'Q'), 1)   # skip the strings, keep only the count
        else:
            f.seek(SIZES[et] * n, 1)
        return f'[{n} items]'
    return rd(f, FMT[t])

WANT = ('general.architecture', 'tokenizer.ggml.model', 'tokenizer.ggml.pre',
        'tokenizer.ggml.tokens', 'tokenizer.ggml.merges', 'tokenizer.ggml.add_bos_token')

for path in sys.argv[1:]:
    with open(path, 'rb') as f:
        assert f.read(4) == b'GGUF', 'not a GGUF file'
        ver, ntens, nkv = rd(f, 'I'), rd(f, 'Q'), rd(f, 'Q')
        kv = {}
        for _ in range(nkv):
            k = rstr(f)
            kv[k] = value(f, rd(f, 'I'))
    print(path.rsplit('/', 1)[-1], f'v{ver} tensors={ntens} kv={nkv}',
          ' '.join(f'{k.split(".")[-1]}={kv[k]}' for k in WANT if k in kv))
