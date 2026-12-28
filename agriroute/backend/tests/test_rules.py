from app.services.advisor import advice
from app.services.revenue import net_revenue

VEHICLE = {"capacity_kg": 3000, "rate_per_km": 30}
CHARGES = {"commission_rate": 0.04, "loading_per_quintal": 15, "other": 100}


def test_net_revenue_by_hand():
    # 36000 sale - 1440 commission - 900 transport - 300 loading - 100 other
    assert net_revenue(2000, 18, 30, VEHICLE, CHARGES) == 33260


def test_two_trips_cost_double_transport():
    one = net_revenue(3000, 18, 30, VEHICLE, CHARGES)
    two = net_revenue(3001, 18, 30, VEHICLE, CHARGES)
    assert one - two > 850


def test_advice():
    assert advice(100, 130, 110) == "wait"
    assert advice(100, 90, 80) == "sell_now"
    assert advice(100, 120, 90) == "not_sure"
