#!/usr/bin/env python3
"""Reconcile read-only Coinbase stock reference data with a finalized Base block."""

import argparse
import json
import re
from datetime import datetime, timezone
from decimal import Decimal
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

ISSUER = "https://api.coinbase.com/v1/tokenized-stocks"
RPC = "https://mainnet.base.org"
BASE_CHAIN_ID = 8453
MAX_RESPONSE = 2_000_000
ADDRESS = re.compile(r"0x[0-9a-fA-F]{40}")
WORD = re.compile(r"0x[0-9a-fA-F]{64}")
CATALOGUE_PAGE_SIZE = 100
CATALOGUE_PAGE_LIMIT = 10


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


OPENER = build_opener(NoRedirects())


def request_json(url, payload=None):
    headers = {"Accept": "application/json", "User-Agent": "base-stock-reference-check/1.0"}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    request = Request(url, headers=headers, data=json.dumps(payload).encode() if payload is not None else None)
    with OPENER.open(request, timeout=8) as response:
        body = response.read(MAX_RESPONSE + 1)
    if len(body) > MAX_RESPONSE:
        raise ValueError("Response exceeded the configured limit")
    return json.loads(body, parse_float=Decimal)


def rpc(method, params):
    reply = request_json(RPC, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    if not isinstance(reply, dict) or reply.get("id") != 1 or reply.get("error") or "result" not in reply:
        raise ValueError(f"RPC did not return a {method} result")
    return reply["result"]


def quantity(value):
    if not isinstance(value, str) or not re.fullmatch(r"0x[0-9a-fA-F]+", value):
        raise ValueError("Expected a hexadecimal RPC quantity")
    return int(value, 16)


def abi_uint(address, selector, block):
    answer = rpc("eth_call", [{"to": address, "data": selector}, block])
    if not isinstance(answer, str) or not WORD.fullmatch(answer):
        raise ValueError("Expected one ABI integer word")
    return int(answer, 16)


def normalized_supply(raw, decimals):
    if type(raw) is not int or raw < 0 or type(decimals) is not int or not 0 <= decimals <= 255:
        raise ValueError("Invalid ERC-20 supply or decimals")
    digits = tuple(int(char) for char in str(raw))
    return Decimal((0, digits, -decimals))


def compare(token, block):
    address = token["contract_address"]
    api_decimals = token["decimals"]
    if not isinstance(address, str) or not ADDRESS.fullmatch(address):
        raise ValueError("Invalid token address")
    if type(api_decimals) is not int or not 0 <= api_decimals <= 255:
        raise ValueError("Invalid issuer decimals")
    decimals = abi_uint(address, "0x313ce567", block)
    chain_supply = normalized_supply(abi_uint(address, "0x18160ddd", block), decimals)
    issuer_supply = request_json(f"{ISSUER}/total-supply/{address}")
    issuer_observed_at = datetime.now(timezone.utc).isoformat()
    if type(issuer_supply) not in (int, Decimal) or not Decimal(issuer_supply).is_finite() or issuer_supply < 0:
        raise ValueError("Invalid issuer supply")
    supply_status = "match" if chain_supply == Decimal(issuer_supply) else "different_snapshots"
    return {
        "address": address.lower(),
        "symbol_reported_by_issuer": token.get("symbol"),
        "issuer_decimals": api_decimals,
        "chain_decimals": decimals,
        "decimals_match": api_decimals == decimals,
        "issuer_supply_latest": format(Decimal(issuer_supply), "f"),
        "issuer_supply_observed_at": issuer_observed_at,
        "chain_supply_at_finalized_block": format(chain_supply, "f"),
        "supply_comparison": supply_status,
    }


def catalogue_tokens(limit, symbol):
    if symbol is None:
        page = request_json(f"{ISSUER}?{urlencode({'page_size': limit})}")
        return read_tokens(page, limit), bool(page.get("next_page_token"))

    query = {"page_size": CATALOGUE_PAGE_SIZE}
    seen_cursors = set()
    matches = []
    for _ in range(CATALOGUE_PAGE_LIMIT):
        page = request_json(f"{ISSUER}?{urlencode(query)}")
        matches.extend(
            token for token in read_tokens(page, CATALOGUE_PAGE_SIZE)
            if isinstance(token.get("symbol"), str) and token["symbol"].casefold() == symbol.casefold()
        )
        cursor = page.get("next_page_token")
        if cursor is None:
            if len(matches) != 1:
                raise ValueError(f"Expected one catalogue record for {symbol}, found {len(matches)}")
            return matches, False
        if not isinstance(cursor, str) or not cursor or cursor in seen_cursors:
            raise ValueError("Invalid or repeated catalogue page token")
        seen_cursors.add(cursor)
        query["page_token"] = cursor
    raise ValueError("Catalogue scan exceeded the configured page limit")


def read_tokens(page, page_size):
    tokens = page["tokens"]
    if not isinstance(tokens, list) or not 1 <= len(tokens) <= page_size or any(not isinstance(t, dict) for t in tokens):
        raise ValueError("Unexpected catalogue page")
    return tokens


def check(limit, symbol=None):
    tokens, more_records = catalogue_tokens(limit, symbol)
    if quantity(rpc("eth_chainId", [])) != BASE_CHAIN_ID:
        raise ValueError("RPC did not identify itself as Base mainnet")
    block = rpc("eth_getBlockByNumber", ["finalized", False])
    if not isinstance(block, dict) or not WORD.fullmatch(block.get("hash", "")):
        raise ValueError("Finalized block evidence is incomplete")
    height = quantity(block["number"])
    timestamp = datetime.fromtimestamp(quantity(block["timestamp"]), timezone.utc).isoformat()
    comparisons = [compare(token, block["number"]) for token in tokens]
    reconfirmed = rpc("eth_getBlockByNumber", [block["number"], False])
    if not isinstance(reconfirmed, dict) or reconfirmed.get("hash") != block["hash"]:
        raise ValueError("Block hash changed during the audit")
    return {
        "report_time": datetime.now(timezone.utc).isoformat(),
        "chain_id": BASE_CHAIN_ID,
        "finalized_block": {"height": height, "hash": block["hash"], "timestamp": timestamp},
        "issuer_source": ISSUER,
        "chain_source": RPC,
        "more_catalogue_records": more_records,
        "tokens": comparisons,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--limit", type=int, choices=range(1, 7), default=3)
    selection.add_argument("--symbol", help="Exact token ticker, including its suffix (for example, TSLAc)")
    args = parser.parse_args()
    try:
        report = check(args.limit, args.symbol)
    except (URLError, OSError, ValueError, KeyError, TypeError, OverflowError) as error:
        print(json.dumps({"status": "unverified", "reason": str(error)}))
        return 2
    print(json.dumps(report, indent=2))
    return int(any(not token["decimals_match"] or token["supply_comparison"] != "match" for token in report["tokens"]))


if __name__ == "__main__":
    raise SystemExit(main())
