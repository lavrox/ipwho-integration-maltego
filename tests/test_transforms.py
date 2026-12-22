import json
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree

import pytest
import requests
from maltego_trx.maltego import MaltegoMsg

import ipwho_client as client
from transforms.IPWhoLocation import IPWhoLocation
from transforms.IPWhoNetwork import IPWhoNetwork

ROOT = Path(__file__).resolve().parent.parent
KEY = "sk.test-key-1234567890"

FULL = {
    "success": True,
    "data": {
        "ip": "76.102.11.203",
        "geoLocation": {
            "country": "United States",
            "countryCode": "US",
            "region": "California",
            "city": "San Francisco",
            "postal_Code": "94107",
            "latitude": 37.76,
            "longitude": -122.4,
            "accuracy_radius": 20,
        },
        "connection": {
            "asn_number": 7922,
            "asn_org": "COMCAST-7922",
            "isp": "Comcast",
            "org": "Comcast Cable",
            "domain": "Comcast.net",
            "connection_type": "Cable/DSL",
        },
        # Present here only to prove the transforms never read or print them.
        "security": {"isVpn": True, "isTor": True, "isThreat": "high"},
    },
}


class FakeResponse:
    def __init__(self, status=200, body=None, bad_json=False):
        self.status_code = status
        self._body = body
        self._bad = bad_json

    def json(self):
        if self._bad:
            raise ValueError("no json")
        return self._body


class Api:
    def __init__(self):
        self.calls = []
        self.response = FakeResponse(200, FULL)
        self.error = None


@pytest.fixture
def api(monkeypatch):
    state = Api()

    def fake_get(url, **kwargs):
        state.calls.append((url, kwargs))
        if state.error:
            raise state.error
        return state.response

    monkeypatch.setattr(client.requests, "get", fake_get)
    monkeypatch.setenv(client.ENV_KEY, KEY)
    return state


def run(transform, value="76.102.11.203"):
    xml = (
        '<MaltegoMessage><MaltegoTransformRequestMessage><Entities><Entity Type="maltego.IPv4Address">'
        f"<Value>{value}</Value><Weight>100</Weight></Entity></Entities>"
        '<Limits SoftLimit="12" HardLimit="10000"/>'
        "</MaltegoTransformRequestMessage></MaltegoMessage>"
    )
    out = transform.run_transform(MaltegoMsg(xml))
    root = ElementTree.fromstring(out)
    entities = [
        (e.get("Type"), e.find("Value").text, {f.get("Name"): f.text for f in e.iter("Field")})
        for e in root.iter("Entity")
    ]
    messages = [(m.get("MessageType"), m.text) for m in root.iter("UIMessage")]
    return entities, messages, out


def test_location_entity_and_properties(api):
    entities, messages, _ = run(IPWhoLocation)
    assert messages == []
    [(kind, value, props)] = entities
    assert kind == "maltego.Location"
    assert value == "San Francisco, California, US"
    assert props["country"] == "United States"
    assert props["countrycode"] == "US"
    assert props["city"] == "San Francisco"
    assert props["location.area"] == "California"
    assert props["zipcode"] == "94107"
    assert props["latitude"] == "37.76" and props["longitude"] == "-122.4"
    assert props["accuracy_radius_km"] == "20"


def test_key_in_header_only_and_only_three_objects_requested(api):
    run(IPWhoLocation)
    [(url, kwargs)] = api.calls
    assert url == "https://api.ipwho.org/ip/76.102.11.203"
    assert kwargs["headers"]["X-API-Key"] == KEY
    assert KEY not in url
    assert kwargs["params"] == {"get": "ip,geoLocation,connection"}
    assert KEY not in json.dumps(kwargs["params"])
    assert kwargs["allow_redirects"] is False


def test_key_never_in_output(api):
    for transform in (IPWhoLocation, IPWhoNetwork):
        _, _, out = run(transform)
        assert KEY not in out
    api.response = FakeResponse(401, {})
    _, _, out = run(IPWhoLocation)
    assert KEY not in out


def test_network_entities(api):
    entities, _, _ = run(IPWhoNetwork)
    kinds = [(k, v) for k, v, _ in entities]
    assert ("maltego.AS", "7922") in kinds
    assert ("maltego.Organization", "Comcast Cable") in kinds
    assert ("maltego.Organization", "Comcast") in kinds
    assert ("maltego.Domain", "comcast.net") in kinds
    as_props = next(p for k, _, p in entities if k == "maltego.AS")
    assert as_props["asname"] == "COMCAST-7922"


def test_security_fields_and_connection_type_never_surface(api):
    for transform in (IPWhoLocation, IPWhoNetwork):
        _, _, out = run(transform)
        lowered = out.lower()
        for word in ("isvpn", "istor", "isthreat", "high", "cable/dsl", "connection_type", "threat", "fraud"):
            assert word not in lowered


def test_null_region_and_city(api):
    FULL_COPY = json.loads(json.dumps(FULL))
    FULL_COPY["data"]["geoLocation"].update(region=None, city=None, postal_Code=None, accuracy_radius=None)
    api.response = FakeResponse(200, FULL_COPY)
    entities, _, _ = run(IPWhoLocation)
    [(_, value, props)] = entities
    assert value == "United States"
    assert "city" not in props and "location.area" not in props and "zipcode" not in props
    assert "accuracy_radius_km" not in props


def test_no_location_message(api):
    body = json.loads(json.dumps(FULL))
    body["data"]["geoLocation"] = {}
    api.response = FakeResponse(200, body)
    entities, messages, _ = run(IPWhoLocation)
    assert entities == []
    assert messages and "no location" in messages[0][1]


def test_network_with_no_asn_still_returns_org_and_no_crash(api):
    body = json.loads(json.dumps(FULL))
    body["data"]["connection"] = {"asn_number": None, "org": "Example Org", "isp": "example org", "domain": None}
    api.response = FakeResponse(200, body)
    entities, _, _ = run(IPWhoNetwork)
    assert [(k, v) for k, v, _ in entities] == [("maltego.Organization", "Example Org")]


def test_network_with_nothing(api):
    body = json.loads(json.dumps(FULL))
    body["data"]["connection"] = {}
    api.response = FakeResponse(200, body)
    entities, messages, _ = run(IPWhoNetwork)
    assert entities == [] and "no network data" in messages[0][1]


@pytest.mark.parametrize("bad", [True, "7922", 0, -5, 2**32, 1.5, None])
def test_asn_must_be_a_real_integer(bad):
    assert client.asn({"asn_number": bad}) is None


def test_asn_accepts_int():
    assert client.asn({"asn_number": 15169}) == 15169


@pytest.mark.parametrize("bad", [True, float("nan"), 91, "5", None])
def test_latitude_rejects_junk(bad):
    assert client.number({"latitude": bad}, "latitude", -90, 90) is None


def test_whole_number_coordinates_are_kept():
    assert client.number({"latitude": 0}, "latitude", -90, 90) == 0


@pytest.mark.parametrize(
    "value",
    [
        "",
        "   ",
        "not-an-ip",
        "10.0.0.1",
        "192.168.1.1",
        "127.0.0.1",
        "169.254.1.1",
        "224.0.0.1",
        "::1",
        "fe80::1%eth0",
        "fec0::1",
        "::ffff:10.0.0.1",
        "0.0.0.0",
        "100.64.0.1",
    ],
)
def test_non_public_addresses_are_not_sent(api, value):
    entities, messages, _ = run(IPWhoLocation, value=value)
    assert api.calls == []
    assert entities == [] and messages and messages[0][0] == "PartialError"


def test_ipv4_mapped_ipv6_is_looked_up_as_ipv4(api):
    entities, _, _ = run(IPWhoLocation, value="::ffff:76.102.11.203")
    assert api.calls[0][0] == "https://api.ipwho.org/ip/76.102.11.203"
    assert entities


def test_ipv6_is_accepted(api):
    body = json.loads(json.dumps(FULL))
    body["data"]["ip"] = "2001:4860:4860::8888"
    api.response = FakeResponse(200, body)
    entities, messages, _ = run(IPWhoLocation, value="2001:4860:4860::8888")
    assert messages == [] and entities


def test_returned_ip_must_match(api):
    body = json.loads(json.dumps(FULL))
    body["data"]["ip"] = "1.1.1.1"
    api.response = FakeResponse(200, body)
    entities, messages, _ = run(IPWhoLocation)
    assert entities == [] and "did not return the requested" in messages[0][1]


@pytest.mark.parametrize(
    "status,fragment",
    [(401, "rejected the API key"), (429, "rate limit"), (404, "HTTP 404"), (500, "HTTP 500")],
)
def test_http_errors_are_plain(api, status, fragment):
    api.response = FakeResponse(status, {"success": False, "message": "x"})
    entities, messages, _ = run(IPWhoLocation)
    assert entities == [] and fragment in messages[0][1]


def test_failed_lookup_and_bad_json(api):
    api.response = FakeResponse(200, {"success": False})
    assert "failed lookup" in run(IPWhoLocation)[1][0][1]
    api.response = FakeResponse(200, None, bad_json=True)
    assert "not JSON" in run(IPWhoLocation)[1][0][1]
    api.response = FakeResponse(200, ["list"])
    assert "failed lookup" in run(IPWhoLocation)[1][0][1]


def test_network_error_message_has_no_url_or_key(api):
    api.error = requests.ConnectionError(f"boom https://api.ipwho.org/ip/1.1.1.1?x={KEY}")
    entities, messages, out = run(IPWhoLocation)
    assert entities == [] and KEY not in out and "boom" not in out


def test_missing_key(api, monkeypatch):
    monkeypatch.delenv(client.ENV_KEY)
    _, messages, _ = run(IPWhoLocation)
    assert "No IPWho.org API key" in messages[0][1] and "IPWHO_API_KEY" in messages[0][1]
    assert api.calls == []


def test_blank_key(api, monkeypatch):
    monkeypatch.setenv(client.ENV_KEY, "   ")
    _, messages, _ = run(IPWhoLocation)
    assert "No IPWho.org API key" in messages[0][1]
    assert api.calls == []


def test_malformed_key_has_its_own_message_and_is_not_echoed(api, monkeypatch):
    monkeypatch.setenv(client.ENV_KEY, "sk.bad\u00e9key")
    _, messages, out = run(IPWhoLocation)
    assert "cannot be part of an API key" in messages[0][1]
    assert "sk.bad" not in out
    assert api.calls == []


def test_key_sent_from_environment(api):
    entities, _, _ = run(IPWhoLocation)
    assert entities
    assert api.calls[0][1]["headers"]["X-API-Key"] == KEY


def test_key_in_entity_properties_is_ignored(api, monkeypatch):
    """A key stored in a graph would travel with the graph, and must never override the user's own."""
    request = MaltegoMsg(LocalArgs=["76.102.11.203", "ipwhoapikey=sk.from-the-graph"])
    IPWhoLocation.run_transform(request)
    assert api.calls[0][1]["headers"]["X-API-Key"] == KEY
    monkeypatch.delenv(client.ENV_KEY)
    out = IPWhoLocation.run_transform(request)
    assert "No IPWho.org API key" in out
    assert len(api.calls) == 1


def test_registered_metadata():
    from extensions import registry

    names = sorted(m.display_name for m in registry.transform_metas.values())
    assert names == ["IPWho.org Location", "IPWho.org Network"]
    for meta in registry.transform_metas.values():
        assert meta.input_entity == "maltego.IPv4Address"


def test_local_command_prints_maltego_xml_for_private_ip():
    """The exact command Maltego runs, with no network: a private IP is refused before any request."""
    result = subprocess.run(
        [sys.executable, "project.py", "local", "ipwholocation", "10.0.0.1"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        env={"PATH": "/usr/bin:/bin", "IPWHO_API_KEY": KEY},
    )
    assert result.returncode == 0, result.stderr
    root = ElementTree.fromstring(result.stdout)
    assert "public unicast" in root.find(".//UIMessage").text
    assert KEY not in result.stdout + result.stderr


def test_key_never_reaches_stdout_or_logs(api, capsys, caplog):
    import logging

    caplog.set_level(logging.DEBUG)
    for transform in (IPWhoLocation, IPWhoNetwork):
        run(transform)
    for status in (401, 429, 500):
        api.response = FakeResponse(status, {})
        run(IPWhoLocation)
    api.response = FakeResponse(200, None, bad_json=True)
    run(IPWhoLocation)
    api.error = requests.ConnectionError(f"x {KEY}")
    run(IPWhoNetwork)
    seen = capsys.readouterr()
    assert seen.out == "" and seen.err == ""
    assert KEY not in caplog.text


class Tripwire(dict):
    """A reply object that fails the test if the code reads a field it must never read."""

    FORBIDDEN = ("connection_type", "security", "isVpn", "isTor", "isThreat")

    def get(self, key, default=None):
        assert key not in self.FORBIDDEN, f"code read {key}"
        return super().get(key, default)

    def __getitem__(self, key):
        assert key not in self.FORBIDDEN, f"code read {key}"
        return super().__getitem__(key)


def test_forbidden_fields_are_never_read(api):
    body = json.loads(json.dumps(FULL))
    body["data"]["connection"] = Tripwire(body["data"]["connection"])
    body["data"] = Tripwire(body["data"])
    api.response = FakeResponse(200, body)
    for transform in (IPWhoLocation, IPWhoNetwork):
        entities, messages, _ = run(transform)
        assert entities and messages == []


def test_valid_asn_with_null_as_name_never_shows_none(api):
    body = json.loads(json.dumps(FULL))
    body["data"]["connection"] = {"asn_number": 7922, "asn_org": None, "isp": None, "org": None, "domain": None}
    api.response = FakeResponse(200, body)
    entities, _, out = run(IPWhoNetwork)
    assert [(k, v) for k, v, _ in entities] == [("maltego.AS", "7922")]
    assert "None" not in out


@pytest.mark.parametrize("lat,lon", [(37.76, None), (None, -122.4), (37.76, "x"), (None, None)])
def test_missing_coordinates_never_show_none(api, lat, lon):
    body = json.loads(json.dumps(FULL))
    body["data"]["geoLocation"] = {
        "country": None,
        "countryCode": None,
        "region": None,
        "city": None,
        "latitude": lat,
        "longitude": lon,
    }
    api.response = FakeResponse(200, body)
    entities, messages, out = run(IPWhoLocation)
    assert entities == [] and "no location" in messages[0][1]
    assert "None" not in out


def test_xml_invalid_characters_are_removed(api):
    body = json.loads(json.dumps(FULL))
    body["data"]["connection"]["org"] = "Ex\u0001am\u0000ple\ufffe Org"
    api.response = FakeResponse(200, body)
    entities, _, _ = run(IPWhoNetwork)
    assert ("maltego.Organization", "Example Org") in [(k, v) for k, v, _ in entities]


FAKE_SITE = """
import requests
class R:
    status_code = 200
    def json(self):
        return {"success": True, "data": {"ip": "76.102.11.203",
            "geoLocation": {"country": "Poland", "countryCode": "PL", "region": "\u0141\u00f3d\u017a Voivodeship",
                            "city": "\u0141\u00f3d\u017a", "latitude": 51.77, "longitude": 19.46},
            "connection": {"asn_number": 5617, "org": "Orange Polska S\u00e3o", "isp": None, "domain": None}}}
requests.get = lambda *a, **k: R()
"""


@pytest.mark.parametrize("encoding", ["cp1252", "ascii", "utf-8"])
def test_local_run_on_any_code_page_prints_valid_xml(tmp_path, encoding):
    """What Maltego runs, with the network faked: non-Latin names must not crash the print."""
    (tmp_path / "sitecustomize.py").write_text(FAKE_SITE)
    env = {"PATH": "/usr/bin:/bin", "PYTHONPATH": str(tmp_path), "PYTHONIOENCODING": encoding, "IPWHO_API_KEY": KEY}
    out = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            f"import sys; sys.path[:0]=[{str(tmp_path)!r}, {str(ROOT)!r}]; import sitecustomize; "
            "sys.argv=['project.py','local','ipwholocation','76.102.11.203']; import runpy; "
            "runpy.run_path('project.py', run_name='__main__')",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        env=env,
        encoding="ascii",
    )
    assert out.returncode == 0, out.stderr[-500:]
    root = ElementTree.fromstring(out.stdout)
    [entity] = list(root.iter("Entity"))
    assert entity.find("Value").text == "\u0141\u00f3d\u017a, \u0141\u00f3d\u017a Voivodeship, PL"
    assert KEY not in out.stdout + out.stderr


@pytest.mark.parametrize("extra", [[""], ["a=b=c"], ["noequals"]])
def test_bad_properties_argument_gives_xml_not_a_traceback(extra):
    result = subprocess.run(
        [sys.executable, "project.py", "local", "ipwholocation", "10.0.0.1", *extra],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        env={"PATH": "/usr/bin:/bin"},
    )
    assert result.returncode == 0, result.stderr[-500:]
    ElementTree.fromstring(result.stdout)
    assert "Traceback" not in result.stdout
