"""Explicit opt-in ElectrumX commands. Never sends wallet keys to a server."""
import hashlib
import re
from .electrum import Electrum, ElectrumError

REGTEST_GENESIS = "0f9188f13cb7b2c71f2a335e3a4fc328bf5beb436012afca590b1a11466e2206"


def scripthash(script):
    try:
        raw = bytes.fromhex(script)
    except ValueError as exc:
        raise ValueError('script must be hexadecimal') from exc
    if not raw: raise ValueError('script must not be empty')
    return hashlib.sha256(raw).digest()[::-1].hex()


def hash_arg(value):
    if not re.fullmatch('[0-9a-fA-F]{64}', value):
        raise ValueError('scripthash/transaction id must be 64 hexadecimal characters')
    return value.lower()


def add_parser(subparsers):
    p = subparsers.add_parser('electrum', help='query an explicitly selected ElectrumX server')
    p.add_argument('--host', required=True)
    p.add_argument('--port', required=True, type=int)
    p.add_argument('--no-tls', action='store_true', help='unencrypted connection (only use on a trusted network)')
    s = p.add_subparsers(dest='electrum_command', required=True)
    for name in ('server-info', 'tip'):
        s.add_parser(name)
    for name in ('balance', 'history', 'utxos'):
        q = s.add_parser(name); q.add_argument('scripthash', help='SHA256(scriptPubKey), byte-reversed, in hex')
    q = s.add_parser('transaction'); q.add_argument('txid')
    q = s.add_parser('header'); q.add_argument('height', type=int)
    q = s.add_parser('broadcast'); q.add_argument('hex')
    q = s.add_parser('scripthash'); q.add_argument('script', help='scriptPubKey as hex')


def run_electrum(args):
    c = args.electrum_command
    if c == 'scripthash': return scripthash(args.script)
    # Validate before opening a connection.
    if c in ('balance', 'history', 'utxos'): value = hash_arg(args.scripthash)
    if c == 'transaction': value = hash_arg(args.txid)
    if c == 'header' and args.height < 0: raise ValueError('height must not be negative')
    if c == 'broadcast':
        try: raw = bytes.fromhex(args.hex)
        except ValueError as exc: raise ValueError('transaction must be hexadecimal') from exc
        if not raw: raise ValueError('transaction must not be empty')
        value = raw.hex()
    with Electrum(args.host, args.port, tls=not args.no_tls) as client:
        version = client.negotiate()
        features = client.call('server.features')
        if not isinstance(features, dict) or features.get('genesis_hash', '').lower() != REGTEST_GENESIS:
            raise ElectrumError('server does not advertise the regtest genesis hash; refusing to operate')
        if c == 'server-info':
            return {'version': version, 'features': features}
        if c == 'tip': return client.call('blockchain.headers.subscribe')
        if c == 'balance': return client.call('blockchain.scripthash.get_balance', value)
        if c == 'history': return client.call('blockchain.scripthash.get_history', value)
        if c == 'utxos': return client.call('blockchain.scripthash.listunspent', value)
        if c == 'transaction': return client.call('blockchain.transaction.get', value)
        if c == 'header': return client.call('blockchain.block.header', args.height)
        if c == 'broadcast': return client.call('blockchain.transaction.broadcast', value)
    raise ValueError('unknown Electrum command')
