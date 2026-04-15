"""
Shared Nigerian electricity sector reference data.
Importing from routers creates circular imports — keep these here.
"""

from app.models.zone import DisCo, ServiceBand

# State → DisCo assignment
STATE_DISCO: dict[str, DisCo] = {
    "FCT": DisCo.aedc, "Niger": DisCo.aedc, "Kogi": DisCo.aedc, "Nasarawa": DisCo.aedc,
    "Edo": DisCo.bedc, "Delta": DisCo.bedc, "Ekiti": DisCo.bedc, "Ondo": DisCo.bedc,
    "Enugu": DisCo.eedc, "Ebonyi": DisCo.eedc, "Anambra": DisCo.eedc,
    "Imo": DisCo.eedc, "Abia": DisCo.eedc,
    "Oyo": DisCo.ibedc, "Ogun": DisCo.ibedc, "Osun": DisCo.ibedc, "Kwara": DisCo.ibedc,
    "Plateau": DisCo.jedc, "Benue": DisCo.jedc,
    "Kaduna": DisCo.kaedco, "Kebbi": DisCo.kaedco, "Sokoto": DisCo.kaedco, "Zamfara": DisCo.kaedco,
    "Kano": DisCo.kedco, "Katsina": DisCo.kedco, "Jigawa": DisCo.kedco,
    "Rivers": DisCo.phedc, "Bayelsa": DisCo.phedc, "Cross River": DisCo.phedc,
    "Akwa Ibom": DisCo.phedc,
    "Adamawa": DisCo.yedc, "Taraba": DisCo.yedc, "Gombe": DisCo.yedc,
    "Borno": DisCo.yedc, "Yobe": DisCo.yedc,
    "Lagos": DisCo.ie,     # Ikeja Electric covers most of Lagos
}

# NERC band thresholds (hours/day)
BAND_HOURS: dict[ServiceBand, float] = {
    ServiceBand.A: 20.0,
    ServiceBand.B: 16.0,
    ServiceBand.C: 12.0,
    ServiceBand.D: 8.0,
    ServiceBand.E: 0.0,
}


def hours_to_band(hours: float) -> ServiceBand:
    for band, threshold in BAND_HOURS.items():
        if hours >= threshold:
            return band
    return ServiceBand.E
