"""Small, standalone Bitcoin regtest wire-protocol handshake client.

This is NOT a validating node: it does not download or verify a chain, relay
transactions, persist peer state, or accept incoming connections.
"""
import hashlib
import ipaddress
import os
import socket
import struct
import time
from dataclasses import dataclass

MAGIC = bytes.fromhex('fabfb5da')
MAX_PAYLOAD = 4_000_000
VERSION = 70016
USER_AGENT = b'/miniBTCD-python:0.1/'


class ProtocolError(Exception):
    pass


def sha256d(data):
    return hashlib.sha256(hashlib.sha256(data).digest()).digest()


def compact_size(n):
    if n < 0:
        raise ValueError('negative compact size')
    if n < 253: return bytes([n])
    if n <= 0xffff: return b'\xfd' + struct.pack('<H', n)
    if n <= 0xffffffff: return b'\xfe' + struct.pack('<I', n)
    if n <= 0xffffffffffffffff: return b'\xff' + struct.pack('<Q', n)
    raise ValueError('compact size too large')


def encode_message(command, payload=b''):
    command = command.encode('ascii')
    if not command or len(command) > 12 or any(c < 0x20 or c > 0x7e for c in command):
        raise ValueError('invalid command')
    if len(payload) > MAX_PAYLOAD: raise ValueError('payload too large')
    return MAGIC + command.ljust(12, b'\0') + struct.pack('<I', len(payload)) + sha256d(payload)[:4] + payload


def read_exact(sock, length):
    parts = bytearray()
    while len(parts) < length:
        chunk = sock.recv(length - len(parts))
        if not chunk: raise ProtocolError('peer closed connection')
        parts.extend(chunk)
    return bytes(parts)


def read_message(sock):
    header = read_exact(sock, 24)
    if header[:4] != MAGIC: raise ProtocolError('not a regtest message')
    name = header[4:16]
    command = name.split(b'\0', 1)[0]
    if not command or name != command.ljust(12, b'\0') or any(c < 0x20 or c > 0x7e for c in command):
        raise ProtocolError('invalid command')
    length = struct.unpack('<I', header[16:20])[0]
    if length > MAX_PAYLOAD: raise ProtocolError('payload too large')
    payload = read_exact(sock, length)
    if sha256d(payload)[:4] != header[20:24]: raise ProtocolError('invalid checksum')
    return command.decode('ascii'), payload


def net_address(host, port):
    ip = ipaddress.ip_address(host.split('%')[0])
    if ip.version == 4: ip = ipaddress.IPv6Address('::ffff:' + str(ip))
    return struct.pack('<Q', 0) + ip.packed + struct.pack('>H', port)


def version_payload(remote_host, remote_port, local_host, local_port, nonce):
    return (struct.pack('<iQq', VERSION, 0, int(time.time()))
            + net_address(remote_host, remote_port) + net_address(local_host, local_port)
            + struct.pack('<Q', nonce) + compact_size(len(USER_AGENT)) + USER_AGENT
            + struct.pack('<i?', 0, False))


def read_varbytes(data, pos):
    if pos >= len(data): raise ProtocolError('truncated compact size')
    prefix = data[pos]; pos += 1
    sizes = {253: 2, 254: 4, 255: 8}
    if prefix in sizes:
        size = sizes[prefix]
        if pos + size > len(data): raise ProtocolError('truncated compact size')
        n = int.from_bytes(data[pos:pos + size], 'little'); pos += size
        if n < {253: 253, 254: 65536, 255: 4294967296}[prefix]:
            raise ProtocolError('noncanonical compact size')
    else: n = prefix
    if n > len(data) - pos: raise ProtocolError('truncated variable bytes')
    return data[pos:pos+n], pos+n


def parse_version(payload):
    if len(payload) < 80: raise ProtocolError('truncated version')
    version, services, timestamp = struct.unpack_from('<iQq', payload)
    if version < 70001: raise ProtocolError('unsupported peer version')
    nonce = struct.unpack_from('<Q', payload, 72)[0]
    agent, pos = read_varbytes(payload, 80)
    if len(agent) > 256 or len(payload) < pos + 4: raise ProtocolError('invalid version payload')
    height = struct.unpack_from('<i', payload, pos)[0]
    return {'version': version, 'services': services, 'timestamp': timestamp,
            'nonce': nonce, 'user_agent': agent.decode('utf-8', errors='replace'), 'height': height}


def handshake(sock):
    """Complete an outbound version/verack exchange on a connected socket."""
    remote = sock.getpeername(); local = sock.getsockname()
    nonce = int.from_bytes(os.urandom(8), 'little')
    sock.sendall(encode_message('version', version_payload(remote[0], remote[1], local[0], local[1], nonce)))
    peer = None
    received_verack = False
    for _ in range(100):
        command, payload = read_message(sock)
        if command == 'version':
            if peer is not None: raise ProtocolError('duplicate version')
            peer = parse_version(payload)
            if peer['nonce'] == nonce: raise ProtocolError('self connection')
            sock.sendall(encode_message('verack'))
        elif command == 'verack':
            if peer is None or received_verack or payload: raise ProtocolError('unexpected verack')
            received_verack = True
        elif command == 'ping' and peer is not None:
            if len(payload) != 8: raise ProtocolError('invalid ping')
            sock.sendall(encode_message('pong', payload))
        if peer is not None and received_verack:
            return peer
    raise ProtocolError('handshake message limit exceeded')


def probe(host, port=18444, timeout=10):
    # Enforce an overall deadline even when a peer trickles partial messages.
    deadline = time.monotonic() + timeout
    with socket.create_connection((host, port), timeout=timeout) as raw:
        class DeadlineSocket:
            def __getattr__(self, name): return getattr(raw, name)
            def recv(self, size):
                remaining = deadline - time.monotonic()
                if remaining <= 0: raise TimeoutError('handshake timed out')
                raw.settimeout(remaining)
                return raw.recv(size)
            def sendall(self, data):
                remaining = deadline - time.monotonic()
                if remaining <= 0: raise TimeoutError('handshake timed out')
                raw.settimeout(remaining)
                return raw.sendall(data)
        return handshake(DeadlineSocket())
