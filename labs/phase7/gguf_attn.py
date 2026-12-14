#!/usr/bin/env python3
"""Print the attention settings that set the KV cache size. Usage: gguf_attn.py FILE..."""
import struct, sys
SZ = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
FM = {0: 'B', 1: 'b', 2: 'H', 3: 'h', 4: 'I', 5: 'i', 6: 'f', 7: '?', 10: 'Q', 11: 'q', 12: 'd'}
def rd(f, fmt): return struct.unpack('<' + fmt, f.read(struct.calcsize(fmt)))[0]
def rs(f): return f.read(rd(f, 'Q')).decode('utf-8', 'replace')
def val(f, t):
    if t == 8: return rs(f)
    if t == 9:
        et, n = rd(f, 'I'), rd(f, 'Q')
        if et == 8:
            for _ in range(n): f.seek(rd(f, 'Q'), 1)
            return f'[{n} strings]'
        if n <= 64: return [rd(f, FM[et]) for _ in range(n)]
        f.seek(SZ[et] * n, 1); return f'[{n} items]'
    return rd(f, FM[t])
KEYS = ('block_count', 'context_length', 'embedding_length', 'head_count', 'head_count_kv',
        'key_length', 'value_length', 'sliding_window', 'sliding_window_pattern',
        'shared_kv_layers', 'key_length_swa', 'value_length_swa', 'rope')
for p in sys.argv[1:]:
    with open(p, 'rb') as f:
        assert f.read(4) == b'GGUF'; rd(f, 'I'); rd(f, 'Q'); n = rd(f, 'Q')
        print('==', p.rsplit('/', 1)[-1])
        for _ in range(n):
            k = rs(f); v = val(f, rd(f, 'I'))
            if k.startswith('general.architecture') or any(x in k.split('.', 1)[-1] for x in KEYS):
                print(f'  {k} = {v}')
