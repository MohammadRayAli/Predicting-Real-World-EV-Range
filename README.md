# EV Range Lab — version 3.0 Beta (prerelease)

A small local browser GUI backed by Python 3.9+ standard library. It compares a fixed-efficiency range estimate with a steady-speed physics model. **Research/education only: not for real-world navigation, trip planning or charging decisions.**

## Run on your computer

1. Download and unzip the project. Open a terminal in the extracted `ev_range_gui` folder.
2. Run `python app.py` (Windows: `py app.py`; macOS/Linux may require `python3 app.py`).
3. Open **http://127.0.0.1:8000** in your browser. Press Ctrl+C in the terminal to stop the server.

No pip packages or network access are needed. By default the server binds only to your computer. If port 8000 is busy, run `python app.py --port 8001` and open `http://127.0.0.1:8001`. `--host 0.0.0.0` makes it available on your network; only use it in a trusted environment. Data is processed locally by the server and not stored; the CSV download is created in your browser.

## Important assumptions

- Vehicle catalog (research reference): select a U.S. family, model year and EPA configuration to view reference range and grid electricity-use ratings. The 195 imported entries come from a pinned third-party EPA CSV mirror, not a newly verified direct agency download. EPA configurations do not enumerate every retail trim. **Physics presets are not verified and do not auto-load**; calculator inputs remain custom assumptions. See [source and coverage notes](data/VEHICLE_SOURCES.md) for provenance, gaps and the remaining manufacturer research.
- Fixed baseline: `available energy = usable kWh × (starting SOC − reserve SOC)/100`; baseline range is energy × user-entered mi/kWh, and baseline Wh/mile is 1000/mi-per-kWh. This efficiency is a fixed historic assumption: it does not change automatically when speed, grade or weather change. If historical consumption already reflects HVAC, don't add an HVAC correction to the baseline on top.
- Physics: use the underlying `segment_energy` calculation for one road mile at constant speed, wind, temperature, air pressure and grade. Available energy divided by modeled net kWh/mile estimates constant-condition range. Positive wind is a headwind. Grade is rise per horizontal distance; the code converts to elevation over road distance.
- Temperature changes dry-air density. HVAC now ramps continuously: heating kW = entered heating load × max(0, 50 − °F)/18; cooling kW = entered cooling load × max(0, °F − 80)/15. Thus entered loads apply at 32°F and 95°F, respectively, and keep growing beyond those points. This removes abrupt cutoffs; it is an illustrative linear approximation, not a calibrated heat-pump or cabin model. With HVAC disabled or different assumptions, hotter air can still reduce aerodynamic demand; total consumption is not universally monotonic.
- Optional cold capacity loss defaults to **0 (disabled)**. In the browser, enter percentage points per °F below 68°F; e.g. 0.2 corresponds to CLI configuration `cold_capacity_loss_per_f: 0.002`. Capacity fraction = max(0.70, 1 − loss-per-°F × max(0, 68 − ambient °F)). Both estimates use this adjusted energy budget; the baseline efficiency itself remains fixed. Ambient temperature is only a proxy for pack temperature: conditioning and pack thermal history are not modeled. No nonzero default is claimed without validation data. CLI configuration can also override the reference temperature and minimum fraction.
- CLI and web now both return no range (`None` / JSON `null`, displayed as N/A) when net demand is at or below 1e-12 kWh/mile, rather than reporting infinite range.
- Road grade is assumed to continue for the entire estimated range. Negative net consumption returns no physics range, because regeneration and battery fullness make extrapolation invalid. Even when positive, a sustained descent is not a realistic complete route and the model does not simulate regen caps from a full battery over range. On varied terrain, use a segment-by-segment route model instead.
- Steady average speed is only an approximation; real journeys involve acceleration, traffic, stop-and-go, varying weather and elevation. Actual range may differ substantially. Do not use the model's predicted or example numbers as measured test data.
- Export saves all inputs and outputs, but not citations or actual measurements. Keep a separate source log and distinguish physics estimates, published test results and the fixed baseline. Do not tune assumptions on the same test data used to evaluate model accuracy.

## Tests

Run `python -m unittest -v test_app.py`. This covers the fixed baseline, speed/wind/grade effects, downhill behavior, validation, and the local HTTP API. The underlying physics code is in `ev_range_model.py`.

## Validation status

This update has not been validated against measured driving data. Temperature and capacity assumptions remain illustrative. Verified physics presets are not included; the reference catalog is incomplete research, not a complete retail-trim database.

## Weather interval controls

Enter a minimum and maximum temperature, or equal values for a single scenario. The API accepts `temperature_min` and `temperature_max` (−100 to 140°F); legacy `temperature` requests still work. The interval is sampled at spacing no greater than 1°F, including endpoints and the 50/68/80°F model breakpoints. Results and CSV list independent sampled minima/maxima for each metric. They are not confidence bounds, exact mathematical extrema, or a changing-weather route simulation. If any sample has nonpositive net energy, no full-interval physics range is shown.

Wind presets assume calm 0, light 5, moderate 15, or strong 25 mph, with a separate headwind/tailwind choice and custom 0–100 mph magnitude. These are UI assumptions, not official wind categories. The API continues to receive signed sustained along-road `wind` in mph. Gusts are not modeled. A separate crosswind component is available under physics assumptions.

## Energy-balance improvements (2.0)

- Along-road aerodynamic force now uses `0.5 × rho × CdA × u × sqrt(u² + w²)`,
  where `u` is speed plus signed headwind and `w` is perpendicular crosswind.
  Zero crosswind reproduces the prior equation. This vector projection assumes
  constant drag area: side force, yaw-dependent coefficients and tire losses from
  crosswinds are not calibrated. It is not a vehicle-specific wind tunnel model.
- Web inputs now expose battery-side regen efficiency and maximum recovery power
  (defaults remain illustrative 65% and 60 kW). The route CSV accepts optional
  `crosswind_mph`, default zero; vehicle JSON already supports regen parameters.
- The expandable energy balance reports signed wheel work from air, tires and
  elevation; drive/braking losses; HVAC; and base accessories, in Wh/mile. At a
  single temperature their sum equals net battery demand. Braking losses include
  unrecovered energy, including power-cap losses. Temperature-band extrema can
  occur at different samples, so separate row extrema must not be added together.
- Route CSV output retains unconstrained `modeled_net_kwh` and adds
  `actual_net_kwh` (battery before minus battery after) and `rejected_regen_kwh`.
  At a full battery, recovery is curtailed rather than falsely reported as stored.
  Accounting identity: actual net = modeled net + rejected regeneration. Reserve
  depletion still truncates the segment at the traveled fraction.

No acceleration cycle, charging-loss model, pack thermal dynamics, SOC-dependent
regen taper, or measured-data calibration is claimed. The full-battery correction
applies to route simulation, not extrapolation of a constant-condition web mile.

## Road-grade update (2.0)

Choose a flat, uphill or downhill preset, or enter a custom −30% to +30% grade.
Grade is rise/horizontal distance, not angle; hill length is **road** distance.

- `grade_mode: sustained` (legacy API default): extrapolates the same slope over
  the entire range. The UI warns that sustained descents are not realistic routes.
- `grade_mode: hill`, with positive `hill_miles` up to 1,000: traverses a finite
  hill using route battery limits, then uses the remaining energy on flat road
  at unchanged speed, temperature, wind and auxiliary settings. If reserve is
  reached on the hill, range stops there. At full charge, excess regen is rejected.
  Temperature-interval requests simulate a separate full scenario per sample.
- Results show planned hill elevation change, distance actually reached, exit
  charge, and rejected recovery. Energy-per-mile rows describe the sloped segment,
  **not** the whole hill-plus-flat average. The baseline remains terrain-independent.

This is a simplified two-part terrain scenario, not map-based routing. It does
not update air pressure with altitude or model pack temperature / SOC regen taper.

## 3.0 Beta scope

This prerelease expands the reference catalog to eight families and 195 EPA configurations. Subaru Trailseeker, Toyota bZ, Tesla Model 3, Cadillac LYRIQ and Cadillac OPTIQ join the previous three families. It does not add verified vehicle-specific physics presets. The planned Mach-E physics work for 2.1 is still research only; no 2.1 fix is included. The catalog remains a pinned third-party EPA mirror with coverage gaps documented in data/VEHICLE_SOURCES.md.
