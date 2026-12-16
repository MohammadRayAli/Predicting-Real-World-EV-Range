import json
import math
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from app import calculate, Handler
from ev_range_model import Vehicle, flat_estimate, segment_energy, simulate_route

EXAMPLE = dict(vehicle='Example', speed=70, efficiency=3.4, capacity=75,
               start_soc=100, reserve_soc=10, temperature=68, wind=0, grade=0,
               mass=2000, cd=0.27, area=2.65, rolling=0.01, drive=90,
               aux=0.5, heat=2, cooling=1, pressure=101325)

class CalculatorTests(unittest.TestCase):
    def test_baseline_and_budget(self):
        r=calculate(EXAMPLE)
        self.assertAlmostEqual(r['budget_kwh'],67.5)
        self.assertAlmostEqual(r['baseline_range_miles'],229.5)
        self.assertAlmostEqual(r['baseline_wh_mile'],1000/3.4)
    def test_increase_speed_changes_physics_not_fixed_baseline(self):
        low=calculate({**EXAMPLE,'speed':55})
        high=calculate({**EXAMPLE,'speed':75})
        self.assertGreater(high['physics_wh_mile'],low['physics_wh_mile'])
        self.assertEqual(high['baseline_range_miles'],low['baseline_range_miles'])
    def test_headwind_and_uphill(self):
        flat=calculate(EXAMPLE)
        wind=calculate({**EXAMPLE,'wind':10})
        uphill=calculate({**EXAMPLE,'grade':3})
        self.assertGreater(wind['physics_wh_mile'],flat['physics_wh_mile'])
        self.assertGreater(uphill['physics_wh_mile'],flat['physics_wh_mile'])
    def test_steep_descent_no_range(self):
        result=calculate({**EXAMPLE,'grade':-10})
        self.assertIsNone(result['physics_range_miles'])
    def test_invalid(self):
        for change in ({'speed':0},{'efficiency':0},{'start_soc':20,'reserve_soc':20},
                       {'temperature':float('nan')},{'grade':500},{'area':-1}):
            with self.subTest(change=change):
                with self.assertRaises(ValueError): calculate({**EXAMPLE,**change})
    def test_temperature_loads_are_continuous(self):
        for threshold in (50, 80):
            below = calculate({**EXAMPLE, 'temperature': threshold - 0.001})
            above = calculate({**EXAMPLE, 'temperature': threshold + 0.001})
            self.assertLess(abs(below['physics_wh_mile'] - above['physics_wh_mile']), 0.01)

    def test_hotter_weather_increases_hvac_and_default_consumption(self):
        warm = calculate({**EXAMPLE, 'temperature': 85})
        hot = calculate({**EXAMPLE, 'temperature': 100})
        self.assertGreater(hot['auxiliary_wh_mile'], warm['auxiliary_wh_mile'])
        self.assertGreater(hot['physics_wh_mile'], warm['physics_wh_mile'])

    def test_cold_capacity_is_optional_bounded_and_shared(self):
        disabled = calculate({**EXAMPLE, 'temperature': 0})
        enabled = calculate({**EXAMPLE, 'temperature': 0, 'cold_loss': 0.2})
        self.assertEqual(disabled['adjusted_capacity_kwh'], 75)
        self.assertAlmostEqual(enabled['adjusted_capacity_kwh'], 75 * (1 - 68 * 0.002))
        self.assertLess(enabled['baseline_range_miles'], disabled['baseline_range_miles'])
        self.assertLess(enabled['physics_range_miles'], disabled['physics_range_miles'])
        capped = calculate({**EXAMPLE, 'temperature': -100, 'cold_loss': 1})
        self.assertAlmostEqual(capped['adjusted_capacity_kwh'], 75 * 0.7)
        for value in (-1, 2, 'bad', float('nan')):
            with self.assertRaises(ValueError):
                calculate({**EXAMPLE, 'cold_loss': value})

    def test_cli_web_agree(self):
        for temperature in (0, 50, 68, 80, 100):
            vehicle = Vehicle(cold_capacity_loss_per_f=0.002,
                              rated_consumption_wh_per_mile=1000/3.4)
            cli = flat_estimate(vehicle, 70, temperature, 0, 101325, 100, 10)
            web = calculate({**EXAMPLE, 'temperature': temperature, 'cold_loss': 0.2})
            for actual, key in zip(cli, ('adjusted_capacity_kwh', 'budget_kwh',
                                        'physics_wh_mile', 'physics_range_miles',
                                        'baseline_range_miles')):
                self.assertAlmostEqual(actual, web[key])

    def test_cli_nonpositive_is_none(self):
        # Tailwind faster than ground speed provides a nonpositive flat-mile case.
        result = flat_estimate(Vehicle(), 30, 68, -150, 101325, 100, 10)
        self.assertIsNone(result[3])

    def test_tailwind_and_cold(self):
        normal = calculate(EXAMPLE)
        self.assertLess(calculate({**EXAMPLE, 'wind': -10})['physics_wh_mile'], normal['physics_wh_mile'])
        self.assertGreater(calculate({**EXAMPLE, 'temperature': 0})['physics_wh_mile'], normal['physics_wh_mile'])

    def test_regen_power_limit_and_route_fullness(self):
        vehicle = Vehicle(max_regen_kw=1)
        row = dict(distance_miles=1, speed_mph=30, elevation_change_m=-200,
                   temperature_f=68, headwind_mph=0, pressure_pa=101325)
        energy = segment_energy(vehicle, **row)
        self.assertAlmostEqual(energy['potential_regen_kwh'], 1/30)
        capacity, results = simulate_route(Vehicle(), [row], 100, 10)
        self.assertEqual(results[0]['battery_kwh'], capacity)

    def test_temperature_interval_matches_samples(self):
        result = calculate({**EXAMPLE, 'temperature_min': 30, 'temperature_max': 100})
        samples = [calculate({**EXAMPLE, 'temperature': t}) for t in range(30, 101)]
        self.assertEqual(result['sample_count'], 71)
        for key, band in result['bands'].items():
            self.assertAlmostEqual(band['min'], min(r[key] for r in samples))
            self.assertAlmostEqual(band['max'], max(r[key] for r in samples))
        # Best range is inside the interval, not at one of its endpoints.
        self.assertGreater(result['bands']['physics_range_miles']['max'],
                           max(samples[0]['physics_range_miles'], samples[-1]['physics_range_miles']))

    def test_equal_and_fractional_temperature_intervals(self):
        one = calculate({**EXAMPLE, 'temperature_min': 68, 'temperature_max': 68})
        self.assertEqual(one['sample_count'], 1)
        self.assertAlmostEqual(one['bands']['physics_range_miles']['min'], calculate(EXAMPLE)['physics_range_miles'])
        small = calculate({**EXAMPLE, 'temperature_min': 49.9, 'temperature_max': 50.1})
        self.assertEqual(small['sample_count'], 3)
        cold = calculate({**EXAMPLE, 'temperature_min': 0, 'temperature_max': 68, 'cold_loss': 0.2})
        self.assertLess(cold['bands']['budget_kwh']['min'], cold['bands']['budget_kwh']['max'])

    def test_invalid_temperature_intervals(self):
        for change in ({'temperature_min': 60, 'temperature_max': 30},
                       {'temperature_min': 0}, {'temperature_max': 50},
                       {'temperature_min': 'bad', 'temperature_max': 50},
                       {'temperature_min': 0, 'temperature_max': float('inf')},
                       {'temperature_min': -101, 'temperature_max': 50}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                calculate({**EXAMPLE, **change})

    def test_interval_nonpositive_energy(self):
        result = calculate({**EXAMPLE, 'grade': -10, 'temperature_min': 30, 'temperature_max': 50})
        self.assertTrue(result['has_nonpositive_energy'])
        self.assertIsNone(result['bands']['physics_range_miles']['max'])

    def test_http_api_and_static(self):
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
        try:
            url=f'http://127.0.0.1:{server.server_port}'
            with urlopen(url+'/') as resp:
                self.assertIn('EV Range Lab',resp.read().decode())
            req=Request(url+'/api/calculate',data=json.dumps(EXAMPLE).encode(),headers={'Content-Type':'application/json'})
            with urlopen(req) as resp:
                result=json.load(resp)
                self.assertAlmostEqual(result['result']['baseline_range_miles'],229.5)
            req=Request(url+'/api/calculate',data=b'{"speed":0}',headers={'Content-Type':'application/json'})
            with self.assertRaises(HTTPError) as e: urlopen(req)
            self.assertEqual(e.exception.code,400)
        finally:
            server.shutdown(); server.server_close(); thread.join()

if __name__=='__main__': unittest.main()
