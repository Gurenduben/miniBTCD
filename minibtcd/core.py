"""Minimal, regtest-only Bitcoin Core JSON-RPC client.

Bitcoin Core performs P2P networking, consensus validation and wallet operations.
"""
import base64
import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


class RPCError(Exception):
    pass


class Core:
    def __init__(self, url='http://127.0.0.1:18443', cookie=None, wallet=None):
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme != 'http' or parsed.hostname not in ('127.0.0.1', 'localhost', '::1') or parsed.username or parsed.password or parsed.path not in ('', '/') or parsed.query or parsed.fragment:
            raise ValueError('RPC URL must be a local HTTP origin without credentials or a path')
        self.url = url.rstrip('/')
        self.cookie = Path(cookie or Path.home() / '.bitcoin' / 'regtest' / '.cookie')
        self.wallet = wallet

    def call(self, method, *params, wallet=False):
        try:
            credentials = self.cookie.read_text().strip()
        except OSError as exc:
            raise RPCError(f'Cannot read RPC cookie {self.cookie}: {exc}') from exc
        url = self.url
        if wallet:
            if not self.wallet:
                raise RPCError('A wallet name is required')
            url += '/wallet/' + urllib.parse.quote(self.wallet, safe='')
        body = json.dumps({'jsonrpc': '1.0', 'id': 'minibtcd', 'method': method, 'params': params}).encode()
        token = base64.b64encode(credentials.encode()).decode()
        request = urllib.request.Request(url, body, {'Content-Type': 'application/json', 'Authorization': 'Basic ' + token})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                data = json.load(response)
        except urllib.error.HTTPError as exc:
            try:
                data = json.load(exc)
            except (ValueError, OSError):
                raise RPCError(f'RPC HTTP error {exc.code}') from exc
        except (OSError, ValueError) as exc:
            raise RPCError(f'RPC request failed: {exc}') from exc
        if data.get('error'):
            error = data['error']
            raise RPCError(f"RPC error {error.get('code')}: {error.get('message')}")
        return data['result']

    def require_regtest(self):
        info = self.call('getblockchaininfo')
        if info.get('chain') != 'regtest':
            raise RPCError('Refusing to operate: Bitcoin Core is not on regtest')
