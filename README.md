# EV Range Lab — version 1.2

A small local browser GUI backed by Python 3.9+ standard library. It compares a fixed-efficiency range estimate with a steady-speed physics model. **Research/education only: not for real-world navigation, trip planning or charging decisions.**

## Run on your computer

1. Download and unzip the project. Open a terminal in the extracted `ev_range_gui` folder.
2. Run `python app.py` (Windows: `py app.py`; macOS/Linux may require `python3 app.py`).
3. Open **http://127.0.0.1:8000** in your browser. Press Ctrl+C in the terminal to stop the server.

No pip packages or network access are needed. By default the server binds only to your computer. If port 8000 is busy, run `python app.py --port 8001` and open `http://127.0.0.1:8001`. `--host 0.0.0.0` makes it available on your network; only use it in a trusted environment. Data is processed locally by the server and not stored; the CSV download is created in your browser.

## Important assumptions

- The vehicle selector is a **label only**. It does not load exact specifications. The displayed starting inputs (including 3.4 mi/kWh) are illustrative and not a validation data set. Source and enter usable capacity, total mass, Cd, frontal area, rolling resistance, drivetrain efficiency and accessory loads for the exact model year, trim and wheels before presenting outputs as a vehicle comparison.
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

This update has not been validated against measured driving data. Temperature and capacity assumptions remain illustrative. Vehicle presets and a 36-car database are not included.

## Weather interval controls

Enter a minimum and maximum temperature, or equal values for a single scenario. The API accepts `temperature_min` and `temperature_max` (−100 to 140°F); legacy `temperature` requests still work. The interval is sampled at spacing no greater than 1°F, including endpoints and the 50/68/80°F model breakpoints. Results and CSV list independent sampled minima/maxima for each metric. They are not confidence bounds, exact mathematical extrema, or a changing-weather route simulation. If any sample has nonpositive net energy, no full-interval physics range is shown.

Wind presets assume calm 0, light 5, moderate 15, or strong 25 mph, with a separate headwind/tailwind choice and custom 0–100 mph magnitude. These are UI assumptions, not official wind categories. The API continues to receive signed sustained along-road `wind` in mph. Crosswinds and gusts are not modeled.
