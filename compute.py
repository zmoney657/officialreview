"""Compute NFL officiating crew stats from nflverse data -> site JSON."""
import json, sys, os, datetime as dt
import pandas as pd

NFLDATA = os.environ.get("NFLDATA", "data")
PBP = os.path.join(os.environ.get("PBPDIR", "data"), "pbp_{}.csv.gz")
_g = pd.read_csv(f"{NFLDATA}/games.csv")
CUR = int(_g[_g.home_score.notna()].season.max())
SEASONS = list(range(CUR - 5, CUR + 1))
OUT = sys.argv[1] if len(sys.argv) > 1 else "site_data.json"

games = pd.read_csv(f"{NFLDATA}/games.csv")
games = games[games.season.isin(SEASONS) & games.home_score.notna()]
off = pd.read_csv(f"{NFLDATA}/officials.csv")
ref_from_off = off[off.off_pos == "R"].set_index("game_id")["name"]
games["referee"] = games["referee"].fillna(games.game_id.map(ref_from_off))
games = games[games.referee.notna()].copy()

cols = ["game_id", "penalty", "penalty_type", "penalty_team", "penalty_yards", "home_team", "away_team"]
pbp = pd.concat([pd.read_csv(PBP.format(y), usecols=cols, low_memory=False) for y in SEASONS])
pen = pbp[(pbp.penalty == 1) & pbp.penalty_type.notna()].copy()
pen = pen[pen.game_id.isin(games.game_id)]
pen["on_home"] = pen.penalty_team == pen.home_team

per_game = pen.groupby("game_id").agg(nflags=("penalty", "size"), yards=("penalty_yards", "sum"),
                                      home_flags=("on_home", "sum"))
games = games.merge(per_game, left_on="game_id", right_index=True, how="left").fillna({"nflags": 0, "yards": 0, "home_flags": 0})
games["away_flags"] = games.nflags - games.home_flags
games["over"] = (games.total > games.total_line).astype(float)
games.loc[games.total == games.total_line, "over"] = float("nan")

TYPES = ["Offensive Holding", "False Start", "Defensive Pass Interference", "Defensive Holding",
         "Unnecessary Roughness", "Roughing the Passer", "Defensive Offside", "Illegal Contact",
         "Offensive Pass Interference", "Face Mask", "Delay of Game", "Neutral Zone Infraction"]
pen = pen.merge(games[["game_id", "referee", "season"]], on="game_id")


def summarize(gdf, pdf):
    n = len(gdf)
    out = {
        "games": n,
        "flags_pg": round(gdf.nflags.mean(), 2),
        "yards_pg": round(gdf.yards.mean(), 1),
        "home_pg": round(gdf.home_flags.mean(), 2),
        "away_pg": round(gdf.away_flags.mean(), 2),
        "pts_pg": round(gdf.total.mean(), 1),
        "over_pct": round(gdf.over.mean() * 100, 1) if gdf.over.notna().any() else None,
        "types": {t: round((pdf.penalty_type == t).sum() / n, 2) for t in TYPES},
    }
    return out


league = {}
for s in SEASONS:
    league[s] = summarize(games[games.season == s], pen[pen.season == s])
league["all"] = summarize(games, pen)

crews = {}
for ref, gref in games.groupby("referee"):
    pref = pen[pen.referee == ref]
    by_season = {int(s): summarize(gs, pref[pref.season == s]) for s, gs in gref.groupby("season")}
    crews[ref] = {"all": summarize(gref, pref), "seasons": by_season}

# keep active-ish referees: worked in 2025 or 2026
active = sorted(r for r, c in crews.items() if (2025 in c["seasons"] or 2026 in c["seasons"]))

# current crew rosters (latest game each referee worked)
POS = {"R": "Referee", "U": "Umpire", "DJ": "Down Judge", "LJ": "Line Judge", "FJ": "Field Judge",
       "SJ": "Side Judge", "BJ": "Back Judge", "RO": "Replay Official"}
rosters = {}
for ref in active:
    last_gid = games[games.referee == ref].sort_values("gameday").game_id.iloc[-1]
    rows = off[off.game_id == last_gid]
    rosters[ref] = [{"pos": POS.get(p, p), "name": n} for p, n in zip(rows.off_pos, rows.name) if p != "R"]

# recent game log per referee
log = {}
for ref in active:
    g = games[games.referee == ref].sort_values("gameday", ascending=False).head(12)
    log[ref] = [{"date": d, "wk": int(w), "season": int(s), "away": a, "home": h, "score": f"{int(asc)}-{int(hsc)}",
                 "flags": int(f), "home_flags": int(hf), "away_flags": int(af)}
                for d, w, s, a, h, asc, hsc, f, hf, af in zip(g.gameday, g.week, g.season, g.away_team, g.home_team,
                                                               g.away_score, g.home_score, g.nflags, g.home_flags, g.away_flags)]

# auto-generated insights (rule-based placeholder for an LLM writer)
def insights(ref):
    c = crews[ref]["all"]; L = league["all"]; notes = []
    d = (c["flags_pg"] / L["flags_pg"] - 1) * 100
    if abs(d) >= 5:
        notes.append(f"Throws {abs(d):.0f}% {'more' if d > 0 else 'fewer'} flags per game than the league average ({c['flags_pg']} vs {L['flags_pg']}).")
    else:
        notes.append(f"Flag rate is close to league average ({c['flags_pg']} per game vs {L['flags_pg']}).")
    ratios = []
    for t in TYPES:
        if L["types"][t] >= 0.25:
            ratios.append((c["types"][t] / L["types"][t] - 1, t))
    ratios.sort()
    hi = ratios[-1]; lo = ratios[0]
    if hi[0] > 0.2:
        notes.append(f"Calls {hi[1].lower()} {hi[0]*100:.0f}% more often than average ({c['types'][hi[1]]} per game).")
    if lo[0] < -0.2:
        notes.append(f"Calls {lo[1].lower()} {abs(lo[0])*100:.0f}% less often than average ({c['types'][lo[1]]} per game).")
    hs = c["home_pg"] - c["away_pg"]
    if abs(hs) >= 0.5:
        notes.append(f"Flags the {'home' if hs > 0 else 'road'} team more: {c['home_pg']} on home vs {c['away_pg']} on away per game.")
    if c["over_pct"] is not None and c["games"] >= 40 and abs(c["over_pct"] - 50) >= 8:
        notes.append(f"Games have gone over the closing total {c['over_pct']}% of the time ({c['games']} games).")
    return notes

# ---------- betting / fantasy metrics ----------
import os, math
xcols = ["game_id", "play_type", "passing_yards", "rushing_yards", "pass_touchdown", "penalty", "penalty_team",
         "penalty_type", "penalty_yards", "first_down_penalty", "home_team", "away_team"]
px = pd.concat([pd.read_csv(PBP.format(y), usecols=xcols, low_memory=False) for y in SEASONS])
pg = px.groupby("game_id").agg(pass_yds=("passing_yards", "sum"), rush_yds=("rushing_yards", "sum"),
                               pass_td=("pass_touchdown", "sum"), pen_1st=("first_down_penalty", "sum"),
                               plays=("play_type", lambda s: s.isin(["pass", "run"]).sum()))
dpi = px[px.penalty_type == "Defensive Pass Interference"].groupby("game_id").penalty_yards.sum().rename("dpi_yds")
pg = pg.join(dpi).fillna({"dpi_yds": 0})
G = games.merge(pg, left_on="game_id", right_index=True)
G["margin"] = G.total - G.total_line
MET = ["pass_yds", "rush_yds", "pass_td", "plays", "pen_1st", "dpi_yds", "nflags"]
for m in MET:
    G[m + "_d"] = G[m] - G.groupby("season")[m].transform("mean")


def tlabel(x):
    n = x.notna().sum()
    if n < 10 or x.std() == 0: return 0.0
    return float(x.mean() / (x.std() / math.sqrt(n)))


betting = {}
for ref in active:
    g = G[G.referee == ref]
    o = g.over.dropna()
    betting[ref] = {
        "n": int(len(g)),
        "over_pct": round(o.mean() * 100, 1),
        "over_n": int(len(o)),
        "over_ci": round(196 * math.sqrt(.25 / max(len(o), 1)), 1),
        "margin": round(g.margin.mean(), 1),
        "margin_t": round(tlabel(g.margin), 2),
        **{m + "_d": round(g[m + "_d"].mean(), 1 if m not in ("pass_td",) else 2) for m in MET},
        "pass_t": round(tlabel(g.pass_yds_d), 2),
    }
league_avgs = {m: round(G[G.season == 2025][m].mean(), 1) for m in MET}

# team penalty habits, 2026 season to date (all completed games, regardless of referee data)
p26 = px[px.game_id.str.startswith(str(CUR))]
gp = pd.concat([p26[["game_id", "home_team"]].rename(columns={"home_team": "t"}),
                p26[["game_id", "away_team"]].rename(columns={"away_team": "t"})]).drop_duplicates()
gpt = gp.groupby("t").game_id.nunique()
f26 = p26[(p26.penalty == 1) & p26.penalty_type.notna()].copy()
f26["opp"] = f26.apply(lambda r: r.away_team if r.penalty_team == r.home_team else r.home_team, axis=1)
committed = f26.groupby("penalty_team").size() / gpt
drawn = f26.groupby("opp").size() / gpt
teams = {t: {"gp": int(gpt[t]), "committed": round(committed.get(t, 0), 2), "drawn": round(drawn.get(t, 0), 2)} for t in gpt.index}
rk = sorted(teams, key=lambda t: -teams[t]["committed"])
for i, t in enumerate(rk): teams[t]["rank"] = i + 1

# this week's slate
allg = pd.read_csv(f"{NFLDATA}/games.csv")
_today = dt.date.today()
WEEK_START = os.environ.get("WEEK_START") or (_today + dt.timedelta(days=1)).isoformat()
_nxt = allg[(allg.gameday >= WEEK_START) & allg.home_score.isna()].sort_values("gameday")
if len(_nxt):  # the next game week: all games in the same season/week as the next unplayed game
    _w = _nxt.iloc[0]
    _wk = allg[(allg.season == _w.season) & (allg.week == _w.week)]
    WEEK_START, WEEK_END = os.environ.get("WEEK_START") or _wk.gameday.min(), os.environ.get("WEEK_END") or _wk.gameday.max()
else:
    WEEK_END = WEEK_START
sl = allg[(allg.gameday >= WEEK_START) & (allg.gameday <= WEEK_END)].sort_values(["gameday", "gametime"])
assign = json.load(open("assignments.json")) if os.path.exists("assignments.json") else {}
slate = [{"key": f"{a}@{h}", "season": int(s), "week": int(w), "date": d, "time": t, "weekday": wd, "away": a, "home": h,
          "spread": None if pd.isna(sp) else float(sp), "total": None if pd.isna(tl) else float(tl),
          "ref": assign.get(f"{a}@{h}") or (None if pd.isna(r) else r)}
         for s, w, d, t, wd, a, h, sp, tl, r in zip(sl.season, sl.week, sl.gameday, sl.gametime, sl.weekday, sl.away_team,
                                                    sl.home_team, sl.spread_line, sl.total_line, sl.referee)]

tc = pd.read_csv(f"{NFLDATA}/teamcolors.csv").set_index("team")
tt = pd.read_csv(f"{NFLDATA}/teams.csv"); tt = tt[tt.season == tt.season.max()].set_index("team")
team_info = {t: {"c1": tc.loc[t, "color"], "c2": tc.loc[t, "color2"], "name": tt.loc[t, "nickname"]}
             for t in tt.index if t in tc.index}

out = {
    "team_info": team_info,
    "betting": betting, "league_avgs": league_avgs, "teams": teams, "slate": slate,
    "slate_label": f"Week {slate[0]['week']}" if slate else "",
    "cur_weeks": int(games[games.season == CUR].week.max()) if (games.season == CUR).any() else 0,
    "cur_full": bool(games[games.season == CUR].week.max() >= 18) if (games.season == CUR).any() else False,
    "seasons": SEASONS,
    "coverage_note": f"{SEASONS[0]}–{CUR} seasons, using games where the open dataset lists the referee. Built {dt.date.today():%b %d, %Y}.",
    "league": league,
    "types": TYPES,
    "referees": active,
    "crews": {r: {**crews[r], "roster": rosters[r], "log": log[r], "insights": insights(r)} for r in active},
}
json.dump(out, open(OUT, "w"), default=lambda o: None if pd.isna(o) else o)
print(len(active), "referees;", len(games), "games")
print(json.dumps(league["all"], indent=0)[:600])
