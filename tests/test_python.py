import argparse
import unittest
from unittest.mock import patch
from minibtcd.__main__ import parser, positive_amount, run
from minibtcd.core import Core, RPCError


class FakeCore:
    wallet = 'minibtcd'
    def __init__(self, chain='regtest'):
        self.calls = []
        self.chain = chain
    def call(self, method, *args, **kwargs):
        self.calls.append((method, args, kwargs))
        return {'chain': self.chain} if method == 'getblockchaininfo' else 'result'
    require_regtest = Core.require_regtest


class Tests(unittest.TestCase):
    def test_regtest_guard_before_mutation(self):
        core = FakeCore('main')
        with self.assertRaises(RPCError):
            run(core, parser().parse_args(['connect', '127.0.0.1:18444']))
        self.assertEqual([x[0] for x in core.calls], ['getblockchaininfo'])

    def test_connect(self):
        core = FakeCore()
        run(core, parser().parse_args(['connect', '127.0.0.1:18444']))
        self.assertEqual(core.calls[-1], ('addnode', ('127.0.0.1:18444', 'onetry'), {}))

    def test_mine_and_wallet(self):
        core = FakeCore()
        run(core, parser().parse_args(['mine', '2']))
        self.assertEqual(core.calls[-2][0], 'getnewaddress')
        self.assertEqual(core.calls[-1], ('generatetoaddress', (2, 'result'), {}))

    def test_amount_validation(self):
        for value in ['NaN', '0', '-1', '0.000000001', 'Infinity', '1e9999']:
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                positive_amount(value)
        self.assertEqual(positive_amount('0.00000001'), 0.00000001)

    def test_url_restrictions(self):
        for url in ['http://example.com:18443', 'https://localhost', 'http://user:pass@localhost', 'http://localhost/path']:
            with self.subTest(url=url), self.assertRaises(ValueError):
                Core(url)

    def test_wallet_endpoint_escaping(self):
        import io
        class Response(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *args): self.close()
        with patch('pathlib.Path.read_text', return_value='user:password'), patch('urllib.request.urlopen', return_value=Response(b'{"result": 1, "error": null}')) as opened:
            self.assertEqual(Core(wallet='a/b').call('getbalance', wallet=True), 1)
            self.assertTrue(opened.call_args.args[0].full_url.endswith('/wallet/a%2Fb'))


if __name__ == '__main__': unittest.main()
