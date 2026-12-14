import re, collections, sys
t = open(sys.argv[1]).read()
OUT = {'X', 'Y', 'Q', 'Q_N', 'COUT', 'SUM', 'HI', 'LO', 'GCLK', 'Z'}
SKIP = {'VPWR', 'VGND', 'VPB', 'VNB'}
inst = re.compile(r'(sky130_fd_sc_hd__\w+)\s+(\S+)\s*\((.*?)\)\s*;', re.S)
pin = re.compile(r'\.(\w+)\(\s*([^()\s]+)\s*\)')
loads = collections.defaultdict(int)
drv = {}
for m in inst.finditer(t):
    name, body = m.group(2), m.group(3)
    for p, n in pin.findall(body):
        if p in OUT:
            drv[n] = name
        else:
            loads[n] += 1
rows = [(c, n) for n, c in loads.items() if n not in SKIP]
for c, n in sorted(rows, reverse=True)[:14]:
    print(c, n, '<-', drv.get(n, '-'))
