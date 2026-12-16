#!/usr/bin/env python3
"""Physics-based EV range and route estimator. Python 3.9+, standard library only.

Example:
  python ev_range_model.py --example-config example_vehicle.json
  python ev_range_model.py --config example_vehicle.json --speed 70 --temperature 35
  python ev_range_model.py --config example_vehicle.json --route example_route.csv --output results.csv
See README.md for assumptions, inputs, and limitations.
"""
import argparse
import csv
import json
import math
import sys
from dataclasses import dataclass, fields
from pathlib import Path

MILE_M = 1609.344
MPH_MS = 0.44704
G = 9.80665

@dataclass
class Vehicle:
    name: str = 'Illustrative EV (not a measured vehicle)'
    usable_battery_kwh: float = 75.0
    mass_kg: float = 2000.0
    drag_coefficient: float = 0.27
    frontal_area_m2: float = 2.65
    rolling_resistance_coefficient: float = 0.010
    drivetrain_efficiency: float = 0.90
    regen_efficiency: float = 0.65
    max_regen_kw: float = 60.0
    base_aux_kw: float = 0.5
    cabin_heat_kw: float = 2.0
    cabin_cooling_kw: float = 1.0
    heating_below_f: float = 50.0
    cooling_above_f: float = 80.0
    rated_consumption_wh_per_mile: float = 300.0
    # Optional simple capacity adjustment; 0 means no modeled temperature effect.
    cold_capacity_loss_per_f: float = 0.0
    cold_capacity_reference_f: float = 68.0
    minimum_capacity_fraction: float = 0.70

    def validate(self):
        positive = ('usable_battery_kwh', 'mass_kg', 'frontal_area_m2',
                    'rated_consumption_wh_per_mile')
        nonnegative = ('drag_coefficient', 'rolling_resistance_coefficient',
                       'max_regen_kw', 'base_aux_kw', 'cabin_heat_kw',
                       'cabin_cooling_kw', 'cold_capacity_loss_per_f')
        for f in fields(self):
            value = getattr(self, f.name)
            if f.name != 'name' and (not isinstance(value, (int, float)) or not math.isfinite(value)):
                raise ValueError(f'{f.name} must be a finite number')
        for name in positive:
            if getattr(self, name) <= 0:
                raise ValueError(f'{name} must be greater than zero')
        for name in nonnegative:
            if getattr(self, name) < 0:
                raise ValueError(f'{name} cannot be negative')
        for name in ('drivetrain_efficiency', 'minimum_capacity_fraction'):
            if not 0 < getattr(self, name) <= 1:
                raise ValueError(f'{name} must be in (0, 1]')
        if not 0 <= self.regen_efficiency <= 1:
            raise ValueError('regen_efficiency must be between 0 and 1')
        if self.heating_below_f > self.cooling_above_f:
            raise ValueError('heating_below_f must not exceed cooling_above_f')


def air_density(temperature_f, pressure_pa):
    """Dry-air ideal-gas approximation; pressure is local, not sea-level adjusted."""
    kelvin = (temperature_f - 32) * 5 / 9 + 273.15
    if kelvin <= 0 or pressure_pa <= 0:
        raise ValueError('Temperature must be above absolute zero and pressure positive')
    return pressure_pa / (287.05 * kelvin)


def available_capacity(vehicle, temperature_f):
    loss = vehicle.cold_capacity_loss_per_f * max(0.0, vehicle.cold_capacity_reference_f - temperature_f)
    return vehicle.usable_battery_kwh * max(vehicle.minimum_capacity_fraction, 1.0 - loss)


def segment_energy(vehicle, distance_miles, speed_mph, elevation_change_m,
                   temperature_f, headwind_mph, pressure_pa, crosswind_mph=0.0):
    """Constant-speed segment; signed net kWh can be negative on a descent.

    distance is road distance, elevation change is vertical; positive wind is
    a headwind. Drag opposes relative air velocity, including strong tailwinds. Crosswind uses
    the along-road component of vector drag with constant CdA (no yaw correction).
    """
    values = (distance_miles, speed_mph, elevation_change_m, temperature_f, headwind_mph, pressure_pa, crosswind_mph)
    if not all(math.isfinite(x) for x in values):
        raise ValueError('Segment inputs must be finite')
    if distance_miles <= 0 or speed_mph <= 0:
        raise ValueError('Segment distance and speed must be greater than zero')
    vehicle.validate()
    distance_m = distance_miles * MILE_M
    slope_sine = elevation_change_m / distance_m
    if abs(slope_sine) >= 1:
        raise ValueError('Absolute elevation change must be smaller than segment distance')
    slope_cosine = math.sqrt(1 - slope_sine ** 2)
    air_speed = (speed_mph + headwind_mph) * MPH_MS
    rho = air_density(temperature_f, pressure_pa)
    drag_n = 0.5 * rho * vehicle.drag_coefficient * vehicle.frontal_area_m2 * air_speed * math.hypot(air_speed, crosswind_mph * MPH_MS)
    rolling_n = vehicle.rolling_resistance_coefficient * vehicle.mass_kg * G * slope_cosine
    gravity_n = vehicle.mass_kg * G * slope_sine
    aero_kwh = drag_n * distance_m / 3.6e6
    rolling_kwh = rolling_n * distance_m / 3.6e6
    grade_kwh = gravity_n * distance_m / 3.6e6
    wheel_kwh = aero_kwh + rolling_kwh + grade_kwh
    hours = distance_miles / speed_mph
    if wheel_kwh >= 0:
        propulsion_kwh = wheel_kwh / vehicle.drivetrain_efficiency
        recovered_kwh = 0.0
    else:
        propulsion_kwh = 0.0
        recovered_kwh = min(-wheel_kwh * vehicle.regen_efficiency, vehicle.max_regen_kw * hours)
    # Illustrative linear loads, not measured HVAC performance. No step at thresholds.
    # Entered loads are reached 18 F below heating / 15 F above cooling threshold.
    hvac_kw = (vehicle.cabin_heat_kw * max(0.0, vehicle.heating_below_f - temperature_f) / 18.0
               + vehicle.cabin_cooling_kw * max(0.0, temperature_f - vehicle.cooling_above_f) / 15.0)
    auxiliary_kwh = (vehicle.base_aux_kw + hvac_kw) * hours
    return {'net_kwh': propulsion_kwh + auxiliary_kwh - recovered_kwh,
            'propulsion_kwh': propulsion_kwh, 'auxiliary_kwh': auxiliary_kwh,
            'potential_regen_kwh': recovered_kwh, 'air_density_kg_m3': rho,
            'aero_wheel_kwh': aero_kwh, 'rolling_wheel_kwh': rolling_kwh,
            'grade_wheel_kwh': grade_kwh,
            'conversion_loss_kwh': (propulsion_kwh - wheel_kwh if wheel_kwh >= 0
                                    else -wheel_kwh - recovered_kwh),
            'base_auxiliary_kwh': vehicle.base_aux_kw * hours,
            'hvac_kwh': hvac_kw * hours}


def range_from_energy(budget_kwh, net_kwh_per_mile):
    """No extrapolated range for zero/negative net demand (including roundoff)."""
    return budget_kwh / net_kwh_per_mile if net_kwh_per_mile > 1e-12 else None


def flat_estimate(vehicle, speed, temperature, headwind, pressure, start_soc, reserve_soc):
    capacity = available_capacity(vehicle, temperature)
    budget = capacity * (start_soc - reserve_soc) / 100
    energy = segment_energy(vehicle, 1, speed, 0, temperature, headwind, pressure)
    wh_per_mile = energy['net_kwh'] * 1000
    physics_range = range_from_energy(budget, energy['net_kwh'])
    baseline_range = budget * 1000 / vehicle.rated_consumption_wh_per_mile
    return capacity, budget, wh_per_mile, physics_range, baseline_range


def read_route(path, default_temp, default_wind, default_pressure):
    with open(path, newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or not {'distance_miles', 'speed_mph'}.issubset(reader.fieldnames):
            raise ValueError('Route CSV requires distance_miles and speed_mph headers')
        rows = []
        for line, row in enumerate(reader, 2):
            if not any((v or '').strip() for v in row.values() if isinstance(v, str)):
                continue
            def number(name, default):
                text = (row.get(name) or '').strip()
                try:
                    return float(text) if text else default
                except ValueError as exc:
                    raise ValueError(f'Route line {line}: invalid {name}: {text!r}') from exc
            rows.append({'distance_miles': number('distance_miles', 0),
                         'speed_mph': number('speed_mph', 0),
                         'elevation_change_m': number('elevation_change_m', 0),
                         'temperature_f': number('temperature_f', default_temp),
                         'headwind_mph': number('headwind_mph', default_wind),
                         'pressure_pa': number('pressure_pa', default_pressure),
                         'crosswind_mph': number('crosswind_mph', 0)})
        if not rows:
            raise ValueError('Route CSV contains no segments')
        return rows


def simulate_route(vehicle, rows, start_soc, reserve_soc):
    vehicle.validate()
    if not rows:
        raise ValueError('Route must contain at least one segment')
    if not all(math.isfinite(v) for v in (start_soc, reserve_soc)) or not 0 <= reserve_soc < start_soc <= 100:
        raise ValueError('Charge must satisfy 0 <= reserve < start <= 100')
    # Battery capacity is fixed for a route using its first segment's temperature.
    # This avoids inventing/losing energy as ambient temperature changes.
    capacity = available_capacity(vehicle, rows[0]['temperature_f'])
    battery = capacity * start_soc / 100
    reserve = capacity * reserve_soc / 100
    results = []
    for i, row in enumerate(rows, 1):
        energy = segment_energy(vehicle, **row)
        net = energy['net_kwh']
        # Constant conditions mean energy varies linearly with distance in a segment.
        fraction = min(1.0, max(0.0, (battery - reserve) / net)) if net > 0 else 1.0
        actual_net = net * fraction
        # At full charge, excess braking energy is rejected, not stored.
        previous_battery = battery
        battery = min(capacity, battery - actual_net)
        rejected_regen = max(0.0, previous_battery - actual_net - capacity)
        accepted_net = previous_battery - battery
        results.append({'segment': i, 'planned_miles': row['distance_miles'],
                        'traveled_miles': row['distance_miles'] * fraction,
                        'modeled_net_kwh': actual_net,
                        'actual_net_kwh': accepted_net,
                        'rejected_regen_kwh': rejected_regen,
                        'battery_kwh': battery, 'soc_percent': 100 * battery / capacity,
                        'completed': fraction >= 1.0 - 1e-12})
        if fraction < 1.0:
            break
    return capacity, results


def main():
    p = argparse.ArgumentParser(description='Estimate EV range or simulate a route. Values are illustrative, not for navigation.')
    p.add_argument('--config', help='JSON vehicle parameters; omitted fields use illustrative defaults')
    p.add_argument('--example-config', metavar='FILE', help='write illustrative configuration and exit')
    p.add_argument('--speed', type=float, default=70.0, help='constant speed mph (default 70)')
    p.add_argument('--temperature', type=float, default=68.0, help='ambient temperature °F (default 68)')
    p.add_argument('--headwind', type=float, default=0.0, help='headwind mph; negative is tailwind')
    p.add_argument('--pressure', type=float, default=101325.0, help='local air pressure Pa (default 101325)')
    p.add_argument('--start-soc', type=float, default=100.0, help='starting state of charge percent (default 100)')
    p.add_argument('--reserve-soc', type=float, default=10.0, help='reserve state of charge percent (default 10)')
    p.add_argument('--route', help='CSV route file; row conditions override command-line defaults')
    p.add_argument('--output', help='write route segment results to CSV (requires --route)')
    args = p.parse_args()
    try:
        if args.example_config:
            Path(args.example_config).write_text(json.dumps(Vehicle().__dict__, indent=2) + '\n', encoding='utf-8')
            print(f'Wrote illustrative configuration to {args.example_config}')
            return
        if args.output and not args.route:
            raise ValueError('--output requires --route')
        data = {}
        if args.config:
            with open(args.config, encoding='utf-8') as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError('Vehicle configuration must be a JSON object')
        vehicle = Vehicle(**data)
        vehicle.validate()
        if not all(math.isfinite(x) for x in (args.start_soc, args.reserve_soc)) or not 0 <= args.reserve_soc < args.start_soc <= 100:
            raise ValueError('SOC must satisfy 0 <= reserve < start <= 100')
        print(f'Vehicle: {vehicle.name}')
        print('Estimates only; not a substitute for the vehicle range display or trip planning.\n')
        if args.route:
            route = read_route(args.route, args.temperature, args.headwind, args.pressure)
            capacity, results = simulate_route(vehicle, route, args.start_soc, args.reserve_soc)
            traveled = sum(r['traveled_miles'] for r in results)
            planned = sum(r['distance_miles'] for r in route)
            complete = len(results) == len(route) and results[-1]['completed']
            print(f'Temperature-adjusted usable capacity: {capacity:.2f} kWh (fixed at first segment temperature)')
            print(f'Route completed: {"yes" if complete else "no"}')
            print(f'Distance traveled: {traveled:.2f} / {planned:.2f} miles')
            print(f'Final battery: {results[-1]["battery_kwh"]:.2f} kWh ({results[-1]["soc_percent"]:.1f}% SOC)')
            if args.output:
                with open(args.output, 'w', newline='', encoding='utf-8') as f:
                    writer = csv.DictWriter(f, fieldnames=list(results[0]))
                    writer.writeheader()
                    writer.writerows(results)
                print(f'Segment results written to {args.output}')
        else:
            capacity, budget, whmi, phys, base = flat_estimate(vehicle, args.speed, args.temperature, args.headwind, args.pressure, args.start_soc, args.reserve_soc)
            print(f'Temperature-adjusted usable capacity: {capacity:.2f} kWh')
            print(f'Energy available above reserve: {budget:.2f} kWh')
            range_text = f'{phys:.1f} miles' if phys is not None else 'N/A (zero or negative net energy)'
            print(f'Physics model: {whmi:.1f} Wh/mile; estimated range: {range_text}')
            print(f'Fixed-consumption baseline: {vehicle.rated_consumption_wh_per_mile:.1f} Wh/mile; estimated range: {base:.1f} miles')
    except (ValueError, TypeError, OSError, json.JSONDecodeError) as exc:
        p.exit(2, f'Error: {exc}\n')

if __name__ == '__main__':
    main()
