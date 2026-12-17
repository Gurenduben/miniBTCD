"""Command-line frontend for a local Bitcoin Core regtest node."""
import argparse
import json
import sys
from decimal import Decimal, InvalidOperation
from .core import Core, RPCError
from .p2p import ProtocolError, probe
from .electrum import ElectrumError
from .electrum_cli import add_parser as add_electrum_parser, run_electrum


def positive_amount(value):
    try:
        amount = Decimal(value)
        if not amount.is_finite() or amount <= 0 or amount > Decimal('21000000') or amount.as_tuple().exponent < -8:
            raise InvalidOperation
        return float(amount)
    except InvalidOperation:
        raise argparse.ArgumentTypeError('amount must be positive BTC, at most 21 million, with at most 8 decimal places')


def parser():
    p = argparse.ArgumentParser(description='Bitcoin Core regtest frontend (not a standalone node)')
    p.add_argument('--rpc-url', default='http://127.0.0.1:18443')
    p.add_argument('--cookie', help='Bitcoin Core regtest RPC cookie path')
    p.add_argument('--wallet', default='minibtcd', help='Core wallet name')
    s = p.add_subparsers(dest='command', required=True)
    for name in ('status', 'peers', 'height', 'latest-block', 'balance', 'history', 'utxos', 'mempool', 'create-wallet', 'load-wallet'):
        s.add_parser(name)
    q = s.add_parser('probe-peer', help='perform a native regtest P2P handshake without Bitcoin Core RPC'); q.add_argument('host'); q.add_argument('--port', type=int, default=18444)
    q = s.add_parser('connect'); q.add_argument('peer', help='regtest peer host:port')
    q = s.add_parser('new-address'); q.add_argument('--type', choices=['legacy', 'p2sh-segwit', 'bech32'], default='bech32')
    q = s.add_parser('mine'); q.add_argument('blocks', type=int); q.add_argument('--address')
    q = s.add_parser('send'); q.add_argument('address'); q.add_argument('amount', type=positive_amount)
    q = s.add_parser('decode'); q.add_argument('hex')
    q = s.add_parser('broadcast'); q.add_argument('hex')
    q = s.add_parser('transaction'); q.add_argument('txid'); q.add_argument('--blockhash')
    q = s.add_parser('block'); q.add_argument('hash'); q.add_argument('--hex', action='store_true')
    add_electrum_parser(s)
    return p


def run(core, args):
    core.require_regtest()
    c = args.command
    if c == 'status': return core.call('getblockchaininfo')
    if c == 'peers': return core.call('getpeerinfo')
    if c == 'connect': return core.call('addnode', args.peer, 'onetry')
    if c == 'height': return core.call('getblockcount')
    if c == 'latest-block': return core.call('getblock', core.call('getbestblockhash'), 2)
    if c == 'block': return core.call('getblock', args.hash, 0 if args.hex else 2)
    if c == 'mempool': return core.call('getrawmempool')
    if c == 'create-wallet': return core.call('createwallet', core.wallet)
    if c == 'load-wallet': return core.call('loadwallet', core.wallet)
    if c == 'new-address': return core.call('getnewaddress', '', args.type, wallet=True)
    if c == 'balance': return core.call('getbalance', wallet=True)
    if c == 'history': return core.call('listtransactions', '*', 100, 0, True, wallet=True)
    if c == 'utxos': return core.call('listunspent', wallet=True)
    if c == 'mine':
        if args.blocks < 1: raise ValueError('blocks must be positive')
        address = args.address or core.call('getnewaddress', '', 'bech32', wallet=True)
        return core.call('generatetoaddress', args.blocks, address)
    if c == 'send': return core.call('sendtoaddress', args.address, args.amount, wallet=True)
    if c == 'decode': return core.call('decoderawtransaction', args.hex)
    if c == 'broadcast': return core.call('sendrawtransaction', args.hex)
    if c == 'transaction':
        params = [args.txid, True]
        if args.blockhash: params.append(args.blockhash)
        return core.call('getrawtransaction', *params)
    raise ValueError('Unknown command')


def main():
    args = parser().parse_args()
    try:
        if args.command == 'electrum':
            result = run_electrum(args)
        elif args.command == 'probe-peer':
            result = probe(args.host, args.port)
        else:
            result = run(Core(args.rpc_url, args.cookie, args.wallet), args)
        print(json.dumps(result, indent=2))
    except (RPCError, ProtocolError, ElectrumError, OSError, ValueError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
