# SPDX-License-Identifier: GPL-2.0-only
"""One LZ4 block for the FEL rehearsal only. NAND stores normal eGON bytes."""
import subprocess
import sys
from pathlib import Path
from image import ENTRY


def compress(body):
    if not 0<len(body)<=0x48000-0x40000-ENTRY:
        raise ValueError('FEL output overlaps launcher')
    frame=subprocess.check_output(['lz4','-12','-c','-B4','--no-frame-crc','-'],input=body)
    if (frame[:6]!=bytes.fromhex('04224d186040') or frame[-4:]!=bytes(4)
            or int.from_bytes(frame[7:11],'little')!=len(frame)-15):
        raise ValueError('expected one compressed block')
    return frame[11:-4]


if __name__=='__main__':
    folder=Path(sys.argv[1])
    body=(folder/'ddr-selector.raw').read_bytes()[ENTRY:]
    (folder/'body.lz4').write_bytes(compress(body))
    (folder/'size.h').write_text(f'#define OUTPUT_SIZE {len(body)}u\n')
