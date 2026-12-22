"""diskguard reads the disks the contract steps write to, not the home folder's (Dec 18 2026)."""
import os
import shutil
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import diskguard  # noqa: E402

GB = 1e9


def usage(free_by_root):
    def f(p):
        for root, free in free_by_root.items():
            if p.startswith(root):
                return shutil._ntuple_diskusage(0, 0, free * GB)
        return shutil._ntuple_diskusage(0, 0, 999 * GB)
    return f


class Guard(unittest.TestCase):
    def test_reads_the_checkout_and_the_cache_not_home(self):
        with mock.patch.object(diskguard, 'HERE', '/ssd/repo/pipeline/basketball/contracts'), \
             mock.patch.dict(os.environ, {'GM_CACHE': '/ssd/cache'}), \
             mock.patch('os.path.realpath', lambda p: p), mock.patch('os.path.exists', lambda p: True), \
             mock.patch('shutil.disk_usage', usage({'/ssd': 1600, os.path.expanduser('~'): 3})):
            self.assertEqual(round(diskguard.free_gb()), 1600)

    def test_least_free_of_the_write_disks(self):
        with mock.patch.object(diskguard, 'HERE', '/mac/repo/contracts'), \
             mock.patch.dict(os.environ, {'GM_CACHE': '/ssd/cache'}), \
             mock.patch('os.path.realpath', lambda p: p), mock.patch('os.path.exists', lambda p: True), \
             mock.patch('shutil.disk_usage', usage({'/ssd': 1600, '/mac': 4})):
            self.assertEqual(round(diskguard.free_gb()), 4)
            with mock.patch.object(diskguard, 'FLOOR_GB', 8.0):
                with self.assertRaises(SystemExit):
                    diskguard.guard('step')

    def test_a_named_path_is_read_alone(self):
        with mock.patch('shutil.disk_usage', usage({'/x': 50})), mock.patch('os.path.exists', lambda p: True):
            self.assertEqual(round(diskguard.free_gb('/x/y')), 50)


class NoHomeDiskChecks(unittest.TestCase):
    def test_no_contract_step_reads_the_home_folders_disk(self):
        here = os.path.dirname(os.path.abspath(__file__))
        bad = [f for f in os.listdir(here) if f.endswith('.py') and f != 'test_diskguard.py'
               and "disk_usage(os.path.expanduser('~'))" in open(os.path.join(here, f)).read()]
        self.assertEqual(bad, [], 'these read the Mac disk, not the one they write to')


if __name__ == '__main__':
    unittest.main()
