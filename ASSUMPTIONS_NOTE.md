# Portfolio #4: 8TV Signature Belts. Data assumptions note

Updated 6 Dec 2026 (replaces the earlier version written before the noise reduction).

## What is real and what is not
- **Sourced:** Chinese population by age and year, from DOSM OpenDOSM `population_malaysia.csv` (ethnicity = chinese, citizens, 2023-2026). Chinese adults 15+ = sum of the 15-19 ... 85+ age groups.
- **Everything else is synthetic and assumed:** TVR curves, reach, time spent viewing, loyalty, ad rates, programme titles, genres, special-period effects. Nothing comes from Nielsen TAM / Arianna.
- **Planted on purpose:** four weekday belts have strength overrides: Wok Stories (x1.38, strong), Midnight Kopitiam (x1.32, strong), Drama Replay Hour (x1.12, slightly strong), Afternoon Drama Rerun (x0.88, weak). The dashboard ranks what the script planted; it does not discover belts in real data. Say so in the README and in any public post.
- **Noise was reduced** after the first run (day, airing and interval noise lowered, weekly loyalty jitter set to about 0.8%) so that year-on-year lines are smooth. Side effect: Belt Consistency is 95-97% for every belt and does not differentiate.

## Scope decisions
- Single channel: 8TV. Audience: Chinese adults 15+ in the TV universe (15+ population x 90% TV-using share, an assumption).
- No competitor channels and no share figures. "No direct competition" is an assumption: the channel list provided shows TV2 carrying some Chinese content.
- Period 2023-01-01 to 2026-11-30 at 5-minute grain. 2026 is a partial year (Jan-Nov): compare like for like.
- Channel positioning text (from the project owner's lineup) is user-provided, not independently verified.
- DidikTV KPM (educational, with the Ministry of Education) is excluded: no ad rate card.
- Belt analysis covers Mon-Fri strips only. Weekend programming is shown for audience context (Pages 1 and 2) but is not scored as belts.
- The programme schedule is a placeholder fixed weekly grid (no changes 2023-2026).

## Dayparts and the 22:00-22:30 decision (resolved)
- Rate-card labels are the master definition: Primetime 19:00-22:00, Late Night 22:00-01:00. Rate card is unchanged.
- The 22:00-22:30 half hour still carries a spill-over level (about 3.4 TVR) and is labelled Late Night.
- **Decision:** 22:00-22:30 is excluded from the white-space analysis (Page 2) as primetime spillover, but it is still billed at the Late Night rate. No candidate belt airs there (Night Wrap is news and not a candidate), so no belt score or CPRP is affected.

## Special periods (flagged, not deleted)
- `Dim_Date[Day_Type]`: Regular Weekday / Regular Weekend / Special Period.
- Special = Chinese New Year, Ramadan, Raya, public holidays (dates approximate). 8TV effects modelled: CNY lift, public-holiday daytime lift, small Raya daytime lift. No Ramadan effect on 8TV (Chinese audience), flagged only.
- Headline weekly reach uses clean weeks only (`Special_Days = 0`). The Page 1 TVR line chart shows all day types, with Special Period as its own line. White-space analysis uses regular days only.

## Reach (modelled, TAM-style: unique viewers with at least 1 minute)
- Airing: Reach % = Average Audience TVR / time-spent-viewing ratio (by genre).
- Weekly channel reach: average daily reach x (1 + 6 x (1 - 0.80 loyalty)). Frequency = days viewed per reached viewer.
- Weekly belt reach: average daily reach x (1 + (airings - 1) x (1 - genre loyalty)). Belt weeks are kept only when the belt aired at least 3 times in the week.
- Reach is formula-derived, not counted from individual viewers, so cross-day duplication is approximated. Always say "weekly" when quoting reach.

## Planted growth story (assumption)
- Off-peak TVR trends up about 4% a year, primetime about 1% a year. The Chinese adult 15+ population grows about 1% a year (sourced: 5,588K in 2023 to 5,756K in 2026).
- **Resulting Page 1 figures (clean weeks):** weekly reach 59.47% / 61.32% / 63.24% / 64.75% for 2023-2026; YoY +3.11% / +3.13% / +2.39% for 2024-2026 (2023 has no YoY). Weekly reach in viewers: 3.25M (2025), 3.35M (2026). Average TVR % 2026 = 2.47.
- These growth figures follow from the assumed trend. They are not an observation about 8TV.

## Belt definition and scoring
- **Candidate belt** (`Dim_Programme[Is_Candidate_Belt]`, DAX calculated column): weekday strip, not in Primetime or Graveyard daypart, not Mandarin News. 10 of 18 weekday programmes qualify. This is an editorial filter: it chooses what gets scored, it does not detect belts from data.
- A programme's daypart is the one it starts in (Wok Stories airs 10:00-11:30 but is Late Morning).
- **Belt Score** = 0.4 x Reach Points + 0.4 x Growth Points + 0.2 x Frequency Points. Each Points value is the rank among the 10 candidates (10 = best), so the score is relative. The 40/40/20 weights are a judgement. Rankings change with the Year slicer; 2026 order: Midnight Kopitiam 8.60, Afternoon Chat Table 7.20, Wok Stories 7.20, Late Laughs 6.40, Drama Replay Hour 5.20, Fringe Funtime 4.60, Asian Drama Matinee 4.40, Afternoon Drama Rerun 4.20, Kopitiam Morning 3.80, Late Night Cinema 3.40.
- **Belt CPRP** = 30-second spot rate / average TVR per airing (belt GRP / airings), using the belt's own daypart rate.
- **Belt Consistency** = 1 - (std dev / mean) of weekly reach %. Not part of Belt Score because it does not differentiate on this data.

## Off-peak and white space (Page 2)
- Off-peak = not Primetime, not Graveyard (01:00-06:00), not the 22:00-22:30 block, on regular weekdays or weekends.
- White space = an off-peak half hour with a strong audience but no candidate belt. "NO BELT" means no candidate belt airs there; other programming may. This is a hypothesis, not proof.
- 18:30 is the strongest off-peak slot (TVR 4.39) but is a lead-in to primetime.
- Audience reasons (for example housewives or retirees in the afternoon) are untested hypotheses.

## New-slot simulator (Page 3): assumptions
- 8 spots per episode and 250 episodes per year (illustrative). Revenue is gross at rate card.
- Ad price is assumed proportional to TVR: New Slot Spot Rate = (daypart rate / daypart average TVR) x chosen TVR. This is unrealistic when the chosen TVR is far above the daypart average (example: Graveyard 2023 gives about RM 9.68M).
- Daypart average TVR uses regular weekdays. Slider range 0.5-5.0 and default 2.0 are assumptions.
- Rate card = base daypart rate x 0.85 (8TV) x 1.03 per year after 2023 (assumptions).

## Tables (star schema)
- Dim_Date, Dim_Time (with Half_Hour_Block), Dim_Universe, Dim_RateCard, Dim_Programme; Fact_Ratings_5min (about 412K rows), Fact_Airing (about 23K), Fact_Channel_Week (204 complete weeks), Fact_Belt_Week (about 3.7K weekday-strip weeks). New Slot TVR is a disconnected what-if table.
- Relationships: Fact_Ratings_5min and Fact_Airing to Dim_Date[Date]; Fact_Ratings_5min to Dim_Time[Time_Slot]; Fact_Airing to Dim_Programme[Programme_ID]; Fact_Ratings_5min[Airing_Key] to Fact_Airing[Airing_Key]; Dim_Universe[Year] to Dim_Date, Dim_RateCard, Fact_Channel_Week and Fact_Belt_Week (by Year). Use Dim_Universe[Year] for year slicers and axes.
- Dim_RateCard has no relationship on Daypart, so the daypart rate is looked up in measures (TREATAS / LOOKUPVALUE).
- Fact_Belt_Week and Fact_Channel_Week have no date link (Week_Start is not unique).
