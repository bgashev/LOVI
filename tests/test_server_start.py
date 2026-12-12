"""Серверы LOVI Drop и телефона не должны ждать DNS: иначе на Mac замирает окно."""
import socket
import tempfile
import unittest
from unittest import mock

from lovi import nearby


class Start(unittest.TestCase):
    def test_no_name_lookup(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(socket, "getfqdn", side_effect=AssertionError("DNS")):
            item = nearby.Service("a", "b", folder, lambda offer: False, port=0)
            item.start()
            item.stop()


if __name__ == "__main__":
    unittest.main()
