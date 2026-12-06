import unittest

from nexus import selftest


class SelfTest(unittest.TestCase):
    def test_all_modules_and_resources_present(self):
        self.assertEqual(selftest.run(), [])


if __name__ == "__main__":
    unittest.main()
