import unittest

from fptracker.analysis import filtered_daily_min


def option(price, stops, hours):
    return {"day": "2026-11-10", "route": "BER-GIG", "trip": "t", "mode": "round_trip", "price": price,
            "stops": stops, "hours": hours, "layover_h": "", "self_transfer": 0}


class FilteredDailyMinTest(unittest.TestCase):
    def test_limits_and_unknown_values(self):
        options = [option(800, 2, 30.0), option(900, 1, 20.0), option(700, "", "")]
        key = ("2026-11-10", "BER-GIG", "t", "round_trip")
        self.assertEqual(filtered_daily_min(options)[key], 700)
        self.assertEqual(filtered_daily_min(options, max_stops=2)[key], 800)
        self.assertEqual(filtered_daily_min(options, max_stops=1, max_hours=24)[key], 900)
        self.assertEqual(filtered_daily_min(options, max_stops=0), {})


if __name__ == "__main__":
    unittest.main()
