"""Electrum protocol client. Servers are trusted for chain and wallet results."""
import json
import socket
import ssl

MAX_LINE = 4_000_000


class ElectrumError(Exception):
    pass


class Electrum:
    def __init__(self, host, port, tls=True, timeout=10):
        if not host or not 1 <= port <= 65535:
            raise ValueError('a host and a port between 1 and 65535 are required')
        self.host, self.port, self.tls, self.timeout = host, port, tls, timeout
        self.sock = None
        self.buffer = bytearray()
        self.request_id = 0

    def __enter__(self):
        try:
            self.sock = socket.create_connection((self.host, self.port), self.timeout)
            if self.tls:
                self.sock = ssl.create_default_context().wrap_socket(self.sock, server_hostname=self.host)
            self.sock.settimeout(self.timeout)
            return self
        except OSError as exc:
            if self.sock: self.sock.close()
            raise ElectrumError(f'connection failed: {exc}') from exc

    def __exit__(self, *args):
        if self.sock: self.sock.close()
        self.sock = None

    def _line(self):
        while True:
            i = self.buffer.find(b'\n')
            if i >= 0:
                if i > MAX_LINE: raise ElectrumError('response too large')
                line = bytes(self.buffer[:i]); del self.buffer[:i+1]
                return line
            if len(self.buffer) > MAX_LINE: raise ElectrumError('response too large')
            data = self.sock.recv(min(65536, MAX_LINE + 1 - len(self.buffer)))
            if not data: raise ElectrumError('server closed connection')
            self.buffer.extend(data)

    def call(self, method, *params):
        if self.sock is None: raise ElectrumError('not connected')
        self.request_id += 1
        request = {'jsonrpc': '2.0', 'id': self.request_id, 'method': method, 'params': list(params)}
        try:
            self.sock.sendall(json.dumps(request, separators=(',', ':')).encode() + b'\n')
            # Notifications can arrive asynchronously after a subscription.
            for _ in range(100):
                response = json.loads(self._line())
                if not isinstance(response, dict): raise ElectrumError('invalid response')
                if 'id' not in response and 'method' in response: continue
                if response.get('id') != self.request_id: raise ElectrumError('unexpected response id')
                if response.get('error') is not None:
                    raise ElectrumError(f"server error: {response['error']}")
                if 'result' not in response: raise ElectrumError('response has no result')
                return response['result']
            raise ElectrumError('too many notifications')
        except (OSError, ValueError, UnicodeError) as exc:
            raise ElectrumError(f'Electrum request failed: {exc}') from exc

    def negotiate(self):
        return self.call('server.version', 'miniBTCD-python/0.1', '1.4')
