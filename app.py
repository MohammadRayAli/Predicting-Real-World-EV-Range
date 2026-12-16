#!/usr/bin/env python3
"""EV Range Lab 2.0: local, standard-library web app."""
import argparse
import json
import math
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from ev_range_model import Vehicle, segment_energy, MILE_M, available_capacity, range_from_energy, simulate_route

ROOT = Path(__file__).resolve().parent

def calculate_single(data):
    if not isinstance(data, dict):
        raise ValueError('Expected a set of input values.')
    def number(key, label):
        try:
            x = float(data[key])
        except (KeyError, TypeError, ValueError):
            raise ValueError(f'{label} must be a number.')
        if not math.isfinite(x):
            raise ValueError(f'{label} must be a finite number.')
        return x
    speed = number('speed', 'Speed')
    efficiency = number('efficiency', 'Average efficiency')
    capacity = number('capacity', 'Usable battery capacity')
    start = number('start_soc', 'Starting charge')
    reserve = number('reserve_soc', 'Reserve charge')
    temperature = number('temperature', 'Temperature')
    wind = number('wind', 'Headwind')
    grade = number('grade', 'Road grade')
    grade_mode = data.get('grade_mode', 'sustained')
    if grade_mode not in ('sustained', 'hill'):
        raise ValueError('Road grade mode must be sustained or hill.')
    hill_miles = number('hill_miles', 'Hill road distance') if grade_mode == 'hill' else 1.0
    if not 0 < hill_miles <= 1000:
        raise ValueError('Hill road distance must be greater than 0 and no more than 1,000 miles.')
    mass = number('mass', 'Vehicle mass')
    cd = number('cd', 'Drag coefficient')
    area = number('area', 'Frontal area')
    rolling = number('rolling', 'Rolling resistance coefficient')
    drive = number('drive', 'Drivetrain efficiency')
    aux = number('aux', 'Base accessory load')
    heat = number('heat', 'Heating load')
    cooling = number('cooling', 'Cooling load')
    pressure = number('pressure', 'Air pressure')
    # Optional for compatibility with existing API clients. Zero disables capacity loss.
    cold_loss = 0.0
    if 'cold_loss' in data:
        cold_loss = number('cold_loss', 'Cold capacity loss')
    if not 0 <= cold_loss <= 1:
        raise ValueError('Cold capacity loss must be between 0 and 1 percent per °F.')
    crosswind = number('crosswind', 'Crosswind') if 'crosswind' in data else 0.0
    regen = number('regen', 'Regeneration efficiency') if 'regen' in data else 65.0
    max_regen = number('max_regen', 'Maximum regeneration power') if 'max_regen' in data else 60.0
    if not -100 <= crosswind <= 100:
        raise ValueError('Crosswind must be between -100 and 100 mph.')
    if not 0 <= regen <= 100 or not 0 <= max_regen <= 500:
        raise ValueError('Regeneration efficiency must be 0–100% and power 0–500 kW.')
    if not 0 < speed <= 200:
        raise ValueError('Speed must be greater than 0 and no more than 200 mph.')
    if not 0 < efficiency <= 20:
        raise ValueError('Average efficiency must be greater than 0 and no more than 20 mi/kWh.')
    if not 0 <= reserve < start <= 100:
        raise ValueError('Charge must satisfy 0 ≤ reserve < start ≤ 100%.')
    if not -30 <= grade <= 30:
        raise ValueError('Road grade must be between -30% and 30%.')
    if not -100 <= wind <= 100:
        raise ValueError('Headwind must be between -100 and 100 mph.')
    if not -100 <= temperature <= 140:
        raise ValueError('Temperature must be between -100°F and 140°F.')
    if not 10000 <= pressure <= 120000:
        raise ValueError('Local air pressure must be 10,000–120,000 Pa.')
    if not 0 < capacity <= 300:
        raise ValueError('Usable battery must be greater than 0 and no more than 300 kWh.')
    if not 0 < mass <= 10000 or not 0 < area <= 15:
        raise ValueError('Mass must be 0–10,000 kg and frontal area 0–15 m² (both greater than 0).')
    if not 0 <= cd <= 2 or not 0 <= rolling <= 0.1:
        raise ValueError('Drag coefficient must be 0–2 and rolling resistance 0–0.1.')
    if any(not 0 <= n <= 50 for n in (aux, heat, cooling)):
        raise ValueError('Accessory, heating and cooling loads must each be 0–50 kW.')
    if not 0 < drive <= 100:
        raise ValueError('Drivetrain efficiency must be between 0 and 100%.')
    vehicle = Vehicle(name=str(data.get('vehicle','Custom'))[:100], usable_battery_kwh=capacity,
        mass_kg=mass, drag_coefficient=cd, frontal_area_m2=area,
        rolling_resistance_coefficient=rolling, drivetrain_efficiency=drive/100,
        base_aux_kw=aux, cabin_heat_kw=heat, cabin_cooling_kw=cooling,
        rated_consumption_wh_per_mile=1000/efficiency,
        cold_capacity_loss_per_f=cold_loss/100,
        regen_efficiency=regen/100, max_regen_kw=max_regen)
    vehicle.validate()
    # A road grade g is rise/horizontal distance, not rise/road distance.
    gradient = grade/100
    elevation_m = MILE_M * gradient / math.sqrt(1 + gradient*gradient)
    segment = segment_energy(vehicle, 1.0, speed, elevation_m, temperature, wind, pressure, crosswind)
    adjusted_capacity = available_capacity(vehicle, temperature)
    budget = adjusted_capacity * (start-reserve)/100
    physics_wh_mile = segment['net_kwh']*1000
    # One sustained downhill mile cannot predict where a battery fills; do not extrapolate it.
    physics_range = range_from_energy(budget, segment['net_kwh'])
    terrain_results = {}
    if grade_mode == 'hill':
        # Traverse one finite hill, then extrapolate only the following flat road.
        # Route simulation enforces battery fullness, reserve and regen limits.
        row = dict(distance_miles=hill_miles, speed_mph=speed,
                   elevation_change_m=elevation_m*hill_miles, temperature_f=temperature,
                   headwind_mph=wind, pressure_pa=pressure, crosswind_mph=crosswind)
        _, route = simulate_route(vehicle, [row], start, reserve)
        hill = route[0]
        flat = segment_energy(vehicle, 1, speed, 0, temperature, wind, pressure, crosswind)
        remaining = max(0.0, hill['battery_kwh']-adjusted_capacity*reserve/100)
        after_hill = range_from_energy(remaining, flat['net_kwh'])
        physics_range = (hill['traveled_miles'] if not hill['completed'] else
                         hill_miles+after_hill if after_hill is not None else None)
        terrain_results = {'hill_elevation_change_m': elevation_m*hill_miles,
                           'hill_traveled_miles': hill['traveled_miles'],
                           'hill_actual_net_kwh': hill['actual_net_kwh'],
                           'hill_rejected_regen_kwh': hill['rejected_regen_kwh'],
                           'hill_exit_soc_percent': hill['soc_percent']}
    return {**terrain_results, 'adjusted_capacity_kwh':adjusted_capacity, 'budget_kwh':budget, 'baseline_wh_mile':1000/efficiency,
            'baseline_range_miles': budget*efficiency,
            'physics_wh_mile':physics_wh_mile, 'physics_range_miles':physics_range,
            'air_density':segment['air_density_kg_m3'],
            'auxiliary_wh_mile':segment['auxiliary_kwh']*1000,
            'propulsion_wh_mile':segment['propulsion_kwh']*1000,
            'regen_wh_mile':segment['potential_regen_kwh']*1000,
            'aero_wheel_wh_mile':segment['aero_wheel_kwh']*1000,
            'rolling_wheel_wh_mile':segment['rolling_wheel_kwh']*1000,
            'grade_wheel_wh_mile':segment['grade_wheel_kwh']*1000,
            'conversion_loss_wh_mile':segment['conversion_loss_kwh']*1000,
            'base_auxiliary_wh_mile':segment['base_auxiliary_kwh']*1000,
            'hvac_wh_mile':segment['hvac_kwh']*1000}

def calculate(data):
    """Legacy single temperature or a sampled interval; never average the weather."""
    if not isinstance(data, dict):
        raise ValueError('Expected a set of input values.')
    if 'temperature_min' not in data and 'temperature_max' not in data:
        return calculate_single(data)
    try:
        low = float(data['temperature_min'])
        high = float(data['temperature_max'])
    except (KeyError, TypeError, ValueError):
        raise ValueError('Enter both minimum and maximum temperatures.')
    if not all(math.isfinite(t) and -100 <= t <= 140 for t in (low, high)):
        raise ValueError('Temperatures must be finite and between -100°F and 140°F.')
    if low > high:
        raise ValueError('Minimum temperature must not exceed maximum temperature.')
    # At most 241 intervals, spaced no more than 1 F, plus model breakpoints.
    steps = max(1, math.ceil(high - low))
    temperatures = {low + (high-low)*i/steps for i in range(steps+1)}
    temperatures.update(t for t in (50, 68, 80) if low <= t <= high)
    results = [calculate_single({**data, 'temperature': t}) for t in sorted(temperatures)]
    bands = {}
    for key in results[0]:
        values = [r[key] for r in results]
        # Any non-extrapolatable scenario means no finite full-interval range.
        bands[key] = {'min': min(values), 'max': max(values)} if all(v is not None for v in values) else {'min': None, 'max': None}
    return {'temperature_min': low, 'temperature_max': high,
            'sample_count': len(results), 'bands': bands,
            'has_nonpositive_energy': any(r['physics_range_miles'] is None for r in results)}

class Handler(BaseHTTPRequestHandler):
    def reply(self, status, content, content_type):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(content)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.end_headers()
        self.wfile.write(content)
    def do_GET(self):
        path = urlsplit(self.path).path
        if path == '/api/vehicles':
            return self.reply(200, (ROOT/'data/vehicle_catalog.json').read_bytes(),
                              'application/json; charset=utf-8')
        if path != '/':
            return self.reply(404,b'Not found','text/plain; charset=utf-8')
        return self.reply(200,(ROOT/'index.html').read_bytes(),'text/html; charset=utf-8')
    def do_POST(self):
        if urlsplit(self.path).path != '/api/calculate':
            return self.reply(404,b'Not found','text/plain; charset=utf-8')
        try:
            length = int(self.headers.get('Content-Length','0'))
            if length <= 0 or length > 16000:
                raise ValueError('Input too large or empty.')
            data = json.loads(self.rfile.read(length).decode('utf-8'))
            out = calculate(data)
            body = json.dumps({'ok':True,'result':out}, allow_nan=False).encode()
            self.reply(200,body,'application/json; charset=utf-8')
        except (ValueError, TypeError, UnicodeDecodeError) as exc:
            self.reply(400,json.dumps({'ok':False,'error':str(exc)}).encode(),'application/json; charset=utf-8')

def main():
    p=argparse.ArgumentParser(description='Local research GUI; not navigation software.')
    p.add_argument('--host',default='127.0.0.1',help='bind address (default: 127.0.0.1)')
    p.add_argument('--port',type=int,default=8000)
    args=p.parse_args()
    server=ThreadingHTTPServer((args.host,args.port),Handler)
    print(f'EV Range Lab is running on http://{args.host}:{args.port} (Ctrl+C to stop)',flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
if __name__=='__main__': main()
