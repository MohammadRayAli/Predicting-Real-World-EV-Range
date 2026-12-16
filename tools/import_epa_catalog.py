"""Extract the three US EV families from a pinned EPA CSV mirror (offline).

Usage: python3 tools/import_epa_catalog.py path/to/vehicles.csv
Refuses a different file hash: review provenance before updating the snapshot.
"""
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIRROR_COMMIT = '125bfa9325567fb4cfcf99339bb4c515ed692c22'


def build(path):
    raw = Path(path).read_bytes()
    expected = json.loads((ROOT / 'data/vehicle_catalog.json').read_text())['provenance']['csv_sha256']
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError('CSV hash differs from reviewed mirror snapshot')
    return extract(raw)


def extract(raw):
    rows = []
    for row in csv.DictReader(raw.decode('utf-8-sig').splitlines()):
        family = None
        if row['make'] == 'Volkswagen' and row['model'].startswith('ID.4'):
            family = 'Volkswagen ID.4'
        elif row['make'] == 'Tesla' and row['model'].startswith('Model Y'):
            family = 'Tesla Model Y'
        elif row['make'] == 'Ford' and row['model'].startswith('Mustang Mach-E'):
            family = 'Ford Mustang Mach-E'
        if not family or row['fuelType1'] != 'Electricity':
            continue
        rows.append(dict(epa_id=int(row['id']), family=family, year=int(row['year']),
                         configuration=row['model'], drive=row['drive'],
                         epa_range_miles=float(row['range']),
                         epa_combined_kwh_per_100_miles=float(row['combE']),
                         source_url='https://www.fueleconomy.gov/feg/Find.do?action=sbs&id='+row['id'],
                         source_created=row['createdOn'], source_modified=row['modifiedOn'],
                         physics=None, retail_trim_mapping=None))
    return sorted(rows, key=lambda r: (r['family'], -r['year'], r['configuration'], r['epa_id']))


if __name__ == '__main__':
    catalog_path = ROOT / 'data/vehicle_catalog.json'
    catalog = json.loads(catalog_path.read_text())
    catalog['vehicles'] = build(sys.argv[1])
    catalog_path.write_text(json.dumps(catalog, indent=2) + '\n')
