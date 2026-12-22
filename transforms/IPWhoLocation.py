from maltego_trx.entities import IPAddress, Location
from maltego_trx.transform import DiscoverableTransform

from extensions import registry
from ipwho_client import IPWhoError, get_api_key, lookup, number, text


@registry.register_transform(
    display_name="IPWho.org Location",
    input_entity=IPAddress,
    description="Estimated country, region, city, postal code and coordinates for an IP address, from IPWho.org.",
    output_entities=[Location],
    disclaimer="An IP location is an estimate. It is not the position of a person or device.",
)
class IPWhoLocation(DiscoverableTransform):
    """Look up the estimated location of an IP address with the IPWho.org API."""

    @classmethod
    def create_entities(cls, request, response):
        try:
            result = lookup(request.Value, get_api_key())
        except IPWhoError as error:
            response.addUIMessage(str(error), messageType="PartialError")
            return
        place = result["location"]
        lat = number(place, "latitude", -90, 90)
        lon = number(place, "longitude", -180, 180)
        country, region, city = text(place, "country"), text(place, "region"), text(place, "city")
        if city or region:
            parts = [part for part in (city, region, text(place, "countryCode") or country) if part]
        else:
            parts = [part for part in (country or text(place, "countryCode"),) if part]
        if not parts and (lat is None or lon is None):
            response.addUIMessage("IPWho.org has no location for this address.")
            return
        # region and city can be null, so the label is built only from what is there.
        entity = response.addEntity(Location, ", ".join(parts) or f"{lat}, {lon}")
        for name, value in (
            ("country", country),
            ("countrycode", text(place, "countryCode")),
            ("city", city),
            ("location.area", region),
            ("zipcode", text(place, "postal_Code")),
        ):
            if value is not None:
                entity.addProperty(name, value=value)
        if lat is not None and lon is not None:
            entity.addProperty("latitude", value=str(lat))
            entity.addProperty("longitude", value=str(lon))
        radius = number(place, "accuracy_radius", 0, 20038)
        if radius is not None:
            entity.addProperty("accuracy_radius_km", displayName="Accuracy radius (km)", value=str(radius))
        entity.addDisplayInformation("Estimated from IP address data by IPWho.org.", "Source")
