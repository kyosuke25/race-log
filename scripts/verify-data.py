#!/usr/bin/env python3
"""Offline regression checks for public session schema and published headlines."""
import argparse
import json
import math
import re
from pathlib import Path

root = Path(__file__).resolve().parents[1]
training_charts_js = (root / 'public/training-charts.js').read_text()
assert not re.search(r'training-\d{4}-\d{2}\.json', training_charts_js), 'Chart data must follow the page month'
race = json.loads((root / 'public/data.json').read_text())
training = json.loads((root / 'public/training-2026-11.json').read_text())
december = json.loads((root / 'public/training-2026-12.json').read_text())
training_sessions = [*training['sessions'], *december['sessions']]
sessions = [race['session'], *training_sessions]

def duration(seconds):
    return f'{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}'

def pace_text(seconds):
    return f'{seconds // 60}:{seconds % 60:02d}'

def html_esc(value):
    return (str(value).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
            .replace('"', '&quot;').replace("'", '&#39;'))

def comment_items(items):
    return ''.join(f'<li>{html_esc(item)}</li>' for item in items)

comments = json.loads((root / 'public/comments.json').read_text())['comments']
training_slugs = [s['slug'] for s in training_sessions]
assert list(comments) == training_slugs, (list(comments), training_slugs)
for session in training_sessions:
    comment = comments[session['slug']]
    assert list(comment) == ['menu', 'purpose', 'recap', 'good', 'next'], (session['slug'], list(comment))
    for key in ('menu', 'purpose', 'recap'):
        assert isinstance(comment[key], str) and comment[key], (session['slug'], key)
    for key in ('good', 'next'):
        assert (isinstance(comment[key], list) and comment[key]
                and all(isinstance(item, str) and item for item in comment[key])), (session['slug'], key)
    page = (root / 'public' / 'training' / f'{session["slug"]}.html').read_text()
    expected = (
        '<section class="manager-comments"><h2>マネージャーのコメント</h2>'
        f'<h3>Menu</h3><p class="comment-menu">{html_esc(comment["menu"])}</p>'
        f'<h3>Purpose</h3><p class="comment-purpose">{html_esc(comment["purpose"])}</p>'
        f'<h3>Recap</h3><p class="comment-recap">{html_esc(comment["recap"])}</p>'
        f'<h3>Good</h3><div class="comment-good"><ul>{comment_items(comment["good"])}</ul></div>'
        f'<h3>Next</h3><div class="comment-next"><ul>{comment_items(comment["next"])}</ul></div></section>'
    )
    assert expected in page, session['slug']
    assert 'comment-summary' not in page and 'comment-improve' not in page, session['slug']
    assert '<h3>総評</h3>' not in page and '<h3>良かった点</h3>' not in page and '<h3>改善点</h3>' not in page, session['slug']

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--race-source', type=Path, default=Path.home() / 'workspace/fukuoka-page')
parser.add_argument('--training-source', type=Path, default=Path.home() / 'workspace/training-page')
args = parser.parse_args()
histories = {}
for kind, source in [('race', args.race_source), ('training', args.training_source)]:
    raw = json.loads((source / 'list_workouts_raw.json').read_text())
    histories[kind] = {str(it['trackid']): it for it in json.loads(raw['content'][0]['text'])['items']}
summary_fields = {
    'vo2max': ('VO2_max', 1), 'aerobic_te': ('te', 10),
    'anaerobic_te': ('anaerobic_te', 10), 'exercise_load': ('exercise_load', 1),
    'total_steps': ('total_step', 1), 'max_power_w': ('max_power', 1),
    'max_vo_mm': ('maxVo', 1), 'min_gct_ms': ('minGct', 1),
    'equiv_pace_s_km': ('avgEquivPace', 1), 'best_equiv_pace_s_km': ('bestEquivPace', 1),
    'equiv_distance_m': ('equivDistance', 100), 'rpe': ('rpe', 1),
}
for session in sessions:
    item = histories[session['kind']][str(session['track_id'])]
    expected = {}
    for name, (source, divisor) in summary_fields.items():
        raw = item.get(source)
        if raw is not None and raw != '' and float(raw) > 0:
            expected[name] = round(float(raw) / divisor) if name == 'equiv_distance_m' else float(raw) / divisor
    raw = item.get('heart_range')
    if raw and raw not in ('0', '-1', '-274'):
        zones = []
        for pair in raw.split(';'):
            if pair.strip():
                seconds, under = map(int, pair.split(','))
                if seconds >= 0 and under > 0:
                    zones.append({'under_bpm': under, 'seconds': seconds})
        if any(z['seconds'] > 0 for z in zones):
            expected['hr_zones'] = zones
    raw = item.get('weatherInfo')
    if raw and raw.strip() not in ('0', '-1', '-274'):
        expected['weather_info_raw'] = raw
    for key in [*summary_fields, 'hr_zones', 'weather_info_raw']:
        actual = session['aggregates']
        assert (key in actual) == (key in expected), (session['slug'], key, 'presence')
        if key in expected:
            assert actual[key] == expected[key], (session['slug'], key, actual[key], expected[key])
required = set('track_id slug date weekday start_time kind distance_m time_basis elapsed_s avg_hr max_hr calories ascent_m descent_m city shoe shoe_total_km shoe_target_km splits series elevation aggregates'.split())
metrics = set('avg_pace_s_km pace_first_half_s_km pace_second_half_s_km hr_first_half hr_second_half hr_drift_pct cadence_avg cadence_first_half cadence_second_half gct_avg_ms power_avg_w vo_avg_mm vr_avg_pct stride_avg_m fastest_km slowest_km first_km_s last_km_s'.split())
for s in sessions:
    assert required <= s.keys(), s['slug']
    assert metrics <= s['aggregates'].keys(), s['slug']
    assert set(s['series']) == set('pace hr cadence power gct vo vr stride speed'.split())
    for key, points in s['series'].items():
        assert points and any(v is not None for _, v in points), (s['slug'], key)
        assert all(x == 50 + i * 100 for i, (x, _) in enumerate(points))
    assert [sp['km'] for sp in s['splits']] == list(range(1,len(s['splits'])+1))
    assert all({'km','sec','hr'} <= sp.keys() for sp in s['splits'])
    last_split_m = s['splits'][-1].get('partial_m', 1000)
    assert 0 < last_split_m <= 1000
    split_distance_m = (len(s['splits']) - 1) * 1000 + last_split_m
    # Splits and elevation share a distance axis. Allow for rounding to meters
    # in splits and hundredths of a kilometer in the race elevation profile.
    assert s['elevation'] and max(x for x, _ in s['elevation']) <= split_distance_m / 1000 + .006, s['slug']
    assert s['kind'] in ('race', 'training')
    split_seconds = sum(sp['sec'] for sp in s['splits'])
    if s['kind'] == 'training':
        history = histories['training'][str(s['track_id'])]
        assert s['time_basis'] == 'moving', s['slug']
        assert s['moving_s'] == int(history['run_time']), s['slug']
        assert s['elapsed_s'] == round(int(history['totalTimeWithMillis']) / 1000), s['slug']
        assert s['elapsed_s'] >= s['moving_s'] > 0, s['slug']
        assert abs(split_seconds - int(history['exerciseTimeWithMillis']) / 1000) <= 5, (s['slug'], split_seconds)
        assert abs(split_seconds - s['moving_s']) <= 5, (s['slug'], split_seconds)
        assert abs(split_distance_m - s['distance_m']) <= 1, s['slug']
        assert s['aggregates']['avg_pace_s_km'] == math.floor(s['moving_s'] * 1000 / s['distance_m'] + .5), s['slug']
    else:
        history = histories['race'][str(s['track_id'])]
        assert s['time_basis'] == 'elapsed' and 'moving_s' not in s, s['slug']
        assert duration(s['elapsed_s']) == s['race']['net'], s['slug']
        assert abs(split_seconds - int(history['totalTimeWithMillis']) / 1000) <= 5, s['slug']
        assert s['aggregates']['avg_pace_s_km'] == round(s['elapsed_s'] / s['race']['course_km'])

def private_keys(value):
    if isinstance(value, dict):
        for k,v in value.items():
            assert not any(word in k.lower() for word in ('latitude', 'longitude', 'timestamp', 'location')), k
            private_keys(v)
    elif isinstance(value,list):
        for v in value: private_keys(v)
private_keys(race)
private_keys(training)
private_keys(december)
r = race['session']
assert (r['distance_m'],r['elapsed_s'],r['avg_hr'],r['max_hr'],r['shoe_total_km'],r['shoe_target_km']) == (42457,14268,151,170,79.6,700)
assert len(r['aggregates']['hr_zones']) == 6
assert abs(sum(z['seconds'] for z in r['aggregates']['hr_zones']) - r['elapsed_s']) <= 5
assert r['race']['net'] == '3:57:48'
assert (r['ascent_m'],r['descent_m']) == (177,155)
assert len(r['splits']) == 43
assert (r['splits'][0]['sec'],r['splits'][41]['sec']) == (377,314)
expected = [
    (6794, 2785, 28.2),
    (4471, 1734, 32.6),
    (4479, 1800, 37.1),
    (4185, 1644, 77.2),
    (11723, 4598, 111.2),
    (5043, 2100, 82.2),
    (5132, 2028, 87.4),
    (11006, 4613, 37.5),
    (5049, 2107, 116.3),
    (10400, 3697, 18.5),
    (13522, 7980, None),
    (4266, 1724, 91.6),
    (5193, 2162, 121.5),
    (11003, 4500, 48.5),
    (5128, 2183, 96.8),
    (11074, 3915, 29.5),
    (4128, 1819, 100.9),
    (28027, 11267, 57.6),
    (4108, 1737, 125.6),
]
assert [(s['distance_m'],s['moving_s'],s['shoe_total_km']) for s in training['sessions']] == expected
assert training['month']['through'] == '2026-11-30'
assert training['month']['training_km'] == 154.73
assert training['month']['training_time_s'] == sum(s['moving_s'] for s in training['sessions']) == 64393
assert training['month']['total_km_with_race'] == 197.19
assert training['month']['race']['shoe_total_km'] == r['shoe_total_km']
assert training['month']['race']['elapsed_s'] == r['elapsed_s']
assert training['month']['race']['pace_s_km'] == r['aggregates']['avg_pace_s_km']
nov27, nov28, nov29, nov30 = training['sessions'][-4:]
assert [sp['sec'] for sp in nov28['splits'][:4]] == [442, 444, 447, 434]
assert [nov27['splits'][i]['sec'] for i in (2, 9)] == [332, 340]
assert (nov29['avg_hr'], nov29['max_hr'], nov29['shoe']) == (132, 163, 'Nike Pegasus Plus 2')
month_html = (root / 'public/training/2026-11.html').read_text()
assert '<th scope="col">ムービングタイム／公式ネット</th>' in month_html
assert '<dt>練習の累計ムービングタイム</dt><dd>17:53:13</dd>' in month_html
assert '<td>3:57:48</td><td>5:38 /km</td>' in month_html
assert nov29['track_id'] == '1795912879'
assert (nov30['track_id'], nov30['start_time']) == ('1795991504', '07:31')
assert [(s['slug'], s['start_time']) for s in training['sessions'][-8:]] == [
    ('2026-11-23-pm', '15:47'),
    ('2026-11-24-am', '07:24'),
    ('2026-11-25-am', '07:26'),
    ('2026-11-26-am', '07:52'),
    ('2026-11-27-am', '07:32'),
    ('2026-11-28-night', '17:11'),
    ('2026-11-29-am', '09:41'),
    ('2026-11-30-am', '07:31'),
]
assert training['month']['training_sessions'] == 19
assert training['gear']
expected_december = [(4012, 1665, 104.9), (4046, 1669, 129.6), (8822, 3379, 66.4), (4004, 1718, 108.9), (15239, 6332, 124.1), (4158, 1807, 128.3), (4175, 1740, 133.8), (7429, 2815, 73.8), (4213, 1806, 132.5), (4215, 1792, 138.0), (2009, 918, 75.8), (42795, 17901, 118.6), (3241, 1418, 135.7), (4014, 1801, 139.8)]
assert [(s['distance_m'], s['moving_s'], s['shoe_total_km']) for s in december['sessions']] == expected_december
dec1, dec2, dec3, dec4, dec5, dec7, dec8, dec9, dec10, dec11, dec12, dec13, dec15, dec16 = december['sessions']
assert (dec1['distance_m'], dec1['moving_s'], dec1['shoe_total_km']) == (4012, 1665, 104.9)
assert (dec1['slug'], dec1['track_id'], dec1['start_time']) == ('2026-12-01-am', '1796078085', '07:34')
assert (dec1['elapsed_s'], dec1['avg_hr'], dec1['max_hr']) == (1763, 120, 133)
assert (dec1['shoe'], dec1['shoe_target_km']) == ('NB 1080v15', 800)
assert dec1['splits'] == [
    {'km': 1, 'sec': 425, 'hr': 116.7},
    {'km': 2, 'sec': 411, 'hr': 121.8},
    {'km': 3, 'sec': 411, 'hr': 122.1},
    {'km': 4, 'sec': 414, 'hr': 121.6},
    {'km': 5, 'sec': 5, 'partial_m': 12, 'pace_s_km': 392, 'hr': 123.0},
]
assert (dec2['slug'], dec2['track_id'], dec2['start_time']) == ('2026-12-02-am', '1796164137', '07:28')
assert (dec2['distance_m'], dec2['moving_s'], dec2['shoe_total_km']) == (4046, 1669, 129.6)
assert (dec2['elapsed_s'], dec2['avg_hr'], dec2['max_hr']) == (1806, 116, 129)
assert (dec2['shoe'], dec2['shoe_target_km']) == ('adidas Hyperboost', 700)
assert dec2['splits'] == [
    {'km': 1, 'sec': 417, 'hr': 107.3},
    {'km': 2, 'sec': 402, 'hr': 118.7},
    {'km': 3, 'sec': 415, 'hr': 120.0},
    {'km': 4, 'sec': 417, 'hr': 118.6},
    {'km': 5, 'sec': 20, 'partial_m': 47, 'pace_s_km': 422, 'hr': 121.7},
]
assert (dec3['slug'], dec3['track_id'], dec3['start_time']) == ('2026-12-03-am', '1796250802', '07:33')
assert (dec3['distance_m'], dec3['moving_s'], dec3['shoe_total_km']) == (8822, 3379, 66.4)
assert (dec3['elapsed_s'], dec3['avg_hr'], dec3['max_hr']) == (3491, 133, 159)
assert (dec3['shoe'], dec3['shoe_target_km']) == ('Nike Pegasus Plus 2', 700)
assert dec3['time_basis'] == 'moving'
assert dec3['aggregates']['avg_pace_s_km'] == 383
assert dec3['splits'] == [
    {'km': 1, 'sec': 418, 'hr': 109.4},
    {'km': 2, 'sec': 385, 'hr': 127.2},
    {'km': 3, 'sec': 368, 'hr': 136.0},
    {'km': 4, 'sec': 371, 'hr': 137.0},
    {'km': 5, 'sec': 368, 'hr': 143.3},
    {'km': 6, 'sec': 372, 'hr': 138.9},
    {'km': 7, 'sec': 367, 'hr': 148.2},
    {'km': 8, 'sec': 392, 'hr': 133.9},
    {'km': 9, 'sec': 339, 'partial_m': 823, 'pace_s_km': 412, 'hr': 131.9},
]
assert (dec4['slug'], dec4['track_id'], dec4['start_time']) == ('2026-12-04-am', '1796336555', '07:22')
assert (dec4['distance_m'], dec4['moving_s'], dec4['shoe_total_km']) == (4004, 1718, 108.9)
assert (dec4['elapsed_s'], dec4['avg_hr'], dec4['max_hr']) == (1729, 115, 130)
assert (dec4['shoe'], dec4['shoe_target_km']) == ('NB 1080v15', 800)
assert dec4['time_basis'] == 'moving'
assert dec4['aggregates']['avg_pace_s_km'] == 429
assert dec4['splits'][:4] == [
    {'km': 1, 'sec': 431, 'hr': 111.6},
    {'km': 2, 'sec': 417, 'hr': 116.3},
    {'km': 3, 'sec': 435, 'hr': 117.6},
    {'km': 4, 'sec': 434, 'hr': 116.9},
]
assert (dec5['slug'], dec5['track_id'], dec5['start_time']) == ('2026-12-05-pm', '1796450514', '15:01')
assert (dec5['distance_m'], dec5['moving_s'], dec5['shoe_total_km']) == (15239, 6332, 124.1)
assert (dec5['elapsed_s'], dec5['avg_hr'], dec5['max_hr']) == (6333, 132, 156)
assert (dec5['shoe'], dec5['shoe_target_km']) == ('NB 1080v15', 800)
assert dec5['time_basis'] == 'moving'
assert dec5['aggregates']['avg_pace_s_km'] == 416
assert [(split['sec'], split['hr']) for split in dec5['splits'][:15]] == [
    (413, 125.8), (392, 139.6), (390, 133.7), (413, 135.0), (417, 135.7),
    (421, 134.1), (423, 134.4), (427, 131.7), (426, 132.5), (422, 129.6),
    (425, 129.9), (425, 131.1), (419, 133.0), (406, 133.4), (417, 133.5),
]
assert (dec7['slug'], dec7['track_id'], dec7['start_time']) == ('2026-12-07-am', '1796595708', '07:21')
assert (dec7['distance_m'], dec7['moving_s'], dec7['shoe_total_km']) == (4158, 1807, 128.3)
assert (dec7['elapsed_s'], dec7['avg_hr'], dec7['max_hr']) == (1963, 114, 125)
assert (dec7['shoe'], dec7['shoe_target_km']) == ('NB 1080v15', 800)
assert dec7['time_basis'] == 'moving'
assert dec7['aggregates']['avg_pace_s_km'] == 435
assert dec7['splits'][:4] == [
    {'km': 1, 'sec': 443, 'hr': 106.1},
    {'km': 2, 'sec': 427, 'hr': 118.1},
    {'km': 3, 'sec': 437, 'hr': 118.1},
    {'km': 4, 'sec': 433, 'hr': 116.2},
]
assert (dec8['slug'], dec8['track_id'], dec8['start_time']) == ('2026-12-08-am', '1796682044', '07:20')
assert (dec8['distance_m'], dec8['moving_s'], dec8['shoe_total_km']) == (4175, 1740, 133.8)
assert (dec8['elapsed_s'], dec8['avg_hr'], dec8['max_hr']) == (1859, 116, 128)
assert (dec8['shoe'], dec8['shoe_target_km']) == ('adidas Hyperboost', 700)
assert dec8['time_basis'] == 'moving'
assert dec8['aggregates']['avg_pace_s_km'] == 417
assert dec8['splits'][:4] == [
    {'km': 1, 'sec': 422, 'hr': 111.5},
    {'km': 2, 'sec': 413, 'hr': 119.3},
    {'km': 3, 'sec': 426, 'hr': 118.2},
    {'km': 4, 'sec': 416, 'hr': 116.7},
]
assert (dec9['slug'], dec9['track_id'], dec9['start_time']) == ('2026-12-09-am', '1796768952', '07:29')
assert (dec9['distance_m'], dec9['moving_s'], dec9['shoe_total_km']) == (7429, 2815, 73.8)
assert (dec9['elapsed_s'], dec9['avg_hr'], dec9['max_hr']) == (2947, 129, 156)
assert (dec9['shoe'], dec9['shoe_target_km']) == ('Nike Pegasus Plus 2', 700)
assert dec9['time_basis'] == 'moving'
assert dec9['aggregates']['avg_pace_s_km'] == 379
assert dec9['splits'][:7] == [
    {'km': 1, 'sec': 432, 'hr': 111.2},
    {'km': 2, 'sec': 411, 'hr': 120.0},
    {'km': 3, 'sec': 344, 'hr': 135.1},
    {'km': 4, 'sec': 345, 'hr': 139.5},
    {'km': 5, 'sec': 340, 'hr': 143.8},
    {'km': 6, 'sec': 363, 'hr': 143.2},
    {'km': 7, 'sec': 401, 'hr': 126.3},
]
assert (dec10['slug'], dec10['track_id'], dec10['start_time']) == ('2026-12-10-am', '1796855701', '07:35')
assert (dec10['distance_m'], dec10['moving_s'], dec10['elapsed_s'], dec10['shoe_total_km']) == (4213, 1806, 1960, 132.5)
assert (dec10['shoe'], dec10['shoe_target_km'], dec10['time_basis']) == ('NB 1080v15', 800, 'moving')
assert dec10['splits'][:4] == [{'km': 1, 'sec': 429, 'hr': 106.5}, {'km': 2, 'sec': 419, 'hr': 114.8}, {'km': 3, 'sec': 432, 'hr': 114.1}, {'km': 4, 'sec': 436, 'hr': 113.7}]
assert (dec11['slug'], dec11['track_id'], dec11['start_time']) == ('2026-12-11-am', '1796942749', '07:45')
assert (dec11['distance_m'], dec11['moving_s'], dec11['elapsed_s'], dec11['shoe'], dec11['shoe_total_km'], dec11['shoe_target_km']) == (4215, 1792, 1844, 'adidas Hyperboost', 138.0, 700)
assert [s['sec'] for s in dec11['splits'][:4]] == [439, 431, 442, 388]
assert (dec12['slug'], dec12['track_id'], dec12['start_time']) == ('2026-12-12-pm', '1797059659', '16:14')
assert (dec12['distance_m'], dec12['moving_s'], dec12['elapsed_s'], dec12['shoe'], dec12['shoe_total_km'], dec12['shoe_target_km'], dec12['time_basis']) == (2009, 918, 942, 'Nike Pegasus Plus 2', 75.8, 700, 'moving')
assert [s['sec'] for s in dec12['splits'][:2]] == [463, 453]
assert (dec13['slug'], dec13['track_id'], dec13['start_time']) == ('2026-12-13-am', '1797120481', '09:08')
assert (dec13['distance_m'], dec13['moving_s'], dec13['shoe']) == (42795, 17901, 'Nike Pegasus Plus 2')
assert len(dec13['splits']) == 43 and [s['sec'] for s in dec13['splits'][:3]] == [452, 449, 421]
assert (dec15['slug'], dec15['track_id'], dec15['start_time']) == ('2026-12-15-am', '1797287792', '07:36')
assert (dec15['distance_m'], dec15['moving_s'], dec15['elapsed_s'], dec15['shoe']) == (3241, 1418, 1557, 'NB 1080v15')
assert [s['sec'] for s in dec15['splits'][:3]] == [435, 440, 436]
assert (dec16['slug'], dec16['track_id'], dec16['start_time']) == ('2026-12-16-am', '1797373796', '07:29')
assert (dec16['distance_m'], dec16['moving_s'], dec16['elapsed_s'], dec16['shoe']) == (4014, 1801, 1845, 'NB 1080v15')
assert [s['sec'] for s in dec16['splits'][:4]] == [454, 441, 447, 457]
december_month = december['month']
assert (december_month['ym'], december_month['through']) == ('2026-12', '2026-12-16')
assert december_month['training_sessions'] == 14
assert december_month['training_km'] == december_month['total_km_with_race'] == 112.37
assert december_month['training_time_s'] == sum(s['moving_s'] for s in december['sessions']) == 46761
assert december_month['race'] is None
december_html = (root / 'public/training/2026-12.html').read_text()
assert '<th scope="col">ムービングタイム</th>' in december_html
assert '<th scope="col">ムービングタイム／公式ネット</th>' not in december_html
assert '<dt>練習の累計ムービングタイム</dt><dd>12:59:21</dd>' in december_html
month_pages = {training['month']['ym']: month_html, december_month['ym']: december_html}
month_breadcrumb = '<p class="breadcrumb"><a href="/training/">トレーニング一覧</a></p>'
for ym, html in month_pages.items():
    assert f'<main>{month_breadcrumb}<article data-training-month="{ym}">' in html, ym
detail_labels = {
    'vo2max': ('VO2max', ''), 'aerobic_te': ('有酸素TE', ''),
    'anaerobic_te': ('無酸素TE', ''), 'exercise_load': ('運動負荷', ''),
    'total_steps': ('総歩数', ' 歩'), 'max_power_w': ('最大パワー', ' W'),
    'max_vo_mm': ('最大上下動', ' mm'), 'min_gct_ms': ('最小接地時間', ' ms'),
    'equiv_pace_s_km': ('等価ペース', ' /km'),
    'best_equiv_pace_s_km': ('ベスト等価ペース', ' /km'),
    'equiv_distance_m': ('等価距離', ' m'), 'rpe': ('RPE', ''),
}
for s in sessions:
    path = root / 'public' / ('fukuoka-2026.html' if s['kind']=='race' else f'training/{s["slug"]}.html')
    html = path.read_text()
    shoe = s['shoe'] if s['shoe'] is not None else '—'
    assert f'<dt>シューズ</dt><dd>{html_esc(shoe)}</dd>' in html, s['slug']
    assert ('<dt>シューズ累計／目標</dt>' in html) == (s['shoe'] is not None), s['slug']
    a = s['aggregates']
    assert ('<h2 id="details">詳細データ</h2>' in html) == any(k in a for k in detail_labels)
    for key, (label, unit) in detail_labels.items():
        assert (f'<dt>{label}</dt>' in html) == (key in a), (s['slug'], key)
        if key in a:
            value = a[key]
            if key.endswith('pace_s_km'):
                seconds = int(value + .5)
                value = f'{seconds // 60}:{seconds % 60:02d}'
            elif isinstance(value, float) and value.is_integer():
                value = int(value)
            assert f'<dt>{label}</dt><dd>{value}{unit}</dd>' in html, (s['slug'], key)
    zones = a.get('hr_zones', [])
    total = sum(z['seconds'] for z in zones)
    assert ('<h2 id="hr-zones">心拍ゾーン</h2>' in html) == bool(total)
    for z in zones:
        percent = f"{z['seconds'] / total * 100:.1f}"
        assert (f"<dt>上限 {z['under_bpm']} bpm</dt><dd>{z['seconds']} 秒（{percent}%）"
                f'<span class="shoe-bar" aria-hidden="true"><span style="width:{percent}%"></span></span>') in html
    assert 'weather_info_raw' not in html
    if a.get('weather_info_raw'):
        assert a['weather_info_raw'] not in html
    if s['kind'] == 'race':
        assert f'<dt>ネットタイム</dt><dd>{s["race"]["net"]}</dd>' in html
        assert '<dt>VO2max</dt><dd>49</dd>' in html
        assert '<dt>総歩数</dt><dd>41666 歩</dd>' in html
        assert '<dt>上限 153 bpm</dt><dd>9116 秒（' in html
    else:
        time = duration(s['moving_s'])
        pace = pace_text(a['avg_pace_s_km'])
        assert f'<dt>ムービングタイム</dt><dd>{time}</dd>' in html, s['slug']
        assert f'<dt>平均ペース</dt><dd>{pace} /km</dd>' in html, s['slug']
        assert '平均ペースは経過時間基準。' not in html, s['slug']
        page = month_pages[s['date'][:7]]
        row = next(row for row in page.split('</tr>') if f'href="/training/{s["slug"]}"' in row)
        assert f'<td>{time}</td><td>{pace} /km</td>' in row, s['slug']
        for split in s['splits']:
            suffix = f'（端数 {split["partial_m"]} m / {pace_text(split["sec"])}）' if 'partial_m' in split else ''
            split_pace = pace_text(split.get('pace_s_km', split['sec']))
            assert f'{split["km"]} km{suffix}</th><td>{split_pace}</td>' in html, (s['slug'], split['km'])
    assert html.count('<canvas ') == (7 if s['kind']=='race' else 6)
print(f'PASS: {len(sessions)} unified sessions; moving training splits and headlines, official elapsed race and monthly values; 9 sensor series each; history summary values and invalid-value omission; elevation km; partial splits; all aggregates; no coordinate/private keys; generated page shoes and charts; optional detail tiles and HR zones; raw weather omitted; training comment schema and rendering.')
