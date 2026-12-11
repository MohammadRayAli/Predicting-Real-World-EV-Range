import json
import math
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from app import calculate, Handler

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
