"""Keep NSS I/O on RD28 without the routed flow accelerator or its ethtool hook."""
from pathlib import Path
import sys

base = Path(sys.argv[1]) / 'package/nss/nss-tools'
mk = base / 'Makefile'
plane = base / 'files/nss-dwmac-up'
dep = '+kmod-qca-nss-ecm +kmod-qca-nss-drv-vlan-mgr'
text = mk.read_text()
if text.count(dep) != 1:
    raise SystemExit('Unexpected dependencies in nss-tools-dwmac')
mk.write_text(text.replace(dep, '+kmod-qca-nss-drv-vlan-mgr'))
script = plane.read_text()
for start, stop in (
    ('modprobe ecm front_end_selection=', '# The PPPoE manager only learns'),
    ('# Ports the user wants left on the Linux path', '# SQM queues of the NSS script'),
):
    i = script.index(start)
    j = script.index(stop, i)
    script = script[:i] + script[j:]
assert 'modprobe ecm' not in script
assert 'wifi_sync_netifd' in script and 'modprobe qca-dsa-nss' in script
plane.write_text(script)
