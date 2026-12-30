# SPDX-License-Identifier: GPL-2.0-only
"""Host tests with fake USB topology, switch and launch processes."""
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
import unittest

import bench


class Bench(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.args = SimpleNamespace(action='sd', usb_path='1-2', cycle_hook=None,
                                    wait=5, tool='tool', sudo=False, retries=0, console='tty')

    def test_devices(self):
        self.assertIsNone(bench.find_device(None,self.root))
        for port in ('1-2','1-3'):
            node = self.root/port
            node.mkdir()
            for name, data in zip(('idVendor','idProduct','busnum','devnum'),('1f3a','efe8','1','6')):
                (node/name).write_text(data+'\n')
        with self.assertRaises(ValueError):
            bench.find_device(None,self.root)
        self.assertEqual(bench.find_device('1-2',self.root),('1-2','001:006'))
        (self.root/'1-2/idProduct').write_text('ffff')
        self.assertIsNone(bench.find_device('1-2',self.root))

    @patch('bench.subprocess.run')
    @patch('bench.subprocess.check_output')
    @patch('bench.find_device')
    def test_probe(self, find, version, cycle):
        find.return_value = ('1-2','001:006')
        version.return_value = b'AWUSBFEX soc=1922 scratchpad=00068000'
        self.assertEqual(bench.connect(self.args),'001:006')
        cycle.assert_not_called()
        version.return_value = b'AWUSBFEX soc=1234 scratchpad=00068000'
        with self.assertRaises(ValueError):
            bench.connect(self.args)
        self.args.cycle_hook = '/hook'
        with patch('bench.time.monotonic',side_effect=[0,6]):
            with self.assertRaises(TimeoutError):
                bench.connect(self.args)
        cycle.assert_called_once_with(['/hook','cycle'],check=True,timeout=30)
        version.return_value = b'AWUSBFEX soc=1922 scratchpad=00068000'
        find.side_effect = [find.return_value,find.return_value,None,('1-2','001:007')]
        with patch('bench.time.sleep'):
            self.assertEqual(bench.connect(self.args),'001:007')

    @patch('bench.connect', return_value='001:007')
    @patch('bench.subprocess.run')
    def test_retries(self, launch, connect):
        self.args.cycle_hook = '/hook'
        self.args.retries = 2
        with patch('bench.OUT', self.root):
            launch.return_value = subprocess.CompletedProcess([],75)
            with self.assertRaises(TimeoutError):
                bench.run(self.args)
            self.assertEqual(connect.call_count,3)
            self.assertEqual(len(list(self.root.glob('sd-*/result.txt'))),3)
            launch.return_value = subprocess.CompletedProcess([],1)
            with self.assertRaises(subprocess.CalledProcessError):
                bench.run(self.args)
            self.assertEqual(connect.call_count,4)
            self.args.action = 'kernel'
            launch.return_value = subprocess.CompletedProcess([],0)
            bench.run(self.args)
            self.assertIn('init',launch.call_args_list[-2].args[0])
            self.assertIn('boot-smp',launch.call_args.args[0])
            self.assertEqual(connect.call_count,5)
            self.args.action = 'lab'
            bench.run(self.args)
            self.assertIn('boot-lab',launch.call_args.args[0])
            self.assertNotIn('boot-smp',launch.call_args.args[0])
            self.args.action = 'lab-fast'
            bench.run(self.args)
            steps = [call.args[0] for call in launch.call_args_list[-5:]]
            self.assertIn('init-fast', steps[0])
            self.assertEqual([step[-1] for step in steps[1:4]], ['480','720','1008'])
            self.assertIn('--fast', steps[-1])


if __name__ == '__main__':
    unittest.main()
