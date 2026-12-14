#!/usr/bin/env python3
"""Phase 6: one markdown table from the logs in /srv/models/phase6/logs. Usage: summarize.py [dir]"""
import os, re, sys

W = sys.argv[1] if len(sys.argv) > 1 else '/srv/models/phase6'
L = os.path.join(W, 'logs')

def grab(path, pattern, group=1):
    try:
        m = re.search(pattern, open(path, errors='replace').read(), re.M)
        return m.group(group) if m else None
    except FileNotFoundError:
        return None

rows = []
for f in sorted(os.listdir(L)):
    m = re.fullmatch(r'kld-([A-Za-z0-9_-]+?)\.log', f)
    if not m:
        continue
    n = m.group(1); k = os.path.join(L, f)
    size = os.path.getsize(os.path.realpath(os.path.join(W, n + '.gguf'))) / 2**30
    bpw = grab(os.path.join(L, f'q-{n}.log'), r'quant size\s*=\s*[\d.]+ MiB \(\s*([\d.]+) BPW\)')
    bench = os.path.join(L, f'bench-{n}.md')
    def bt(test):
        lines = [l for l in open(bench)] if os.path.exists(bench) else []
        hit = [l for l in lines if f'| {test} ' in l or f'|{test}|' in l.replace(' ', '')]
        if not hit:
            return None, None
        cols = [c.strip() for c in hit[-1].strip().strip('|').split('|')]
        return cols[-1].split(' ±')[0], cols[4] if len(cols) > 6 else None   # t/s, ngl column
    pp, ngl = bt('pp512'); tg, _ = bt('tg128')
    rows.append(dict(
        name=n, size=size, bpw=bpw,
        ppl=grab(k, r'^Mean PPL\(Q\)\s*:\s*([\d.]+)'),
        ratio=grab(k, r'^Mean PPL\(Q\)/PPL\(base\)\s*:\s*([\d.]+)'),
        kld=grab(k, r'^Mean\s+KLD:\s*([\d.]+)'),
        kld99=grab(k, r'^99\.0%\s+KLD:\s*([\d.]+)'),
        top=grab(k, r'^Same top p:\s*([\d.]+)'),
        pp=pp, tg=tg, ngl=ngl))

base = grab(os.path.join(L, 'kld-Q8_0.log'), r'^Mean PPL\(base\)\s*:\s*([\d.]+)') or \
       grab(os.path.join(L, 'kld-Q4_0.log'), r'^Mean PPL\(base\)\s*:\s*([\d.]+)')
print(f'BF16 reference: PPL {base} on the same tokens (8.66 GiB file, 16 bits per weight).\n')
print('| Quant | File GiB | Bits/weight | PPL | PPL / BF16 | Mean KLD | 99% KLD | Same top token | Prompt tok/s | Gen tok/s |')
print('|---|---|---|---|---|---|---|---|---|---|')
for r in sorted(rows, key=lambda r: -r['size']):
    sp = '' if r['ngl'] in (None, '99') else f" (ngl {r['ngl']})"
    print(f"| {r['name']} | {r['size']:.2f} | {r['bpw'] or '-'} | {r['ppl']} | {r['ratio']} | {r['kld']} | "
          f"{r['kld99']} | {r['top']}% | {r['pp'] or '-'}{sp} | {r['tg'] or '-'}{sp} |")
