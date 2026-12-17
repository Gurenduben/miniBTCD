import socket
import struct
import threading
import unittest
from minibtcd.p2p import (MAGIC, ProtocolError, encode_message, handshake,
                          parse_version, read_message, version_payload, compact_size)


class Tests(unittest.TestCase):
    def test_message_roundtrip_and_checksum(self):
        a, b = socket.socketpair()
        try:
            a.sendall(encode_message('ping', b'12345678'))
            self.assertEqual(read_message(b), ('ping', b'12345678'))
            bad = bytearray(encode_message('ping', b'12345678')); bad[-1] ^= 1
            a.sendall(bad)
            with self.assertRaises(ProtocolError): read_message(b)
        finally: a.close(); b.close()

    def test_reject_oversized_without_reading_payload(self):
        a, b = socket.socketpair()
        try:
            a.sendall(MAGIC + b'block'.ljust(12, b'\0') + struct.pack('<I', 4000001) + b'xxxx')
            with self.assertRaises(ProtocolError): read_message(b)
        finally: a.close(); b.close()

    def test_version_parse(self):
        data = version_payload('127.0.0.1', 18444, '127.0.0.1', 1234, 123)
        self.assertEqual(parse_version(data)['nonce'], 123)
        with self.assertRaises(ProtocolError): parse_version(data[:80] + b'\xfd\x01\x00x')

    def test_handshake(self):
        listener = socket.socket(); listener.bind(('127.0.0.1', 0)); listener.listen()
        errors = []
        def server():
            try:
                conn, _ = listener.accept()
                with conn:
                    conn.settimeout(3)
                    self.assertEqual(read_message(conn)[0], 'version')
                    conn.sendall(encode_message('version', version_payload('127.0.0.1', 1, '127.0.0.1', 2, 42)))
                    self.assertEqual(read_message(conn), ('verack', b''))
                    conn.sendall(encode_message('verack'))
            except Exception as e: errors.append(e)
        thread = threading.Thread(target=server); thread.start()
        try:
            with socket.create_connection(listener.getsockname(), timeout=3) as client:
                self.assertEqual(handshake(client)['nonce'], 42)
        finally:
            thread.join(timeout=4); listener.close()
        self.assertFalse(thread.is_alive()); self.assertEqual(errors, [])


if __name__ == '__main__': unittest.main()
