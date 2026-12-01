# Base stock reference check

Compare Coinbase’s public stock reference catalogue and normalized supplies with ERC-20 reads at a finalized Base mainnet block. The report records the chain ID, block number and hash, address-keyed token metadata, and exact decimal quantities. The checker needs no wallet, credentials or API key.

```sh
python3 reference_check.py --limit 3
python3 reference_check.py --symbol TSLAc
```

Use `--limit` to sample up to six records from the first catalogue page or `--symbol` to check a specific token ticker, including its suffix. Ticker lookup is case-insensitive and scans up to ten catalogue pages to check that the ticker identifies one contract. The check validates the network and rechecks the block hash after the reads.

The issuer reports current supply while Base reads are pinned to a finalized block. The report records when the checker received each issuer response and the timestamp of the finalized block. Investigate differences with both times in mind. The report covers token supply and provides no custody or reserve attestation. Exit codes are 0 when the compared values agree, 1 for differences, and 2 when evidence is unavailable or invalid.

Sources: [Tokenized Stocks API](https://docs.base.org/sdks/tokenized-stocks/overview) and [Base JSON-RPC](https://docs.base.org/base-chain/api-reference/ethereum-json-rpc-api/eth_chainId). The tool reads metadata and supply only and exposes no transaction methods.

Contact [Jeremy Carter](mailto:jeremy@jeremycarter.ca).
