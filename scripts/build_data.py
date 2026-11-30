"""Builds compact JSON files for the World Cup site from three open sources:
- Fjelstul World Cup Database (CC-BY-SA 4.0): men's World Cups 1930-2022
- StatsBomb Open Data: event data for 2018 and 2022 (assists, shots, xG, passes...)
- openfootball worldcup.json (public domain): 2026 results and goalscorers
Usage: python3 -I build_data.py <data_dir> <out_dir>
"""
import csv, json, os, sys, unicodedata, re, collections

DATA, OUT = sys.argv[1], sys.argv[2]
def rows(name):
    return list(csv.DictReader(open(os.path.join(DATA, name + '.csv'), encoding='utf-8')))

def norm(s):
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z ]', '', s).strip()

MEN = lambda r: "Men's" in r['tournament_name']
yr = lambda tid: int(tid.split('-')[1])

# ---------- teams ----------
teams = {}
for r in rows('teams'):
    if r['mens_team'] == '1':
        teams[r['team_id']] = {'id': r['team_id'], 'name': r['team_name'], 'code': r['team_code'],
                               'conf': r['confederation_code'], 'years': {}}
name2tid = {t['name']: k for k, t in teams.items()}

# ---------- tournaments ----------
tourn = {}
for r in rows('tournaments'):
    if not MEN(r): continue
    y = int(r['year'])
    tourn[y] = {'year': y, 'host': r['host_country'], 'winner': r['winner'], 'start': r['start_date'],
                'end': r['end_date'], 'teams': int(r['count_teams']), 'source': 'fjelstul'}

# ---------- matches ----------
STAGE = {'group stage': 'Group stage', 'second group stage': 'Second group stage', 'final round': 'Final round',
         'round of 16': 'Round of 16', 'quarter-finals': 'Quarter-finals', 'quarter-final': 'Quarter-finals',
         'semi-finals': 'Semi-finals', 'third-place match': 'Third-place match', 'final': 'Final'}
matches = collections.defaultdict(list)
for r in rows('matches'):
    if not MEN(r): continue
    y = yr(r['tournament_id'])
    m = {'id': r['match_id'], 'date': r['match_date'], 'stage': STAGE.get(r['stage_name'], r['stage_name'].capitalize()),
         'group': r['group_name'] if r['group_stage'] == '1' else '', 'city': r['city_name'],
         'h': r['home_team_id'], 'a': r['away_team_id'],
         'hs': int(r['home_team_score']), 'as': int(r['away_team_score']), 'et': r['extra_time'] == '1'}
    if r['penalty_shootout'] == '1':
        m['pen'] = [int(r['home_team_score_penalties']), int(r['away_team_score_penalties'])]
    if r['replay'] == '1': m['replay'] = True
    matches[y].append(m)

perf_label = {'group stage': 'Group stage', 'second group stage': 'Second group stage', 'round of 16': 'Round of 16',
              'quarter-finals': 'Quarter-finals', 'quarter-final': 'Quarter-finals', 'semi-finals': 'Fourth place',
              'third-place match': '', 'final': '', 'final round': 'Final round'}
perf = {}
for r in rows('qualified_teams'):
    if MEN(r): perf[(yr(r['tournament_id']), r['team_id'])] = r['performance']

# ---------- players / goals / appearances / cards (Fjelstul) ----------
players = {}
def player(pid, name):
    if pid not in players:
        players[pid] = {'id': pid, 'name': name, 'pos': '', 'years': {}}
    return players[pid]
def pyear(pid, name, y, team):
    p = player(pid, name)
    return p['years'].setdefault(str(y), {'team': team, 'apps': 0, 'starts': 0, 'goals': 0, 'pens': 0, 'og': 0, 'yc': 0, 'rc': 0})

def fullname(r):
    g, f = r['given_name'], r['family_name']
    return f if g in ('', 'not applicable') else f'{g} {f}'

POS = {}
for r in rows('players'):
    if r['female'] == '1': continue
    POS[r['player_id']] = 'GK' if r['goal_keeper'] == '1' else 'DF' if r['defender'] == '1' else 'MF' if r['midfielder'] == '1' else 'FW' if r['forward'] == '1' else ''

squad_by_num = {}   # (year, team_id, shirt) -> player_id
team_players = collections.defaultdict(dict)  # team_id -> norm(name) -> pid
for r in rows('squads'):
    if not MEN(r): continue
    y = yr(r['tournament_id'])
    squad_by_num[(y, r['team_id'], int(r['shirt_number']))] = r['player_id']
    team_players[r['team_id']][norm(fullname(r))] = r['player_id']
    team_players[r['team_id']].setdefault(norm(r['family_name']), r['player_id'])
    player(r['player_id'], fullname(r))

for r in rows('player_appearances'):
    if not MEN(r): continue
    py = pyear(r['player_id'], fullname(r), yr(r['tournament_id']), r['team_id'])
    py['apps'] += 1; py['starts'] += int(r['starter'] == '1')

goals = collections.defaultdict(list)
for r in rows('goals'):
    if not MEN(r): continue
    y = yr(r['tournament_id'])
    og = r['own_goal'] == '1'
    py = pyear(r['player_id'], fullname(r), y, r['player_team_id'])
    if og: py['og'] += 1
    else:
        py['goals'] += 1; py['pens'] += int(r['penalty'] == '1')
    goals[r['match_id']].append({'p': r['player_id'], 't': r['team_id'], 'min': r['minute_label'],
                                 **({'og': 1} if og else {}), **({'pen': 1} if r['penalty'] == '1' else {})})

for r in rows('bookings'):
    if not MEN(r): continue
    py = pyear(r['player_id'], fullname(r), yr(r['tournament_id']), r['team_id'])
    py['yc'] += int(r['yellow_card'] == '1') + int(r['second_yellow_card'] == '1')
    py['rc'] += int(r['sending_off'] == '1')

awards = collections.defaultdict(list)
for r in rows('award_winners'):
    if not MEN(r): continue
    awards[yr(r['tournament_id'])].append({'award': r['award_name'], 'p': r['player_id'], 'name': fullname(r), 't': r['team_id']})

# ---------- 2026 from openfootball ----------
OF_MAP = {'USA': 'United States', 'Bosnia & Herzegovina': 'Bosnia and Herzegovina'}
NEW_TEAMS = {'Cape Verde': ('CPV', 'CAF'), 'Curaçao': ('CUW', 'CONCACAF'), 'Jordan': ('JOR', 'AFC'),
             'Uzbekistan': ('UZB', 'AFC'), 'DR Congo': ('COD', 'CAF')}
def tid_for(name):
    name = OF_MAP.get(name, name)
    if name in name2tid: return name2tid[name]
    code, conf = NEW_TEAMS[name]
    tid = 'T-N' + code
    teams[tid] = {'id': tid, 'name': name, 'code': code, 'conf': conf, 'years': {}}
    name2tid[name] = tid
    return tid

of = json.load(open(os.path.join(DATA, 'of2026.json'), encoding='utf-8'))
OF_STAGE = {'Round of 32': 'Round of 32', 'Round of 16': 'Round of 16', 'Quarter-final': 'Quarter-finals',
            'Semi-final': 'Semi-finals', 'Match for third place': 'Third-place match', 'Final': 'Final'}
unmatched = 0
for i, x in enumerate(of['matches'], 1):
    h, a = tid_for(x['team1']), tid_for(x['team2'])
    sc = x['score']; fin = sc.get('et', sc['ft'])
    mid = f'M-2026-{i:03d}'
    m = {'id': mid, 'date': x['date'], 'stage': OF_STAGE.get(x['round'], 'Group stage'),
         'group': x.get('group', ''), 'city': x.get('ground', ''), 'h': h, 'a': a,
         'hs': fin[0], 'as': fin[1], 'et': 'et' in sc}
    if 'p' in sc: m['pen'] = sc['p']
    matches[2026].append(m)
    for side, team, opp in (('goals1', h, a), ('goals2', a, h)):
        for g in x.get(side, []):
            og = bool(g.get('owngoal'))
            ptm = opp if og else team   # the scorer's own team
            pid = team_players[ptm].get(norm(g['name']))
            if not pid:
                unmatched += 1
                pid = 'P-N' + re.sub(r'[^a-z]', '', norm(g['name']))
                team_players[ptm][norm(g['name'])] = pid
            py = pyear(pid, g['name'], 2026, ptm)
            if og: py['og'] += 1
            else: py['goals'] += 1; py['pens'] += int(bool(g.get('penalty')))
            goals[mid].append({'p': pid, 't': team, 'min': g['minute'] + "'", **({'og': 1} if og else {}),
                               **({'pen': 1} if g.get('penalty') else {})})
fin = [m for m in matches[2026] if m['stage'] == 'Final'][0]
def winner_of(m):
    if m['hs'] != m['as']: return (m['h'], m['a']) if m['hs'] > m['as'] else (m['a'], m['h'])
    return (m['h'], m['a']) if m['pen'][0] > m['pen'][1] else (m['a'], m['h'])
w26, r26 = winner_of(fin)
tourn[2026] = {'year': 2026, 'host': 'Canada, Mexico, United States', 'winner': teams[w26]['name'],
               'start': matches[2026][0]['date'], 'end': fin['date'], 'teams': 48, 'source': 'openfootball'}
print('2026 goals with scorer not matched to an earlier squad:', unmatched)

# ---------- StatsBomb: detailed stats 2018 & 2022 ----------
def mmss(s):
    a, b = s.split(':'); return int(a) + int(b) / 60
sbdir = os.path.join(DATA, 'sb')
sb_missing = 0
for season, year in ((3, 2018), (106, 2022)):
    for mt in json.load(open(os.path.join(sbdir, f'm_{season}.json'), encoding='utf-8')):
        mid = mt['match_id']
        ev = json.load(open(os.path.join(sbdir, f'ev_{mid}.json'), encoding='utf-8'))
        lu = json.load(open(os.path.join(sbdir, f'lu_{mid}.json'), encoding='utf-8'))
        # end time of each period, in match minutes
        pend = collections.defaultdict(float)
        for e in ev:
            if e['period'] <= 4: pend[e['period']] = max(pend[e['period']], e['minute'] + e['second'] / 60)
        match_end = max(pend.values())
        sbmap = {}
        for team in lu:
            tid = name2tid[team['team_name']]
            for pl in team['lineup']:
                pid = squad_by_num.get((year, tid, pl['jersey_number']))
                if not pid: sb_missing += 1; continue
                sbmap[pl['player_id']] = (pid, tid)
                mins = 0.0
                for pos in pl['positions']:
                    if pos['from_period'] > 4: continue
                    start = mmss(pos['from'])
                    end = mmss(pos['to']) if pos['to'] else match_end
                    mins += max(0, end - start)
                if mins:
                    d = players[pid]['years'][str(year)].setdefault('sb', collections.Counter())
                    d['min'] += mins
        for e in ev:
            if e['period'] > 4 or 'player' not in e or e['player']['id'] not in sbmap: continue
            pid, tid = sbmap[e['player']['id']]
            d = players[pid]['years'][str(year)].setdefault('sb', collections.Counter())
            t = e['type']['name']
            if t == 'Shot':
                d['shots'] += 1; d['xg'] += e['shot'].get('statsbomb_xg', 0)
                if e['shot']['outcome']['name'] in ('Goal', 'Saved', 'Saved To Post'): d['sot'] += 1
            elif t == 'Pass':
                p = e['pass']
                if p.get('type', {}).get('name') in ('Throw-in',): continue
                d['passes'] += 1
                if 'outcome' not in p: d['pass_ok'] += 1
                if p.get('goal_assist'): d['ast'] += 1; d['kp'] += 1
                elif p.get('shot_assist'): d['kp'] += 1
                if p.get('cross'): d['crosses'] += 1
            elif t == 'Dribble':
                d['drb'] += 1
                if e['dribble']['outcome']['name'] == 'Complete': d['drb_ok'] += 1
            elif t == 'Duel' and e['duel']['type']['name'] == 'Tackle':
                d['tkl'] += 1
            elif t == 'Interception':
                d['int'] += 1
            elif t == 'Ball Recovery':
                d['rec'] += 1
            elif t == 'Goal Keeper' and e['goalkeeper']['type']['name'] in ('Shot Saved', 'Penalty Saved', 'Shot Saved To Post', 'Shot Saved Off Target'):
                d['saves'] += 1
print('StatsBomb players not matched by shirt number:', sb_missing)

# ---------- team-by-tournament records (shootouts count as draws, FIFA convention) ----------
ROUND_ORDER = ['Group stage', 'Second group stage', 'Final round', 'Round of 32', 'Round of 16', 'Quarter-finals',
               'Semi-finals', 'Third-place match', 'Final']
for y, ms in matches.items():
    reach = {}
    for m in ms:
        for side, opp, gf, ga, pf in (('h', 'a', m['hs'], m['as'], 0), ('a', 'h', m['as'], m['hs'], 1)):
            t = teams[m[side]]['years'].setdefault(str(y), {'p': 0, 'w': 0, 'd': 0, 'l': 0, 'gf': 0, 'ga': 0})
            t['p'] += 1; t['gf'] += gf; t['ga'] += ga
            t['w' if gf > ga else 'l' if gf < ga else 'd'] += 1
            r = ROUND_ORDER.index(m['stage'])
            if r > reach.get(m[side], (-1,))[0]: reach[m[side]] = (r, m)
    # final placing
    fm = [m for m in ms if m['stage'] == 'Final']
    tp = [m for m in ms if m['stage'] == 'Third-place match']
    place = {}
    if fm:
        w, r = winner_of(fm[0]); place[w] = 'Champions'; place[r] = 'Runners-up'
    elif y == 1950:
        place[name2tid['Uruguay']] = 'Champions'; place[name2tid['Brazil']] = 'Runners-up'
        place[name2tid['Sweden']] = 'Third place'; place[name2tid['Spain']] = 'Fourth place'
    if tp:
        w, r = winner_of(tp[0]); place[w] = 'Third place'; place[r] = 'Fourth place'
    elif y == 1930:
        for t in ('United States', 'Yugoslavia'): place[name2tid[t]] = 'Semi-finals'
    for tid, (ri, m) in reach.items():
        lab = place.get(tid) or ROUND_ORDER[ri]
        teams[tid]['years'][str(y)]['res'] = lab
    tourn[y]['champion'] = next((k for k, v in place.items() if v == 'Champions'), None)
    tourn[y]['runner_up'] = next((k for k, v in place.items() if v == 'Runners-up'), None)
    tourn[y]['third'] = next((k for k, v in place.items() if v == 'Third place'), None)
    tourn[y]['matches'] = len(ms)
    tourn[y]['goals'] = sum(m['hs'] + m['as'] for m in ms)
    tourn[y]['teams'] = len(reach)

# top scorers per tournament
for y in tourn:
    sc = [(p['years'][str(y)]['goals'], p['id']) for p in players.values() if str(y) in p['years']]
    best = max(g for g, _ in sc)
    tourn[y]['top'] = {'goals': best, 'players': [pid for g, pid in sc if g == best]}
    tourn[y]['awards'] = awards.get(y, [])

# ---------- write ----------
for p in players.values():
    p['pos'] = POS.get(p['id'], '')
    for d in p['years'].values():
        if 'sb' in d:
            d['sb'] = {k: (round(v, 2) if isinstance(v, float) else v) for k, v in d['sb'].items()}
            d['sb']['min'] = round(d['sb'].get('min', 0))
# keep only players who appeared, scored or were booked
plist = [p for p in players.values() if any(d['apps'] or d['goals'] or d['og'] or d['yc'] or d['rc'] for d in p['years'].values())]
for y in matches:
    for m in matches[y]:
        if m['id'] in goals: m['g'] = goals[m['id']]

os.makedirs(OUT, exist_ok=True)
def dump(name, obj):
    with open(os.path.join(OUT, name), 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
dump('tournaments.json', sorted(tourn.values(), key=lambda t: t['year']))
dump('teams.json', teams)
dump('matches.json', {str(k): v for k, v in sorted(matches.items())})
dump('players.json', plist)
print('tournaments', len(tourn), 'teams', len(teams), 'players', len(plist))
