from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from sudo_request.app.daemon import peer


def _hasattr_without(sock_module: object, *omit: str):
    real_hasattr = hasattr

    def selective(obj: object, name: str) -> bool:
        if obj is sock_module and name in omit:
            return False
        return real_hasattr(obj, name)

    return selective


class DaemonPeerTests(unittest.TestCase):
    def test_peer_uid_uses_getpeereid_when_available(self) -> None:
        sock = Mock()
        sock.getpeereid.return_value = (501, 20)

        self.assertEqual(peer.peer_uid(sock), 501)

    def test_peer_uid_uses_darwin_local_peercred_fallback(self) -> None:
        sock = Mock()
        del sock.getpeereid
        sock.getsockopt.return_value = b"\x00\x00\x00\x00\xf5\x01\x00\x00\x01\x00"

        with patch.object(peer.socket, "LOCAL_PEERCRED", 1, create=True), patch(
            "sudo_request.app.daemon.peer.hasattr",
            side_effect=_hasattr_without(peer.socket, "SO_PEERCRED"),
        ):
            self.assertEqual(peer.peer_uid(sock), 501)

    @unittest.skipUnless(sys.platform.startswith("linux"), "SO_PEERCRED path is Linux-specific")
    def test_peer_uid_uses_linux_so_peercred(self) -> None:
        sock = Mock()
        del sock.getpeereid
        packed = struct.pack("iii", 42, 1000, 1000)
        sock.getsockopt.return_value = packed

        with patch(
            "sudo_request.app.daemon.peer.hasattr",
            side_effect=_hasattr_without(peer.socket, "LOCAL_PEERCRED"),
        ):
            self.assertEqual(peer.peer_uid(sock), 1000)

    def test_user_lookup_helpers_use_pwd_database(self) -> None:
        entry = Mock()
        entry.pw_name = "epikem"
        entry.pw_dir = "/Users/epikem"

        with patch.object(peer.pwd, "getpwuid", return_value=entry):
            self.assertEqual(peer.user_for_uid(501), "epikem")
            self.assertEqual(peer.home_for_uid(501), Path("/Users/epikem"))


if __name__ == "__main__":
    unittest.main()
