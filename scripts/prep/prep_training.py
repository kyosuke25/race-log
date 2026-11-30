#!/usr/bin/env python3
"""Prepare public JSON from local Zepp exports; never copies raw data."""
import argparse
import datetime
import json
from pathlib import Path
from session_schema import prepare

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source', type=Path, default=Path.home() / 'workspace' / 'training-page')
parser.add_argument('--month', default='2026-11', metavar='YYYY-MM')
parser.add_argument('--output', type=Path)
args = parser.parse_args()
try:
    month_start = datetime.date.fromisoformat(f'{args.month}-01')
except ValueError:
    parser.error('--month must be a valid YYYY-MM')
if month_start.isoformat()[:7] != args.month:
    parser.error('--month must be a valid YYYY-MM')

output = args.output or Path(__file__).resolve().parents[2] / 'public' / f'training-{args.month}.json'
race = None
if args.month == '2026-11':
    race = json.loads(Path(__file__).with_name('race_metadata.json').read_text())['meta']
out = prepare(args.source, race, ym=args.month)
if out['month']['race'] is not None:
    history = json.loads((args.source / 'list_workouts_raw.json').read_text())
    tracks = json.loads(history['content'][0]['text'])['items']
    race_track = next(track for track in tracks if str(track['trackid']) == '1794093775')
    out['month']['race'].update({
        'start_time': datetime.datetime.fromtimestamp(
            int(race_track['end_time']) - int(race_track['run_time']),
            datetime.timezone(datetime.timedelta(hours=9)),
        ).strftime('%H:%M'),
        'avg_hr': int(float(race_track['avg_heart_rate'])),
        'max_hr': int(float(race_track['max_heart_rate'])),
    })
output.write_text(json.dumps(out, ensure_ascii=False, indent=1) + '\n')
print(f'Wrote {output}')
