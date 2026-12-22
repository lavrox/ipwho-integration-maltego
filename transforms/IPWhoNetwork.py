from maltego_trx.entities import ASNumber, Domain, IPAddress, Organization
from maltego_trx.transform import DiscoverableTransform

from extensions import registry
from ipwho_client import IPWhoError, asn, get_api_key, lookup, text


@registry.register_transform(
    display_name="IPWho.org Network",
    input_entity=IPAddress,
    description="AS number, AS name, ISP or organisation and network domain for an IP address, from IPWho.org.",
    output_entities=[ASNumber, Organization, Domain],
    disclaimer="Network data names the operator of an address range. It does not identify a user.",
)
class IPWhoNetwork(DiscoverableTransform):
    """Look up the network (AS number, operator, domain) of an IP address with the IPWho.org API."""

    @classmethod
    def create_entities(cls, request, response):
        try:
            result = lookup(request.Value, get_api_key())
        except IPWhoError as error:
            response.addUIMessage(str(error), messageType="PartialError")
            return
        net = result["connection"]
        number = asn(net)
        added = False
        if number is not None:
            entity = response.addEntity(ASNumber, str(number))
            if name := text(net, "asn_org"):
                entity.addProperty("asname", displayName="AS name", value=name)
            added = True
        # The ISP and organisation are separate API fields; a name is added once if both match.
        seen = set()
        for key, label in (("org", "Organisation"), ("isp", "ISP")):
            name = text(net, key)
            if name and name.casefold() not in seen:
                seen.add(name.casefold())
                entity = response.addEntity(Organization, name)
                entity.addProperty("ipwho_role", displayName="IPWho.org field", value=label)
                added = True
        if domain := text(net, "domain"):
            response.addEntity(Domain, domain.lower())
            added = True
        if not added:
            response.addUIMessage("IPWho.org has no network data for this address.")
