import math


def net_revenue(qty_kg, price, km, vehicle, charges, storage_loss=0.0) -> float:
    """Money left after transport and market costs.

    km is one way. rate_per_km must be the hire cost per one-way km.
    """
    trips = math.ceil(qty_kg / vehicle["capacity_kg"])
    transport = trips * km * vehicle["rate_per_km"]
    sale = qty_kg * (1 - storage_loss) * price
    loading = qty_kg / 100 * charges["loading_per_quintal"]
    return round(sale * (1 - charges["commission_rate"]) - transport - loading - charges["other"], 2)
