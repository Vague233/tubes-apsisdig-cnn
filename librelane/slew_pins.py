import collections, re, sys
run = sys.argv[1]
corner = sys.argv[2] if len(sys.argv) > 2 else 'max_ss_100C_1v60'
t = open(f'{run}/final/nl/cnn_core.nl.v').read()
inst = re.compile(r'sky130_fd_sc_hd__(\w+)\s+(\S+)\s*\((.*?)\)\s*;', re.S)
pin = re.compile(r'\.(\w+)\(\s*([^()]*?)\s*\)')
OUT = {'X', 'Y', 'Q'}
typ, drvnet, nload = {}, {}, collections.Counter()
for m in inst.finditer(t):
    b, name, body = m.groups()
    typ[name] = re.sub(r'_\d+$', '', b)
    for p, n in pin.findall(body):
        if p in OUT: drvnet[(name, p)] = n
        else: nload[n] += 1
rpt = open(f'{run}/55-openroad-stapostpnr/{corner}/checks.rpt').read()
sec = rpt.split('\nmax slew\n')[1].split('\nmax fanout')[0]
rows = re.findall(r'^(\S+)/(\w+)\s+([\d.]+)\s+([\d.]+)\s+(-[\d.]+) \(VIOLATED\)', sec, re.M)
drv = [r for r in rows if r[1] in OUT]
print(f'run {run}, corner {corner}')
print('pin melanggar max-slew       :', len(rows))
print('net melanggar (pin pengemudi):', len(drv))
print('tipe sel pengemudi           :', dict(collections.Counter(typ[r[0]] for r in drv)))
print('awalan nama instans          :', dict(collections.Counter(re.sub(r'\d+$', '', r[0]) for r in drv)))
print('fanout net pelanggar         :', dict(sorted(collections.Counter(nload[drvnet[(r[0], r[1])]] for r in drv).items())))
print('slew terburuk / terkecil (ns): %.3f / %.3f (batas 0.75)' % (max(float(r[3]) for r in rows), min(float(r[3]) for r in rows)))
