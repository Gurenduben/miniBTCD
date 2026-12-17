# Python regtest frontend

This is a **new Python frontend**, not a complete line-by-line port of the Go node. It delegates the blockchain, mempool, wallets, transaction signing, mining, RPC service and P2P networking to a separately installed Bitcoin Core node. Core validates and relays blocks and transactions. The Python process provides only an experimental P2P handshake probe; it does not implement a full P2P node or expose the old Go RPC API. The existing Go code and its simulated chain are unchanged; their data and seed-phrase wallets are not migrated or compatible.

This interface only works with a **local regtest** Core node, and checks the chain before every operation. It is for development, not real funds. It uses Core's cookie authentication and Python 3.9+ standard library. Redis is not needed for the Python frontend.

## Start two peers

Install Bitcoin Core (including `bitcoind`) separately. In separate terminals:

```sh
bitcoind -regtest -server -datadir=/tmp/btc-a -port=18444 -rpcport=18443
bitcoind -regtest -server -datadir=/tmp/btc-b -port=18445 -rpcport=18446
```

Create both datadirs first (`mkdir -p /tmp/btc-a /tmp/btc-b`). Keep Core RPC bound to localhost. Then, from the repository root:

```sh
python3 -m minibtcd --cookie /tmp/btc-a/regtest/.cookie create-wallet
python3 -m minibtcd --cookie /tmp/btc-a/regtest/.cookie connect 127.0.0.1:18445
python3 -m minibtcd --cookie /tmp/btc-a/regtest/.cookie peers
python3 -m minibtcd --cookie /tmp/btc-a/regtest/.cookie mine 101
python3 -m minibtcd --cookie /tmp/btc-a/regtest/.cookie balance
python3 -m minibtcd --cookie /tmp/btc-b/regtest/.cookie --rpc-url http://127.0.0.1:18446 height
```

Connections and block propagation are asynchronous; give the peers time to connect and sync. Coinbase rewards require 100 confirmations before spending. Core persists its own wallet and chain; wallets must be created once and may need `load-wallet` after restart. For the default Core data directory the cookie argument can be omitted. For other wallets use `--wallet NAME` before the command.

Other commands: `status`, `latest-block`, `block HASH [--hex]`, `new-address --type {legacy,p2sh-segwit,bech32}`, `send ADDRESS BTC`, `balance`, `history`, `utxos`, `mempool`, `decode HEX`, `broadcast HEX`, and `transaction TXID [--blockhash HASH]`. Run `python3 -m minibtcd --help` for usage. Transaction lookup for arbitrary confirmed transactions requires Core `-txindex=1`, or a block hash. History and UTXOs are limited to the selected Core wallet, not arbitrary addresses. Fee selection is managed by Core. The Go simulator's custom initial allocation, deterministic seed wallets, selected-address mining and Go RPC compatibility are not implemented. Core creates its own regtest genesis chain; it does not connect to the legacy simulator.

Test with `python3 -m unittest discover -s tests -v`. Tests mock RPC and do not require Core; the two-node walkthrough above is a manual integration test.

## Native Python P2P progress

`python3 -m minibtcd probe-peer 127.0.0.1 --port 18444` performs a regtest Bitcoin P2P version/verack handshake directly in Python, without Core RPC. It disconnects after the handshake. It does **not** sync blocks, validate transactions or consensus, serve peers, or relay transactions. Core-backed commands still require Core; Electrum commands use a separate ElectrumX server. The standalone conversion remains incomplete; never use this experimental implementation for real funds or mainnet.

## ElectrumX alternative

The Python CLI can query an **explicitly configured** ElectrumX-compatible server directly, with no Bitcoin Core RPC or P2P connection. You need a running ElectrumX instance indexed against the desired Bitcoin network; this project does not run ElectrumX or configure its backend. For regtest use a server backed by your regtest chain. The client requires the server to advertise the regtest genesis hash before any network operation, including broadcast. This prevents accidental use of a normally configured mainnet server, but is not protection against a dishonest server. Servers can lie; responses and headers are not independently validated. Querying an address's script hash reveals wallet activity to that server. No private keys are sent.

TLS with certificate verification is on by default. To use a local plain TCP endpoint, explicitly add `--no-tls` (do not use unencrypted connections over untrusted networks). Replace the host and port with your server's actual settings:

```sh
python3 -m minibtcd electrum --host 127.0.0.1 --port 50001 --no-tls server-info
python3 -m minibtcd electrum --host 127.0.0.1 --port 50001 --no-tls tip
python3 -m minibtcd electrum --host 127.0.0.1 --port 50001 --no-tls scripthash SCRIPT_PUBKEY_HEX
python3 -m minibtcd electrum --host 127.0.0.1 --port 50001 --no-tls balance SCRIPT_HASH
python3 -m minibtcd electrum --host 127.0.0.1 --port 50001 --no-tls history SCRIPT_HASH
python3 -m minibtcd electrum --host 127.0.0.1 --port 50001 --no-tls utxos SCRIPT_HASH
python3 -m minibtcd electrum --host 127.0.0.1 --port 50001 --no-tls transaction TXID
python3 -m minibtcd electrum --host 127.0.0.1 --port 50001 --no-tls header HEIGHT
python3 -m minibtcd electrum --host 127.0.0.1 --port 50001 --no-tls broadcast SIGNED_TX_HEX
```

Script hashes are reversed SHA256 hashes of scriptPubKeys, not addresses. Balances are in satoshis. Electrum mode does not yet create wallets, derive scripts from addresses, sign transactions, mine blocks, or replace the existing Core-backed commands. Broadcasting submits a pre-signed transaction to the selected server's network.
