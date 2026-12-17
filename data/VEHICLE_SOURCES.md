# US vehicle reference catalog — incomplete research preview

## Scope and limitations

The 195 entries are EPA **configurations**, not a complete catalog of retail
trims. They cover the matching families in one pinned, third-party copy of the
EPA/DOE vehicles CSV. Neither current completeness nor row-by-row agreement with
the agency download has been established. Do not advertise this as “all trims and
years with verified physics.” Model years can precede their calendar year.

- Volkswagen ID.4: 2021–2026 in this snapshot.
- Ford Mustang Mach-E: 2021–2026 in this snapshot.
- Tesla Model Y: 2020–2027 in this snapshot.
- Subaru Trailseeker: 2026–2027, 4 configurations.
- Toyota bZ: 2026–2027, 11 configurations (excludes bZ4X and bZ Woodland).
- Tesla Model 3: 2017–2027, 46 configurations.
- Cadillac LYRIQ: 2023–2027, 19 configurations; excludes the specialty Hearse record.
- Cadillac OPTIQ: 2026–2027, 12 configurations. No 2025 entry is present in this snapshot; this is a coverage gap, not a claim that the model did not exist.

These new families are reference-only, with the same mirror-verification limits.
Model-year coverage reflects the snapshot and is not a current availability claim.

Original agency download: https://www.fueleconomy.gov/feg/download.shtml

Agency field dictionary: https://www.fueleconomy.gov/feg/ws/index.shtml#vehicle

Transport copy:
https://github.com/Siddharth-Dhumal/supercars-final-project/blob/125bfa9325567fb4cfcf99339bb4c515ed692c22/vehicles.csv

`vehicle_catalog.json` records the source commit and full CSV SHA-256. Each entry
also has its agency record ID/link and the original created/modified dates.
Direct access to the agency download was unavailable in this environment. The
mirror attributes the dataset to EPA/DOE; that attribution is not independent
verification. Only the matching records are bundled, not the full ~22 MB CSV.

One spot-check: the agency search result for the 2023 ID.4 lists the Pro S at
275 miles and rounded 32 kWh/100 mi, consistent with imported record #46036
(31.5315 before rounding). This does not verify the remaining rows.
https://www.fueleconomy.gov/feg/PowerSearch.do?action=noform&year1=2023&year2=2023&make=Volkswagen&baseModel=ID.4&srchtyp=ymm&pageno=1

## Field interpretation

- `configuration`: source model string, preserved verbatim; not a retail trim map.
- `epa_range_miles`: source `range`; a label/test-cycle reference, not a prediction.
- `epa_combined_kwh_per_100_miles`: source `combE`; grid-side electricity use
  includes charging losses. **Do not invert it into a battery-side baseline** or
  derive usable battery capacity by multiplying it by rated range.
- `drive`: source drivetrain description, not a drivetrain efficiency.
- `physics: null` and `retail_trim_mapping: null`: explicitly unverified.

All current physics values remain custom/illustrative. Selecting a catalog record
changes the scenario label and displays reference ratings; it does not silently
load generic values as if they were sourced vehicle specifications.

## Work still required for the user's full request

1. Check the catalog against direct agency data and dated manufacturer brochures.
2. Map every retail trim/year/drive/battery/wheel combination; preserve midyear
   changes rather than collapsing them into a single model label.
3. Source usable (not gross) battery capacity, curb mass and loading assumptions,
   drag coefficient and frontal area for each distinct version.
4. Label rolling resistance, drivetrain/regen efficiency and HVAC assumptions
   separately where manufacturers do not publish applicable measured values.
5. Add field-level citations, units, model applicability and verification status
   before enabling a physics preset. Validate predictions against independent trips.

Volkswagen's 2023 press kit illustrates why this matters: retail S Plus variants
are not individually named in the EPA model list, and published 62/82 kWh packs
are explicitly **gross**, not the calculator's usable capacity.
https://media.vw.com/press-kits/2023-id4-press-kit

## Reproduce extraction

Obtain the exact CSV at the pinned commit, then run:

```
python3 tools/import_epa_catalog.py path/to/vehicles.csv
```

The importer rejects other hashes. Updating the mirror requires an explicit
provenance/coverage review. All data is served locally with no browser CDN calls.
