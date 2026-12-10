"""
generate_tv_ratings.py  --  Portfolio #4: 8TV signature-belt analysis (v2, single channel)
==========================================================================================
ALL VIEWING DATA IS SYNTHETIC. Programme titles are fictional. Every viewing parameter is an
ASSUMPTION written for this project; none comes from Nielsen TAM / Arianna.
The ONLY sourced inputs are the Chinese population figures (DOSM, see POP_CHINESE).

Channel   : 8TV only (no competitor channels, no share figures)
Audience  : Chinese adults 15+ in the TV universe
Period    : 2023-01-01 to 2026-11-30, 5-minute intervals
Reach     : modelled TAM-style (>= 1 minute), per airing, per belt-week and per channel-week

Outputs (star schema, written to ./output next to this script)
  Dim_Date, Dim_Time, Dim_Universe, Dim_RateCard, Dim_Programme
  Fact_Ratings_5min, Fact_Airing, Fact_Channel_Week, Fact_Belt_Week

Needs only: pandas, numpy
"""
import os
import numpy as np
import pandas as pd

# ----------------------------------------------------------------------------
# CONFIG
# ----------------------------------------------------------------------------
SEED = 2026
START_DATE = '2023-01-01'
END_DATE = '2026-11-30'
RATE_INFLATION = 0.03     # ASSUMPTION: ad rate card rises 3% a year
RATE_MULT_8TV = 0.85      # ASSUMPTION: 8TV rate card vs the base daypart rate
TV_USING_SHARE = 0.90     # ASSUMPTION: share of Chinese adults 15+ who use TV (set 1.0 to use the full population)
TSV_DAY_HOURS = 2.0       # ASSUMPTION: hours an average daily 8TV viewer watches that day
WEEKLY_LOYALTY = 0.80     # ASSUMPTION: share of one day's 8TV audience that also watched the day before
OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'output')
os.makedirs(OUT_DIR, exist_ok=True)
rng = np.random.default_rng(SEED)
SLOTS = 288               # 5-minute slots per day

# SOURCED: DOSM OpenDOSM "Population Table: Malaysia" (population_malaysia.csv),
# ethnicity = chinese (Malaysian citizens), sex = both, thousands.
# Order: overall, then 0-4, 5-9, 10-14, 15-19, ... 80-84, 85+
POP_CHINESE = {
    2023: [6866.2, 277.9, 459.9, 540.5, 552.1, 503.2, 476.0, 505.4, 554.3, 562.4, 496.5, 457.5, 414.5, 381.8, 283.1, 191.3, 120.1, 61.1, 28.6],
    2024: [6857.3, 246.0, 440.3, 529.6, 550.5, 514.4, 475.8, 504.2, 535.1, 575.6, 501.3, 465.9, 412.8, 392.4, 301.1, 196.4, 127.3, 61.8, 26.9],
    2025: [6846.6, 216.1, 412.5, 512.3, 561.3, 512.4, 482.3, 485.6, 525.9, 573.3, 516.3, 472.6, 422.9, 398.6, 322.8, 201.9, 138.2, 64.7, 27.0],
    2026: [6829.2, 202.5, 367.4, 503.3, 549.7, 527.0, 484.0, 479.0, 516.9, 569.7, 527.9, 478.1, 429.3, 396.9, 338.3, 219.6, 143.6, 70.3, 25.7],
}
universe_rows = []
for y, v in POP_CHINESE.items():
    ages = v[1:]
    assert abs(sum(ages) - v[0]) < 0.5, f'{y}: age groups do not add up to the published total'
    u15 = round(sum(ages[3:]), 1)
    universe_rows.append(dict(Year=y, Chinese_Total_000=v[0], Chinese_0_14_000=round(sum(ages[:3]), 1),
                              Chinese_15plus_000=u15, TV_Using_Share=TV_USING_SHARE,
                              TV_Universe_000=round(u15 * TV_USING_SHARE, 1),
                              Source='DOSM OpenDOSM population_malaysia (citizens); TV_Using_Share is an assumption'))
dim_universe = pd.DataFrame(universe_rows)
UNIV = {int(r.Year): r.TV_Universe_000 * 1000 for r in dim_universe.itertuples()}   # headcount


def hm(s):
    """'HH:MM' -> slot index (24:00 -> 288)."""
    h, m = s.split(':')
    return (int(h) * 60 + int(m)) // 5


# ----------------------------------------------------------------------------
# DAYPARTS  (rate-card labels and boundaries are the master definition)
# ----------------------------------------------------------------------------
DAYPARTS = [('Graveyard (01:00-06:00)', 800), ('Breakfast (06:00-09:00)', 3500),
            ('Late Morning (09:00-12:00)', 2800), ('Afternoon (12:00-17:00)', 3200),
            ('Early Fringe (17:00-19:00)', 6500), ('Primetime (19:00-22:00)', 18000),
            ('Late Night (22:00-01:00)', 4200)]


def daypart_idx(slot):
    m = slot * 5
    if 60 <= m < 360: return 0
    if 360 <= m < 540: return 1
    if 540 <= m < 720: return 2
    if 720 <= m < 1020: return 3
    if 1020 <= m < 1140: return 4
    if 1140 <= m < 1320: return 5
    return 6


SLOT_DP = np.array([daypart_idx(s) for s in range(SLOTS)])
PRIME_MASK = SLOT_DP == 5
LATE_MASK = SLOT_DP == 6
DAY_MASK = np.zeros(SLOTS, bool); DAY_MASK[hm('06:00'):hm('17:00')] = True
RAYA_MASK = np.zeros(SLOTS, bool); RAYA_MASK[hm('06:00'):hm('19:00')] = True


def base_curve(weekend):
    """ASSUMED baseline TVR% among Chinese adults 15+ in the TV universe (no Maghrib dip, no Ramadan effect)."""
    wd = {0: 0.25, 1: 1.5, 2: 1.6, 3: 1.7, 4: 3.2, 5: 5.6}
    we = {0: 0.30, 1: 1.3, 2: 1.9, 3: 2.0, 4: 3.0, 5: 5.4}
    lv = we if weekend else wd
    b = np.zeros(SLOTS)
    for s in range(SLOTS):
        m = s * 5
        dp = SLOT_DP[s]
        if dp <= 5:
            b[s] = lv[dp]
        elif 1320 <= m < 1350:
            b[s] = 3.4        # 22:00-22:30 spill-over from primetime
        elif m >= 1350:
            b[s] = 2.8        # 22:30-24:00
        else:
            b[s] = 1.6        # 00:00-01:00
    return b


BASE_WD, BASE_WE = base_curve(False), base_curve(True)
TREND_OFFPEAK, TREND_PRIME = 0.04, 0.01     # ASSUMED yearly TVR trend: off-peak grows, primetime roughly flat

# ----------------------------------------------------------------------------
# GENRE ASSUMPTIONS
# ----------------------------------------------------------------------------
GENRE_MULT = {'Mandarin News': 1.10, 'Local Chinese Drama': 1.15, 'Chinese Drama': 1.00,
              'Asian/Korean Drama (dubbed)': 1.05, 'Variety/Reality': 0.95, 'Lifestyle/Food': 1.00,
              'Talk Show': 0.98, 'Movies': 0.95}
# Share of the programme duration an average reached viewer watches (time-spent-viewing ratio)
TSV_RATIO = {'Mandarin News': 0.40, 'Local Chinese Drama': 0.66, 'Chinese Drama': 0.62,
             'Asian/Korean Drama (dubbed)': 0.60, 'Variety/Reality': 0.46, 'Lifestyle/Food': 0.52,
             'Talk Show': 0.48, 'Movies': 0.64}
# Share of one day's audience that also watched the previous day's airing (repeat viewing)
LOYALTY = {'Mandarin News': 0.55, 'Local Chinese Drama': 0.50, 'Chinese Drama': 0.45,
           'Asian/Korean Drama (dubbed)': 0.50, 'Variety/Reality': 0.30, 'Lifestyle/Food': 0.40,
           'Talk Show': 0.35, 'Movies': 0.15}

# ----------------------------------------------------------------------------
# PROGRAMME GRIDS (fictional titles, PLACEHOLDER weekly grid, fixed 2023-2026)
# ----------------------------------------------------------------------------
GRID = {
    'WD': [
        ('00:00', '01:00', 'Late Night Cinema', 'Movies'),
        ('01:00', '06:00', 'Overnight Loop', 'Variety/Reality'),
        ('06:00', '07:00', 'Zao Chen Headlines', 'Mandarin News'),
        ('07:00', '09:00', 'Kopitiam Morning', 'Lifestyle/Food'),
        ('09:00', '10:00', 'Drama Replay Hour', 'Chinese Drama'),
        ('10:00', '11:30', 'Wok Stories', 'Lifestyle/Food'),
        ('11:30', '12:00', 'Midday News Brief', 'Mandarin News'),
        ('12:00', '14:00', 'Asian Drama Matinee', 'Asian/Korean Drama (dubbed)'),
        ('14:00', '15:00', 'Afternoon Chat Table', 'Talk Show'),
        ('15:00', '17:00', 'Afternoon Drama Rerun', 'Chinese Drama'),
        ('17:00', '18:30', 'Fringe Funtime', 'Variety/Reality'),
        ('18:30', '19:00', 'Evening News Flash', 'Mandarin News'),
        ('19:00', '20:00', 'Prime Mandarin News', 'Mandarin News'),
        ('20:00', '21:00', 'Kampung Heartbeat', 'Local Chinese Drama'),
        ('21:00', '22:00', 'City Lights Saga', 'Asian/Korean Drama (dubbed)'),
        ('22:00', '22:30', 'Night Wrap', 'Mandarin News'),
        ('22:30', '23:30', 'Midnight Kopitiam', 'Talk Show'),
        ('23:30', '24:00', 'Late Laughs', 'Variety/Reality'),
    ],
    'WE': [
        ('00:00', '01:00', 'Weekend Late Cinema', 'Movies'),
        ('01:00', '06:00', 'Overnight Loop', 'Variety/Reality'),
        ('06:00', '09:00', 'Weekend Wake-Up', 'Lifestyle/Food'),
        ('09:00', '12:00', 'Weekend Cooking Club', 'Lifestyle/Food'),
        ('12:00', '15:00', 'Weekend Movie Matinee', 'Movies'),
        ('15:00', '17:00', 'Weekend Variety Show', 'Variety/Reality'),
        ('17:00', '19:00', 'Fringe Weekend Fun', 'Variety/Reality'),
        ('19:00', '20:00', 'Weekend Prime News', 'Mandarin News'),
        ('20:00', '22:00', 'Weekend Prime Movie', 'Movies'),
        ('22:00', '23:00', 'Weekend Talk Night', 'Talk Show'),
        ('23:00', '24:00', 'Late Weekend Movie', 'Movies'),
    ],
}
# Strength overrides that PLANT the signature belts (disclose in the README)
PLANTED = {('WD', 'Wok Stories'): 1.38, ('WD', 'Midnight Kopitiam'): 1.32,
           ('WD', 'Drama Replay Hour'): 1.12, ('WD', 'Afternoon Drama Rerun'): 0.88}

G, prog_rows = {}, []
for dt in ('WD', 'WE'):
    grid = GRID[dt]
    assert hm(grid[0][0]) == 0 and hm(grid[-1][1]) == SLOTS, f'{dt} grid must cover 00:00-24:00'
    slotno = np.zeros(SLOTS, int); pf = np.zeros(SLOTS)
    starts, lengths, ids, genres = [], [], [], []
    for k, (st, en, title, genre) in enumerate(grid):
        s0, s1 = hm(st), hm(en)
        if k > 0:
            assert s0 == hm(grid[k - 1][1]), f'{dt} gap before {title}'
        assert len(set(SLOT_DP[s0:s1])) == 1, f'{title} spans two dayparts'
        strength = PLANTED.get((dt, title), round(float(rng.uniform(0.92, 1.10)), 3))
        slotno[s0:s1] = k
        pf[s0:s1] = GENRE_MULT[genre] * strength
        pid = f'{dt}-{st.replace(":", "")}'
        starts.append(s0); lengths.append(s1 - s0); ids.append(pid); genres.append(genre)
        prog_rows.append(dict(Programme_ID=pid, Day_Pattern='Mon-Fri' if dt == 'WD' else 'Sat-Sun',
                              Title=title, Genre=genre, Start_Time=st, End_Time=en if en != '24:00' else '00:00',
                              Duration_Min=(s1 - s0) * 5, Daypart=DAYPARTS[SLOT_DP[s0]][0],
                              Is_Weekday_Strip=(dt == 'WD')))
    G[dt] = dict(slotno=slotno, pf=pf, starts=np.array(starts), lengths=np.array(lengths),
                 ids=np.array(ids), genres=np.array(genres))
dim_programme = pd.DataFrame(prog_rows)

# ----------------------------------------------------------------------------
# DATE DIMENSION + special periods (approximate dates, flagged not deleted)
# ----------------------------------------------------------------------------
dates = pd.date_range(START_DATE, END_DATE, freq='D')
n_days = len(dates)
dow = dates.dayofweek.values
isWE = dow >= 5
date_str = dates.strftime('%Y-%m-%d').values


def in_ranges(ranges):
    m = np.zeros(n_days, bool)
    for a, b in ranges:
        m |= (dates >= a) & (dates <= b)
    return m


CNY = [('2023-01-21', '2023-02-05'), ('2024-02-09', '2024-02-24'),
       ('2025-01-28', '2025-02-12'), ('2026-02-16', '2026-03-03')]
RAMADAN = [('2023-03-23', '2023-04-20'), ('2024-03-12', '2024-04-09'),
           ('2025-03-02', '2025-03-30'), ('2026-02-19', '2026-03-19')]
RAYA = [('2023-04-22', '2023-04-24'), ('2024-04-10', '2024-04-12'),
        ('2025-03-31', '2025-04-02'), ('2026-03-20', '2026-03-22')]
PH_DATES = []
for y in range(2023, 2027):
    PH_DATES += [f'{y}-01-01', f'{y}-05-01', f'{y}-08-31', f'{y}-09-16', f'{y}-12-25']
    first_june = pd.date_range(f'{y}-06-01', periods=7)
    PH_DATES.append(str(first_june[first_june.dayofweek == 0][0].date()))   # Agong's birthday (first Monday)
PH_DATES += ['2023-06-04', '2024-05-22', '2025-05-12', '2026-05-31',        # Wesak (approx)
             '2023-11-12', '2024-10-31', '2025-10-20', '2026-11-08',        # Deepavali (approx)
             '2023-06-29', '2024-06-17', '2025-06-07', '2026-05-27',        # Hari Raya Haji (approx)
             '2023-09-28', '2024-09-16', '2025-09-05', '2026-08-25']        # Maulidur Rasul (approx)
f_cny, f_ram, f_raya = in_ranges(CNY), in_ranges(RAMADAN), in_ranges(RAYA)
f_ph = np.isin(date_str, PH_DATES)
special_any = f_cny | f_ram | f_raya | f_ph


def special_name(i):
    n = [name for name, f in (('CNY', f_cny), ('Ramadan', f_ram), ('Raya', f_raya), ('Public Holiday', f_ph)) if f[i]]
    return ';'.join(n) if n else 'None'


dim_date = pd.DataFrame({
    'Date': date_str, 'Year': dates.year, 'Month': dates.month, 'Month_Name': dates.strftime('%b'),
    'Day_of_Week': dates.strftime('%a'), 'Day_Num': dow + 1, 'Is_Weekend': isWE,
    'Week_Start': (dates - pd.to_timedelta(dow, unit='D')).strftime('%Y-%m-%d'),
    'Is_CNY': f_cny, 'Is_Ramadan': f_ram, 'Is_Raya': f_raya, 'Is_Public_Holiday': f_ph,
    'Special_Period': [special_name(i) for i in range(n_days)],
    'Day_Type': np.where(special_any, 'Special Period', np.where(isWE, 'Regular Weekend', 'Regular Weekday')),
})

# ----------------------------------------------------------------------------
# OTHER DIMENSIONS
# ----------------------------------------------------------------------------
time_str = np.array([f'{s * 5 // 60:02d}:{s * 5 % 60:02d}' for s in range(SLOTS)])
dim_time = pd.DataFrame({
    'Time_Slot': time_str, 'Hour': [s * 5 // 60 for s in range(SLOTS)], 'Minute': [s * 5 % 60 for s in range(SLOTS)],
    'Half_Hour_Block': [f'{s * 5 // 60:02d}:{(s * 5 % 60) // 30 * 30:02d}' for s in range(SLOTS)],
    'Daypart': [DAYPARTS[i][0] for i in SLOT_DP], 'Daypart_Sort': SLOT_DP + 1,
    'Is_Primetime': PRIME_MASK})
dim_rate = pd.DataFrame([dict(Daypart=name, Year=y,
                              Ad_Rate_30s_MYR=int(base * RATE_MULT_8TV * (1 + RATE_INFLATION) ** (y - 2023)))
                         for name, base in DAYPARTS for y in range(2023, 2027)])

# ----------------------------------------------------------------------------
# SIMULATION (8TV)
# ----------------------------------------------------------------------------
yrs = ((dates - dates[0]).days.values / 365.25)[:, None]
day_idx = np.arange(n_days)
friSat = np.isin(dow, [4, 5])
univ_day = np.array([UNIV[y] for y in dates.year])[:, None]      # TV universe headcount for each day's year

slotno_mat = np.where(isWE[:, None], G['WE']['slotno'][None, :], G['WD']['slotno'][None, :])
pf_mat = np.where(isWE[:, None], G['WE']['pf'][None, :], G['WD']['pf'][None, :])
base_mat = np.where(isWE[:, None], BASE_WE[None, :], BASE_WD[None, :])
trend = np.where(PRIME_MASK[None, :], (1 + TREND_PRIME) ** yrs, (1 + TREND_OFFPEAK) ** yrs)

sp = np.ones((n_days, SLOTS))
sp[np.ix_(friSat, LATE_MASK)] *= 1.15                          # Fri/Sat late-night lift
sp[np.ix_(f_ph, DAY_MASK)] *= 1.12                             # public-holiday daytime lift
sp[f_cny, :] *= 1.12; sp[np.ix_(f_cny, LATE_MASK)] *= 1.20     # CNY festive viewing
sp[np.ix_(f_raya, RAYA_MASK)] *= 1.05                          # Raya holiday daytime
# Ramadan: no effect on 8TV's Chinese audience (flagged only)

day_noise = rng.lognormal(0, 0.05, (n_days, 1))
air_noise = np.take_along_axis(rng.lognormal(0, 0.04, (n_days, 40)), slotno_mat, axis=1)
int_noise = np.clip(rng.normal(1.0, 0.10, (n_days, SLOTS)), 0.6, 1.5)
tvr = base_mat * pf_mat * trend * sp * day_noise * air_noise * int_noise
tvr = np.round(np.clip(tvr, 0.05, 20.0), 2)

airing_key = day_idx[:, None] * 100 + slotno_mat
fact_ratings = pd.DataFrame({'Date': np.repeat(date_str, SLOTS), 'Time_Slot': np.tile(time_str, n_days),
                             'Airing_Key': airing_key.ravel(), 'TVR_Pct': tvr.ravel(),
                             'Est_Viewers': (tvr / 100 * univ_day).astype(int).ravel()})

# ---- airing grain with modelled reach: Reach = Average Audience x Duration / Time Spent Viewing
airing_frames = []
for dt, dmask in (('WD', ~isWE), ('WE', isWE)):
    g = G[dt]
    aa = np.add.reduceat(tvr[dmask], g['starts'], axis=1) / g['lengths'][None, :]
    nd, ns = aa.shape
    ratio = np.array([TSV_RATIO[x] for x in g['genres']])[None, :] * rng.normal(1.0, 0.05, (nd, ns))
    reach = np.clip(aa / ratio, 0, 60)
    udays = univ_day[dmask]
    airing_frames.append(pd.DataFrame({
        'Airing_Key': (day_idx[dmask][:, None] * 100 + np.arange(ns)[None, :]).ravel(),
        'Date': np.repeat(date_str[dmask], ns), 'Programme_ID': np.tile(g['ids'], nd),
        'Duration_Min': np.tile(g['lengths'] * 5, nd),
        'Avg_TVR_Pct': np.round(aa, 2).ravel(),
        'Avg_Audience_000': np.round(aa / 100 * udays / 1000, 1).ravel(),
        'TSV_Min': np.round(np.tile(g['lengths'] * 5, (nd, 1)) * ratio, 1).ravel(),
        'Reach_Pct': np.round(reach, 2).ravel(),
        'Reach_000': np.round(reach / 100 * udays / 1000, 1).ravel()}))
fact_airing = pd.concat(airing_frames, ignore_index=True).sort_values(['Date', 'Airing_Key'])

# ----------------------------------------------------------------------------
# WEEKLY CHANNEL REACH (complete Mon-Sun weeks only)
# Daily reach % = average TVR x 24h / time spent viewing (hours)
# Weekly reach % = average daily reach x (1 + 6 x (1 - loyalty)); frequency = days viewed per reached viewer
# ----------------------------------------------------------------------------
daily_avg = tvr.mean(axis=1)
daily_reach = daily_avg * 24 / (TSV_DAY_HOURS * rng.normal(1.0, 0.03, n_days))
dfd = pd.DataFrame({'Week_Start': dim_date['Week_Start'].values, 'Daily_TVR': daily_avg,
                    'Daily_Reach': daily_reach, 'Special': special_any.astype(int)})
wkc = (dfd.groupby('Week_Start', as_index=False)
       .agg(Days_In_Week=('Daily_TVR', 'count'), Special_Days=('Special', 'sum'),
            Avg_Daily_TVR_Pct=('Daily_TVR', 'mean'), Avg_Daily_Reach_Pct=('Daily_Reach', 'mean')))
wkc = wkc[wkc['Days_In_Week'] == 7].copy()
loy = WEEKLY_LOYALTY * rng.normal(1.0, 0.008, len(wkc))
wkc['Weekly_Reach_Pct'] = np.clip(wkc['Avg_Daily_Reach_Pct'] * (1 + 6 * (1 - loy)), 0, 85)
wkc['Avg_Frequency_Days'] = 7 * wkc['Avg_Daily_Reach_Pct'] / wkc['Weekly_Reach_Pct']
wkc['Year'] = pd.to_datetime(wkc['Week_Start']).dt.year
wkc['TV_Universe_000'] = wkc['Year'].map(lambda y: UNIV[y] / 1000)
wkc['Weekly_Reach_000'] = (wkc['Weekly_Reach_Pct'] / 100 * wkc['TV_Universe_000']).round(1)
for c in ('Avg_Daily_TVR_Pct', 'Avg_Daily_Reach_Pct', 'Weekly_Reach_Pct', 'Avg_Frequency_Days'):
    wkc[c] = wkc[c].round(2)
wkc = wkc[['Week_Start', 'Year', 'Days_In_Week', 'Special_Days', 'Avg_Daily_TVR_Pct', 'Avg_Daily_Reach_Pct',
           'Weekly_Reach_Pct', 'Weekly_Reach_000', 'Avg_Frequency_Days', 'TV_Universe_000']]

# ----------------------------------------------------------------------------
# WEEKLY BELT TABLE (weekday strips only)
# Weekly reach = avg daily reach x (1 + (airings-1) x (1 - loyalty)); frequency = sum of daily reach / weekly reach
# ----------------------------------------------------------------------------
belt = (fact_airing.merge(dim_programme[['Programme_ID', 'Genre', 'Is_Weekday_Strip']], on='Programme_ID')
        .merge(dim_date[['Date', 'Week_Start', 'Day_Type']], on='Date'))
belt = belt[belt['Is_Weekday_Strip']].copy()
belt['Is_Special'] = (belt['Day_Type'] == 'Special Period').astype(int)
wk = (belt.groupby(['Programme_ID', 'Genre', 'Week_Start'], as_index=False)
      .agg(Airings=('Airing_Key', 'count'), Special_Days=('Is_Special', 'sum'),
           Belt_GRP=('Avg_TVR_Pct', 'sum'), Avg_Daily_Reach_Pct=('Reach_Pct', 'mean')))
wk = wk[wk['Airings'] >= 3].copy()
loy_b = wk['Genre'].map(LOYALTY).values
w_reach = wk['Avg_Daily_Reach_Pct'] * (1 + (wk['Airings'] - 1) * (1 - loy_b)) * rng.normal(1.0, 0.03, len(wk))
wk['Weekly_Reach_Pct'] = np.clip(w_reach, 0, 70).round(2)
wk['Year'] = pd.to_datetime(wk['Week_Start']).dt.year
wk['Weekly_Reach_000'] = (wk['Weekly_Reach_Pct'] / 100 * wk['Year'].map(lambda y: UNIV[y] / 1000)).round(1)
wk['Avg_Frequency'] = ((wk['Airings'] * wk['Avg_Daily_Reach_Pct']) / wk['Weekly_Reach_Pct']).round(2)
wk['Belt_GRP'] = wk['Belt_GRP'].round(2); wk['Avg_Daily_Reach_Pct'] = wk['Avg_Daily_Reach_Pct'].round(2)
wk = wk.drop(columns=['Genre', 'Year'])

# ----------------------------------------------------------------------------
# EXPORT
# ----------------------------------------------------------------------------
for name, frame in (('Dim_Date', dim_date), ('Dim_Time', dim_time), ('Dim_Universe', dim_universe),
                    ('Dim_RateCard', dim_rate), ('Dim_Programme', dim_programme),
                    ('Fact_Ratings_5min', fact_ratings), ('Fact_Airing', fact_airing),
                    ('Fact_Channel_Week', wkc), ('Fact_Belt_Week', wk)):
    frame.to_csv(os.path.join(OUT_DIR, f'{name}.csv'), index=False)
    print(f'{name}: {len(frame):,} rows')
print('Done. Files saved in', OUT_DIR)
print('Planted belts (disclose in README):', [k[1] for k in PLANTED])
