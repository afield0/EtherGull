# SPDX-License-Identifier: GPL-2.0-only
from boot_time import Capture, LINUX

factory = b'HELLO! BOOT0\nU-Boot 2023\nStarting kernel ...\n'
fast = b'DDR3 start\nFast SD / SD\n'+LINUX
nand = b'DDR3 start\nNAND / NAND\n'+LINUX
login = b'ethergull login:'
for route, prefix in [('factory',factory), ('fast-sd',fast), ('nand',nand)]:
    cap = Capture(route)
    cap.feed(prefix[:5],4)
    cap.feed(prefix[5:-5],5)
    cap.feed(prefix[-5:]+login,6.23)
    assert cap.result()['handoff']==1.23 and cap.result()['carrier'] is None
    cap.feed(b'EtherGull backlight at 3.12s',8)
    assert cap.result()['backlight']==3

for bad in (fast+factory, fast+fast, fast+b'Kernel panic', LINUX+fast, login+fast, factory):
    try:
        Capture('fast-sd').feed(bad,1)
    except ValueError:
        continue
    raise AssertionError(bad)
print('Boot timing partial messages, missing events and false boot rejection passed')

for bad in (nand.replace(b'NAND / NAND', b'NAND / SD'), nand+b'rcu: detected stall',
            nand.replace(b'NAND / NAND', b'FEL / NAND verified'), factory):
    try:
        Capture('nand').feed(bad+login,1)
    except ValueError:
        continue
    raise AssertionError(bad)
print('NAND route, fallback and stall checks passed')

cap = Capture('nand')
steps = b'locking\r\ncontroller\r\npads\r\ndfi\r\ntrain\r\nDDR3 trained\r\nDDR3 address test OK\r\n'
cap.feed(b'DDR3 start\r\nlock', 10)
cap.feed(steps[4:]+b'DDR3 933 MHz\r\n', 10.5)
cap.feed(steps[:-4], 11)
assert cap.phase_result()['933_tested'] is None
cap.feed(steps[-4:]+b'NAND mapped\r\nNAND / NAND\r\n'+LINUX+login, 11.25)
phases = cap.phase_result()
assert phases['480_start']==0 and phases['480_tested']==0.5
assert phases['933_start']==0.5 and phases['933_trained']==1
assert phases['933_tested']==phases['nand_mapped']==1.25
assert cap.result()['handoff']==1.25
print('Two DDR passes, split markers and NAND mapping timing passed')
assert phases['nand_read'] is None
cap = Capture('nand')
cap.feed(b'DDR3 start\r\n'+steps+b'DDR3 933 MHz\r\n'+steps, 1)
cap.feed(b'DDR selector ready\r\nChecking SD then NAND\r\nNAND mapped\r\n', 1.5)
cap.feed(b'NAND payload read\r\n', 2)
cap.feed(b'Selected NAND\r\nNAND / NAND\r\n'+LINUX+login, 2.25)
assert cap.phase_result()['nand_read']==1 and cap.result()['handoff']==1.25
