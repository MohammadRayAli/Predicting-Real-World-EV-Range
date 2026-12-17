# Mach-E work plan — target 2.1 (unreleased)

## Release gate

Do not describe the Mach-E model as accurate or validated merely because inputs
have citations. Source each applicable configuration, expose unsupported inputs,
and evaluate predictions against independent driving measurements. The user approved
uploading these research notes to GitHub. Calculator implementation and preview
review are still pending. No 2.1 release has been created.

## Primary-source findings

2024 Ford Mustang Mach-E Order Guide, July 1, 2024:
https://www.fromtheroad.ford.com/content/dam/fordmediasite/us/en/library/2024/order-guides/2024_Mustang_Mach-E_Order_Guide.pdf

Reviewed overview and order-combination sections:
- Standard Range usable capacity: 72 kWh.
- Extended Range usable capacity: 91 kWh.
- Premium: RWD/eAWD, standard or extended battery.
- Select overview permits extended-range eAWD; order-combination summary lists
  standard-range variants. Preserve availability/date caveats rather than assume
  the same combinations were sold throughout the year.
- GT: extended-range eAWD; Rally appears as a package, requiring further review.
- California Route 1 is listed as deleted for 2024.

These findings apply to 2024 only, not to all years in the EPA catalog. EPA
configuration names do not by themselves identify every retail trim/wheel choice.

## Inputs still needed

- Primary-source usable capacities and applicability for 2021–2023 and 2025–2026.
- Configuration-specific curb mass; add explicit occupant/cargo load separately.
- Drag coefficient AND frontal area (or defensible road-load coefficients).
  Width times height is not measured frontal area.
- Wheels/tires and road-load applicability, not a single universal tire coefficient.
- Separately labeled drivetrain, HVAC and regeneration assumptions where measured
  or manufacturer values are unavailable. No inversion of EPA grid consumption
  into battery-side efficiency or capacity.
- Independent trip/test consumption, speed, temperature and setup for holdout
  evaluation, not tuning to the same test used to claim accuracy.

## Implementation sequence

1. Build field-level provenance and explicit supported/unsupported configurations.
2. Load only sourced fields; make estimated fields conspicuous and editable.
3. Test selection/reset behavior, unit conversions and energy accounting.
4. Compare against independent measurements and document error and limitations.
5. Preview for approval, then consider publishing 2.1.
