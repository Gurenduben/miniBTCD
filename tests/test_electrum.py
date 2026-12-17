import hashlib
import json
import socket
import threading
import unittest
from unittest.mock import patch
from minibtcd.electrum import Electrum, ElectrumError
from minibtcd.electrum_cli import run_electrum, scripthash, REGTEST_GENESIS
from minibtcd.__main__ import parser


class Tests(unittest.TestCase):
    def test_scripthash(self):
        self.assertEqual(scripthash('0014' + '00'*20), hashlib.sha256(bytes.fromhex('0014' + '00'*20)).digest()[::-1].hex())
        with self.assertRaises(ValueError): scripthash('not hex')

    def test_end_to_end_fake_server(self):
        listener = socket.socket(); listener.bind(('127.0.0.1', 0)); listener.listen()
        errors = []
        def server():
            try:
                conn, _ = listener.accept()
                with conn, conn.makefile('rb') as f:
                    req = json.loads(f.readline()); self.assertEqual(req['method'], 'server.version')
                    conn.sendall(json.dumps({'id': req['id'], 'result': ['mock', '1.4']}).encode() + b'\n')
                    req = json.loads(f.readline()); self.assertEqual(req['method'], 'server.features')
                    conn.sendall(json.dumps({'id': req['id'], 'result': {'genesis_hash': REGTEST_GENESIS}}).encode() + b'\n')
                    req = json.loads(f.readline()); self.assertEqual(req['method'], 'blockchain.scripthash.get_balance')
                    conn.sendall(b'{"method":"notification","params":[]}\n')
                    conn.sendall(json.dumps({'id': req['id'], 'result': {'confirmed': 100, 'unconfirmed': 0}}).encode() + b'\n')
            except Exception as exc: errors.append(exc)
        thread = threading.Thread(target=server); thread.start()
        try:
            args = parser().parse_args(['electrum', '--host', '127.0.0.1', '--port', str(listener.getsockname()[1]), '--no-tls', 'balance', 'ab'*32])
            self.assertEqual(run_electrum(args)['confirmed'], 100)
        finally:
            thread.join(timeout=4); listener.close()
        self.assertFalse(thread.is_alive()); self.assertEqual(errors, [])

    def test_bad_response_id(self):
        a, b = socket.socketpair()
        client = Electrum('localhost', 1); client.sock = a
        try:
            b.sendall(b'{"id":99,"result":null}\n')
            with self.assertRaises(ElectrumError): client.call('server.version')
        finally: a.close(); b.close()

    def test_invalid_scripthash_fails_before_connection(self):
        args = parser().parse_args(['electrum', '--host', 'localhost', '--port', '1234', 'balance', 'bad'])
        with patch('minibtcd.electrum_cli.Electrum') as conn:
            with self.assertRaises(ValueError): run_electrum(args)
            conn.assert_not_called()


if __name__ == '__main__': unittest.main()
