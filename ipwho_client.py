"""Small IPWho.org client for the Maltego transforms.

Reads location and network data only. The code never reads the API's
security fields or its connection type. The request asks for only the ip,
geoLocation and connection objects; the connection object is returned whole,
so it carries a connection type that this code simply does not read.
"""

import os
import re
from ipaddress import ip_address

import requests

API_URL = "https://api.ipwho.org/ip/"
ENV_KEY = "IPWHO_API_KEY"
# The ip field is requested so the reply can be checked against the address that was asked for.
FIELDS = "ip,geoLocation,connection"


_XML_INVALID = re.compile("[^\u0009\u000a\u000d\u0020-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


class IPWhoError(Exception):
    """A problem with the lookup. The message is safe to show to the user."""


def get_api_key():
    """The key from the IPWHO_API_KEY environment variable.

    maltego-trx does not pass settings to local transforms, and a key held in a graph entity would travel
    with the graph, so the environment variable is the only route.
    """
    key = os.environ.get(ENV_KEY)
    if not isinstance(key, str) or not key.strip():
        raise IPWhoError("No IPWho.org API key set. Set the IPWHO_API_KEY environment variable and restart Maltego.")
    key = key.strip()
    if not key.isascii() or not key.isprintable():
        raise IPWhoError("The IPWHO_API_KEY value contains characters that cannot be part of an API key.")
    return key


def check_ip(value):
    """The address as a string, or IPWhoError if it is not a public unicast IP address."""
    text = value.strip() if isinstance(value, str) else ""
    if not text or "%" in text:
        raise IPWhoError("Expected a public IPv4 or IPv6 address.")
    try:
        ip = ip_address(text)
    except ValueError:
        raise IPWhoError("Expected a public IPv4 or IPv6 address.") from None
    ip = getattr(ip, "ipv4_mapped", None) or ip
    if not ip.is_global or ip.is_multicast or getattr(ip, "is_site_local", False):
        raise IPWhoError(
            "IPWho.org only looks up public unicast addresses. Private and reserved addresses are skipped."
        )
    return str(ip)


def lookup(value, api_key):
    """Look up one address. Returns {"ip", "location", "connection"}; the last two are dicts."""
    ip = check_ip(value)
    try:
        response = requests.get(
            API_URL + ip,
            params={"get": FIELDS},
            headers={"X-API-Key": api_key, "Accept": "application/json"},
            timeout=(5, 15),
            allow_redirects=False,
        )
    except requests.RequestException:
        raise IPWhoError("The IPWho.org request failed. Check the connection and try again.") from None
    if response.status_code == 401:
        raise IPWhoError("IPWho.org rejected the API key (HTTP 401).")
    if response.status_code == 429:
        raise IPWhoError("IPWho.org rate limit reached (HTTP 429). Try again later.")
    if response.status_code != 200:
        raise IPWhoError(f"IPWho.org returned HTTP {response.status_code}.")
    try:
        body = response.json()
    except ValueError:
        raise IPWhoError("IPWho.org returned a response that is not JSON.") from None
    if not isinstance(body, dict) or body.get("success") is not True or not isinstance(body.get("data"), dict):
        raise IPWhoError("IPWho.org reported a failed lookup.")
    data = body["data"]
    returned = data.get("ip")
    try:
        same = isinstance(returned, str) and ip_address(returned) == ip_address(ip)
    except ValueError:
        same = False
    if not same:
        raise IPWhoError("IPWho.org did not return the requested IP address.")
    location = data.get("geoLocation")
    connection = data.get("connection")
    return {
        "ip": ip,
        "location": location if isinstance(location, dict) else {},
        "connection": connection if isinstance(connection, dict) else {},
    }


def text(data, key):
    """The stripped string at data[key], or None when it is missing, null or blank."""
    item = data.get(key) if isinstance(data, dict) else None
    if isinstance(item, str):
        # Characters that are not allowed in XML would make Maltego reject the whole reply.
        item = _XML_INVALID.sub("", item).strip()
        if item:
            return item
    return None


def number(data, key, low, high):
    """A real number at data[key] within [low, high], else None. Booleans are not numbers."""
    item = data.get(key) if isinstance(data, dict) else None
    if type(item) in (int, float) and low <= item <= high and item == item:
        return item
    return None


def asn(connection):
    """The AS number as an int, from the API's numeric asn_number, else None."""
    item = connection.get("asn_number") if isinstance(connection, dict) else None
    if type(item) is int and 0 < item < 2**32:
        return item
    return None
