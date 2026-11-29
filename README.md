# Base stock reference check

Compare Coinbase’s public stock reference catalogue and normalized supplies with ERC-20 reads at a finalized Base mainnet block. The report records the chain ID, block number and hash, address-keyed token metadata, and exact decimal quantities. The checker needs no wallet, credentials or API key.

```sh
python3 reference_check.py --limit 3
```

The check samples the first catalogue page, up to six records. It validates the network and rechecks the block hash after the reads. The issuer reports current supply while Base reads are pinned to a finalized block. A difference is reported for investigation because the sources use different snapshot times. It provides no custody or reserve attestation. Exit codes are 0 when the compared values agree, 1 for differences, and 2 when evidence is unavailable or invalid.

Sources: [Tokenized Stocks API](https://docs.base.org/sdks/tokenized-stocks/overview) and [Base JSON-RPC](https://docs.base.org/base-chain/api-reference/ethereum-json-rpc-api/eth_chainId). The tool reads metadata and supply only and exposes no transaction methods.

Contact [Jeremy Carter](mailto:jeremy@jeremycarter.ca).
