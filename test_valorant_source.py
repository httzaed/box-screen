"""Tests du parsing Valorant et de la cascade du panel.

Lancer : python test_valorant_source.py   (aucun réseau, aucun jeu nécessaire)
"""
import base64
import json
import sys
import types

import valorant_source as vs


def _b64(d: dict) -> str:
    return base64.b64encode(json.dumps(d).encode()).decode().rstrip("=")


def test_tiers():
    assert vs.tier_info(0)[0] == "Non classé"
    assert vs.tier_info(3)[0] == "Fer 1"
    assert vs.tier_info(14)[0] == "Or 3"
    assert vs.tier_info(21)[0] == "Ascendant 1"
    assert vs.tier_info(26)[0] == "Immortel 3"
    assert vs.tier_info(27)[0] == "Radiant"
    assert vs.tier_info(None)[0] == "Non classé"


def test_maps_and_queues():
    assert vs.map_name("/Game/Maps/Triad/Triad") == "Haven"
    assert vs.map_name("/Game/Maps/Bonsai/Bonsai") == "Split"
    assert vs.map_name("/Game/Maps/HURM/HURM_Alley/HURM_Alley") == "District"
    assert vs.map_name("/Game/Maps/NewMap/NewMap") == "NewMap"
    assert vs.map_name("Ascent") == "Ascent"
    assert vs.map_name("/Game/Maps/Plummet/Plummet") == "Summit"
    assert vs.map_name("Plummet") == "Summit"
    assert vs.map_name("") == ""
    assert vs.queue_name("competitive") == "Compétition"
    assert vs.queue_name("", "Custom") == "Custom"


def test_presence_old_flat_format():
    private = _b64({
        "sessionLoopState": "INGAME", "matchMap": "/Game/Maps/Ascent/Ascent",
        "queueId": "competitive", "provisioningFlow": "Matchmaking",
        "partyOwnerMatchScoreAllyTeam": 7, "partyOwnerMatchScoreEnemyTeam": 5,
        "partySize": 2, "competitiveTier": 14, "accountLevel": 152,
    })
    info = vs.parse_presence(vs.decode_presence_private(private))
    assert info["state"] == "INGAME"
    assert info["map"] == "Ascent"
    assert info["mode"] == "Compétition"
    assert (info["score_ally"], info["score_enemy"]) == (7, 5)
    assert info["tier_id"] == 14 and info["level"] == 152


def test_presence_nested_format():
    private = _b64({
        "isValid": True,
        "matchPresenceData": {"sessionLoopState": "PREGAME", "matchMap": "/Game/Maps/Jam/Jam",
                              "queueId": "swiftplay", "provisioningFlow": "Matchmaking"},
        "partyPresenceData": {"partySize": 1, "partyOwnerMatchScoreAllyTeam": 0,
                              "partyOwnerMatchScoreEnemyTeam": 0},
        "playerPresenceData": {"competitiveTier": 9, "accountLevel": 40},
    })
    info = vs.parse_presence(vs.decode_presence_private(private))
    assert info["state"] == "PREGAME"
    assert info["map"] == "Lotus"
    assert info["mode"] == "Swiftplay"
    assert info["score_ally"] is None  # pas de score en sélection d'agent
    assert info["tier_id"] == 9


def test_presence_custom_simule_une_compet():
    private = _b64({"sessionLoopState": "INGAME", "matchMap": "/Game/Maps/Ascent/Ascent",
                    "queueId": "", "provisioningFlow": "CustomGame",
                    "partyOwnerMatchScoreAllyTeam": 3, "partyOwnerMatchScoreEnemyTeam": 1})
    info = vs.parse_presence(vs.decode_presence_private(private))
    assert info["mode"] == "Personnalisée"
    assert info["queue_id"] == "competitive" and info["custom"] is True
    normal = vs.parse_presence(vs.decode_presence_private(_b64({"sessionLoopState": "INGAME", "queueId": "unrated"})))
    assert normal["custom"] is False and normal["queue_id"] == "unrated"


def test_custom_ne_compte_nulle_part():
    custom = {"metadata": {"match_id": "c1", "queue": {"id": "custom", "name": "Custom"}}, "players": [], "teams": []}
    assert vs.is_custom(custom)
    assert vs.is_custom({"id": "c1", "mode": "custom"}) and vs.is_custom({"mode": "Personnalisée"})
    assert not vs.is_custom({"id": "x", "mode": "competitive"}) and not vs.is_custom(None)
    assert vs.parse_matches({"data": [custom]}, "me") == []
    assert vs._first_recap({"data": [custom]}, "me") is None
    rows = vs.merge_rows([{"id": "c1", "mode": "custom", "at": "2026-12-06"}, {"id": "k", "mode": "competitive", "at": "2026-12-05"}])
    assert [r["id"] for r in rows] == ["k"]


def test_presence_menus_and_garbage():
    info = vs.parse_presence(vs.decode_presence_private(_b64({"sessionLoopState": "MENUS", "queueId": ""})))
    assert info["state"] == "MENUS" and info["map"] == ""
    assert vs.decode_presence_private("pas du base64 !!") == {}
    assert vs.decode_presence_private(None) == {}


def test_mmr():
    rank = vs.parse_mmr({"status": 200, "data": {
        "account": {"name": "Hedji", "tag": "ST93", "puuid": "p1"},
        "current": {"tier": {"id": 14, "name": "Gold 3"}, "rr": 67, "last_change": 18, "elo": 1167},
        "peak": {"season": {"id": "x", "short": "e9a3"}, "tier": {"id": 15, "name": "Platinum 1"}, "rr": 12},
    }})
    assert rank["tier"] == "Or 3" and rank["rr"] == 67 and rank["last_change"] == 18
    assert rank["peak_tier"] == "Platine 1" and rank["peak_season"] == "e9a3"
    empty = vs.parse_mmr({"data": {"current": {}, "peak": None}})
    assert empty["tier"] == "Non classé" and empty["peak_tier"] == ""


def test_matches():
    payload = {"data": [
        {"metadata": {"match_id": "m1", "map": {"name": "Ascent"}, "queue": {"id": "competitive", "name": "Competitive"}},
         "players": [
             {"puuid": "p1", "team_id": "Red", "agent": {"name": "Jett"},
              "stats": {"kills": 21, "deaths": 12, "assists": 4, "headshots": 12, "bodyshots": 30, "legshots": 8}},
             {"puuid": "p2", "team_id": "Blue", "agent": {"name": "Sage"}, "stats": {}}],
         "teams": [{"team_id": "Red", "rounds": {"won": 13, "lost": 9}, "won": True},
                   {"team_id": "Blue", "rounds": {"won": 9, "lost": 13}, "won": False}]},
        {"metadata": {"match_id": "m2", "map": {"name": "Bind"}, "queue": {"id": "deathmatch"}},
         "players": [{"puuid": "p1", "team_id": "p1", "agent": {"name": "Reyna"}, "stats": {"kills": 40}}],
         "teams": []},
        {"metadata": {"match_id": "m3"}, "players": [{"puuid": "autre"}], "teams": []},
    ]}
    ms = vs.parse_matches(payload, "p1")
    assert len(ms) == 2
    assert ms[0]["result"] == "win" and ms[0]["rounds_won"] == 13 and ms[0]["agent"] == "Jett"
    assert ms[0]["hs_pct"] == 24 and ms[0]["mode"] == "Compétition"
    assert ms[1]["result"] is None and ms[1]["mode"] == "Deathmatch"


def test_cascade():
    """Ordre : paroles → Valorant → viz → ascii, ou Valorant d'abord en mode prioritaire."""
    lyr = types.SimpleNamespace(state={"lines": [(0, "la")]})
    bpm = types.SimpleNamespace(level=0.5)
    sys.modules["lyrics_source"] = types.SimpleNamespace(get_state=lambda: lyr.state)
    sys.modules["bpm_source"] = types.SimpleNamespace(get_level=lambda: bpm.level)
    import render
    orig = (vs.panel_mode, vs.panel_priority)
    try:
        v = {"mode": "menu", "prio": "after_lyrics"}
        vs.panel_mode = lambda: v["mode"]
        vs.panel_priority = lambda: v["prio"]
        render.set_force_viz(False)
        assert render._get_lyrics_cascade_mode() == "lyrics"
        lyr.state = {"lines": []}
        assert render._get_lyrics_cascade_mode() == "valorant"
        lyr.state = None
        assert render._get_lyrics_cascade_mode() == "valorant"
        render.set_force_viz(True)
        assert render._get_lyrics_cascade_mode() == "audio"
        render.set_force_viz(False)
        v["mode"] = None
        assert render._get_lyrics_cascade_mode() == "audio"
        v["mode"], v["prio"] = "live", "priority"
        lyr.state = {"lines": [(0, "la")]}
        assert render._get_lyrics_cascade_mode() == "valorant"
    finally:
        vs.panel_mode, vs.panel_priority = orig
        render.set_force_viz(False)


def test_agent_slug():
    assert vs.agent_slug("Reyna") == "reyna"
    assert vs.agent_slug("KAY/O") == "kay-o"
    assert vs.agent_slug("Hush") == "hush"
    assert vs.agent_slug("") == ""


def test_sessions_region():
    payload = {"abc": {"productId": "valorant", "launchConfiguration": {"arguments": [
        "-ares-deployment=eu", "-config-endpoint=https://shared.eu.a.pvp.net"]}}}
    assert vs.parse_sessions_region(payload) == ("eu", "eu")
    payload["abc"]["launchConfiguration"]["arguments"] = ["-ares-deployment=br"]
    assert vs.parse_sessions_region(payload) == ("br", "na")
    assert vs.parse_sessions_region({"x": {"productId": "riot_client"}}) is None
    assert vs.parse_sessions_region(None) is None


def test_pregame_and_coregame_agent():
    me, other = "me-puuid", "other"
    pre = {"AllyTeam": {"Players": [
        {"Subject": other, "CharacterID": "AAA", "CharacterSelectionState": "locked"},
        {"Subject": me, "CharacterID": "A3BFB853-43B2", "CharacterSelectionState": "selected"}]}}
    assert vs.parse_pregame_match(pre, me) == ("a3bfb853-43b2", "selected")
    pre["AllyTeam"]["Players"][1].update({"CharacterID": "", "CharacterSelectionState": ""})
    assert vs.parse_pregame_match(pre, me) == ("", "")
    assert vs.parse_pregame_match({"AllyTeam": {"Players": []}}, me) is None
    core = {"Players": [{"Subject": other, "CharacterID": "x"}, {"Subject": me, "CharacterID": "BBB"}]}
    assert vs.parse_coregame_match(core, me) == "bbb"
    assert vs.parse_coregame_match({}, me) == ""


def _recap_match():
    def pl(pu, team, agent, party, k, d, a, score, hs=5, bs=10, dmg=1500):
        return {"puuid": pu, "name": "Nom" + pu, "tag": "T" + pu, "team_id": team, "party_id": party,
                "agent": {"name": agent},
                "stats": {"kills": k, "deaths": d, "assists": a, "score": score, "headshots": hs,
                          "bodyshots": bs, "legshots": 0, "damage": {"dealt": dmg}}}
    players = [pl("me", "Red", "Reyna", "P1", 3, 1, 0, 900), pl("ami", "Red", "Sage", "P1", 0, 1, 2, 300),
               pl("x", "Red", "Omen", "P9", 0, 1, 0, 200),
               pl("e1", "Blue", "Jett", "P5", 1, 1, 0, 400), pl("e2", "Blue", "Sova", "P5", 0, 1, 0, 100),
               pl("e3", "Blue", "Neon", "P6", 1, 1, 0, 300)]
    def k(rnd, t, killer, victim, weapon="Vandal"):
        return {"round": rnd, "time_in_round_in_ms": t, "killer": {"puuid": killer},
                "victim": {"puuid": victim}, "weapon": {"name": weapon}}
    kills = [
        # manche 0 : ami et x meurent, tu restes seul contre 3 et tu fais un 3K → clutch 1v3
        k(0, 1000, "e1", "ami"), k(0, 2000, "e3", "x"), k(0, 3000, "me", "e1"),
        k(0, 4000, "me", "e2", "Sheriff"), k(0, 5000, "me", "e3"),
        # manche 1 : perdue
        k(1, 1500, "e1", "me"),
    ]
    rounds = [
        {"id": 0, "winning_team": "Red", "result": "Elimination", "ceremony": "CeremonyClutch",
         "stats": [{"player": {"puuid": "me"}, "economy": {"loadout_value": 3900, "weapon": {"name": "Vandal"}}},
                   {"player": {"puuid": "e1"}, "economy": {"loadout_value": 4700}}]},
        {"id": 1, "winning_team": "Blue", "result": "Bomb detonated", "ceremony": "",
         "stats": [{"player": {"puuid": "me"}, "economy": {"loadout_value": 1200}}]},
    ]
    return {"metadata": {"match_id": "m1", "map": {"name": "Ascent"}, "queue": {"id": "competitive"},
                         "game_length_in_ms": 1800000, "started_at": "2026-11-24T16:00:00Z"},
            "players": players, "kills": kills, "rounds": rounds,
            "teams": [{"team_id": "Red", "won": False, "rounds": {"won": 1, "lost": 1}},
                      {"team_id": "Blue", "won": False, "rounds": {"won": 1, "lost": 1}}]}


def test_match_recap():
    r = vs.parse_match_recap(_recap_match(), "me")
    assert r["result"] == "draw" and r["map"] == "Ascent" and r["mode"] == "Compétition"
    me = r["me"]
    assert me["agent"] == "Reyna" and me["kills"] == 3 and me["fb"] == 0 and me["fd"] == 1
    assert me["clutches"] == [{"round": 1, "vs": 3}]
    assert me["multis"]["3K"] == 1 and me["best_round"] == {"n": 1, "kills": 3}
    assert me["weapons"][0] == ("Vandal", 2)
    assert [x["kind"] for x in r["rounds"]] == ["elim", "spike"]
    assert r["rounds"][0]["ceremony"] == "Clutch" and r["rounds"][0]["eco_ally"] == 3900
    assert r["rounds"][0]["eco_enemy"] == 4700 and r["rounds"][0]["weapon"] == "Vandal"
    names = {p["agent"]: p["name"] for p in r["players"]}
    # Pseudos : toi et ton groupe seulement, jamais les autres (incognito respecté)
    assert names["Reyna"] == "Nomme" and names["Sage"] == "Nomami"
    assert names["Omen"] == "" and names["Jett"] == "" and names["Neon"] == ""
    assert r["players"][0]["team"] == "ally" and r["players"][-1]["team"] == "enemy"
    assert any(p.get("mvp_match") for p in r["players"])
    assert vs.parse_match_recap(_recap_match(), "inconnu") is None


def test_spike_death_is_not_a_kill():
    m = _recap_match()
    # manche 1 : tu meurs de ta propre spike (Riot te met comme ton propre tueur), et un allié tué par un allié
    m["kills"] += [{"round": 1, "time_in_round_in_ms": 90000, "killer": {"puuid": "me"}, "victim": {"puuid": "me"},
                    "weapon": {"name": None}},
                   {"round": 1, "time_in_round_in_ms": 500, "killer": {"puuid": "x"}, "victim": {"puuid": "ami"},
                    "weapon": {"name": "Vandal"}}]
    r = vs.parse_match_recap(m, "me")
    me = r["me"]
    assert r["rounds"][1]["my_kills"] == 0
    assert dict(me["weapons"]) == {"Vandal": 2, "Sheriff": 1}
    assert me["multis"]["3K"] == 1 and me["best_round"] == {"n": 1, "kills": 3}
    d = vs.detail_from_v4(m, "me")
    assert sum(d["weapons"].values()) == 3 and "Capacité" not in d["weapons"] and d["v"] == vs.DETAIL_VERSION
    team_of = {"me": "Red", "ami": "Red", "e1": "Blue"}
    assert vs.is_real_kill({"killer": {"puuid": "me"}, "victim": {"puuid": "e1"}}, team_of)
    assert not vs.is_real_kill({"killer": {"puuid": "me"}, "victim": {"puuid": "me"}}, team_of)
    assert not vs.is_real_kill({"killer": {}, "victim": {"puuid": "me"}}, team_of)
    assert not vs.is_real_kill({"killer": {"puuid": "me"}, "victim": {"puuid": "ami"}}, team_of)


def test_perf_score():
    avg = vs.perf_score({"kills": 14.4, "deaths": 14.4, "assists": 5.2, "adr": 135, "kast": 14.4,
                         "fb": 2, "fd": 2, "multi_pts": 1}, 20, 0.5)
    assert 470 <= avg["score"] <= 530 and avg["parts"]["combat"] == 50
    top = vs.perf_score({"kills": 23, "deaths": 7, "assists": 3, "adr": 238, "kast": 13,
                         "fb": 4, "fd": 2, "multi_pts": 6, "clutch_pts": 0.5}, 16, 13 / 16)
    low = vs.perf_score({"kills": 2, "deaths": 9, "assists": 1, "adr": 29, "kast": 7, "fb": 0, "fd": 1}, 16, 3 / 16)
    assert top["score"] > 800 and top["grade"] in ("S", "A+") and low["score"] < 300 and low["grade"] == "D"
    assert vs.perf_score({}, 0)["score"] >= 0
    r = vs.parse_match_recap(_recap_match(), "me")
    me = r["me"]
    assert 0 <= me["perf"] <= 1000 and me["grade"] and me["perf_rank"] == 1 and me["lobby"] == 6
    assert set(me["perf_parts"]) == set(vs.PERF_WEIGHTS)
    assert sorted(p["perf_rank"] for p in r["players"]) == list(range(1, 7))
    assert me["clutches"] == [{"round": 1, "vs": 3}] and me["kast"] == 50
    lst = vs.parse_matches({"data": [_recap_match()]}, "me")
    assert lst[0]["perf"] == me["perf"] and lst[0]["grade"] == me["grade"] and lst[0]["perf_rank"] == 1 and lst[0]["lobby"] == 6


def test_merge_prefers_newer_detail():
    old = {"id": "m", "at": "2026", "dmg": 1, "dmg_rcv": 1, "season_id": "s", "detail": {"weapons": {"Capacité": 1}}}
    new = {"id": "m", "at": "2026", "dmg": 1, "dmg_rcv": 1, "season_id": "s", "detail": {"v": 3, "weapons": {}}}
    assert vs.merge_rows([old], [new])[0]["detail"]["v"] == 3
    assert vs.merge_rows([new], [old])[0]["detail"]["v"] == 3


def test_pregame_full_and_coregame_full():
    pre = {"AllyTeam": {"TeamID": "Red", "Players": [
        {"Subject": "a", "CharacterID": "X", "CharacterSelectionState": "locked",
         "PlayerIdentity": {"AccountLevel": 80, "HideAccountLevel": True}},
        {"Subject": "me", "CharacterID": "Y", "CharacterSelectionState": "selected",
         "PlayerIdentity": {"AccountLevel": 459}}]},
        "PhaseTimeRemainingNS": 42_000_000_000, "EnemyTeamLockCount": 3, "EnemyTeamSize": 5, "IsRanked": True}
    f = vs.parse_pregame_full(pre, "me", {"me"})
    assert f["side"] == "attack" and f["phase_left"] == 42.0 and f["enemy_locks"] == 3 and f["ranked"] is True
    assert f["team"][0]["self"] and f["team"][0]["level"] == 459 and f["team"][1]["level"] is None
    core = {"Players": [{"Subject": "me", "TeamID": "Blue", "CharacterID": "A", "PlayerIdentity": {"AccountLevel": 1}},
                        {"Subject": "e", "TeamID": "Red", "CharacterID": "B", "PlayerIdentity": {}},
                        {"Subject": "c", "TeamID": "Red", "CharacterID": "", "IsCoach": True}],
            "MatchmakingData": {"QueueID": "unrated", "IsRanked": False}}
    c = vs.parse_coregame_full(core, "me")
    assert c["side"] == "defense" and c["ranked"] is False and len(c["players"]) == 2
    assert c["players"][0]["team"] == "ally" and c["players"][1]["team"] == "enemy"


def test_party():
    def pres(pu, party, tier, name):
        return {"puuid": pu, "product": "valorant", "game_name": name, "game_tag": "EUW",
                "private": _b64({"partyPresenceData": {"partyId": party},
                                 "playerPresenceData": {"competitiveTier": tier, "accountLevel": 50}})}
    rows, ids = vs.parse_party([pres("x", "P1", 14, "Pote"), pres("me", "P1", 13, "Salt"),
                                pres("z", "P2", 20, "Inconnu")], "me")
    assert [r["name"] for r in rows] == ["Salt", "Pote"] and ids == {"me", "x"}
    assert rows[1]["tier"] == "Or 3"

def _stored(i, agent, mp, team, red, blue, k=15, d=12, mode="competitive", tier=13):
    return {"meta": {"id": f"m{i}", "map": {"name": mp}, "mode": mode, "started_at": f"2026-11-{10 + i:02d}T19:00:00Z",
                     "season": {"short": "e9a3"}},
            "stats": {"puuid": "me", "team": team, "character": {"name": agent}, "tier": tier,
                      "score": 3000, "kills": k, "deaths": d, "assists": 4,
                      "shots": {"head": 10, "body": 30, "leg": 0}, "damage": {"made": 2600}},
            "teams": {"red": red, "blue": blue}}


def test_stored_stats():
    data = [_stored(0, "Reyna", "Ascent", "Red", 13, 7), _stored(1, "Reyna", "Ascent", "Blue", 5, 13),
            _stored(2, "Reyna", "Bind", "Red", 13, 11), _stored(3, "Jett", "Bind", "Red", 9, 13),
            _stored(4, "Jett", "Ascent", "Blue", 13, 10, mode="unrated"), _stored(5, "Sage", "Lotus", "Red", 4, 13),
            {"meta": {}, "stats": {"puuid": "autre"}, "teams": {"red": 1, "blue": 2}}]
    rows = vs.parse_stored({"data": data}, "me")
    assert len(rows) == 6 and rows[0]["map"] == "Ascent" and rows[0]["rw"] == 13
    assert rows[1]["rw"] == 13 and rows[1]["rl"] == 5          # équipe bleue : 13 manches à 5
    s = vs.aggregate_stats(rows, min_games=2)
    assert s["games"] == 6 and s["wins"] == 3 and s["winrate"] == 50       # m4 : bleu 10 manches à 13, perdu
    assert s["mains"][0]["name"] == "Reyna" and s["mains"][0]["games"] == 3 and s["mains"][0]["winrate"] == 100
    assert [a["name"] for a in s["best_agents"]] == ["Reyna", "Jett"]
    assert s["best_maps"][0]["name"] == "Ascent" and s["best_maps"][0]["winrate"] == 67
    assert all(m["games"] >= 2 for m in s["best_maps"] + s["worst_maps"])
    assert not set(m["name"] for m in s["best_maps"]) & set(m["name"] for m in s["worst_maps"])
    assert s["records"]["win_streak"] == 3 and s["records"]["loss_streak"] == 3 and s["hs"] == 25 and s["acs"] > 0
    assert s["rank_history"] == [13, 13, 13, 13, 13]
    assert vs.aggregate_stats([])["games"] == 0


def test_build_stats_seasons():
    rows = vs.parse_stored({"data": [_stored(0, "Reyna", "Ascent", "Red", 13, 7), _stored(1, "Jett", "Bind", "Red", 13, 9, mode="unrated"),
                                     _stored(2, "Sage", "Lotus", "Red", 5, 13), _stored(3, "Sage", "Lotus", "Red", 13, 5)]}, "me")
    rows[0]["season"] = "e9a2"                          # le plus ancien appartient à la saison précédente
    b = vs.build_stats(rows)
    assert b["season"] == "e9a3"
    assert b["all"]["games"] == 4 and b["competitive"]["games"] == 3
    assert b["season_all"]["games"] == 3 and b["season_competitive"]["games"] == 2
    assert vs.build_stats([])["season"] == ""


def test_current_act_and_season_fallback():
    seasons = [{"uuid": "EP9", "displayName": "EPISODE 9", "type": None},
               {"uuid": "A2", "displayName": "ACT II", "type": "EAresSeasonType::Act", "parentUuid": "EP9",
                "startTime": "2026-08-01T00:00:00Z", "endTime": "2026-10-15T00:00:00Z"},
               {"uuid": "A3", "displayName": "ACT III", "type": "EAresSeasonType::Act", "parentUuid": "EP9",
                "startTime": "2026-10-15T00:00:00Z", "endTime": "2027-01-07T00:00:00Z"}]
    act = vs.pick_current_act(seasons, "2026-11-25T10:00:00Z")
    assert act == {"id": "a3", "start": "2026-10-15T00:00:00Z", "label": "Episode 9 · Act III"}
    assert vs.pick_current_act(seasons, "2030-01-01T00:00:00Z") is None
    # Saison absente des matchs : on prend les matchs depuis le début de l'acte
    data = [_stored(i, "Reyna", "Ascent", "Red", 13, 7) for i in range(4)]
    for m in data:
        m["meta"]["season"] = {}
    rows = vs.parse_stored({"data": data}, "me")
    b = vs.build_stats(rows, {"id": "a3", "start": "2026-11-12T00:00:00Z", "label": "Episode 9 · ACT III"})
    assert b["v"] == vs.STATS_VERSION and b["season_label"] == "Episode 9 · ACT III"
    assert b["season_all"]["games"] == 2 and b["all"]["games"] == 4
    # Saison donnée par son uuid dans les matchs : on filtre par uuid
    for m in data:
        m["meta"]["season"] = {"id": "A3"}
    data[0]["meta"]["season"] = {"id": "A2"}
    b = vs.build_stats(vs.parse_stored({"data": data}, "me"), {"id": "a3", "start": "2026-10-15T00:00:00Z", "label": "X"})
    assert b["season_all"]["games"] == 3
    # Sans valorant-api : saison du dernier match
    b = vs.build_stats(vs.parse_stored({"data": [_stored(0, "Sage", "Bind", "Red", 13, 2)]}, "me"))
    assert b["season"] == "e9a3" and b["season_all"]["games"] == 1


def _v4(i, mode="competitive", won=13, lost=7, season="A3"):
    return {"metadata": {"match_id": f"v{i}", "started_at": f"2026-11-{1 + i % 28:02d}T20:00:{i % 60:02d}Z",
                         "map": {"name": "Ascent"}, "queue": {"id": mode}, "season": {"id": season, "short": "e9a3"},
                         "is_completed": True},
            "players": [{"puuid": "me", "team_id": "Red", "agent": {"name": "Hush"}, "tier": {"id": 13},
                         "stats": {"kills": 20, "deaths": 15, "assists": 3, "score": 4200, "headshots": 10,
                                   "bodyshots": 30, "legshots": 2, "damage": {"dealt": 3000}}}],
            "teams": [{"team_id": "Red", "rounds": {"won": won, "lost": lost}}, {"team_id": "Blue", "rounds": {"won": lost, "lost": won}}]}


def test_row_from_v4_and_merge():
    r = vs.row_from_v4(_v4(1), "me")
    assert r["id"] == "v1" and r["mode"] == "competitive" and r["agent"] == "Hush" and r["rw"] == 13
    assert r["season_id"] == "a3" and r["dmg"] == 3000 and r["tier"] == 13
    assert vs.row_from_v4(_v4(1), "autre") is None
    stored = vs.parse_stored({"data": [_stored(0, "Reyna", "Bind", "Red", 13, 7)]}, "me")
    same = dict(stored[0], id="v1")                      # le même match vu des deux côtés
    rows = vs.merge_rows([same], [r], [None, {"id": None}])
    assert len(rows) == 1 and rows[0]["season_id"] == "a3"
    assert len(vs.merge_rows(stored, [r])) == 2


def test_backfill_with_fake_henrik(tmp_path=None):
    import tempfile, pathlib
    d = pathlib.Path(tempfile.mkdtemp())
    old_path, old_get, old_sleep, old_act = vs.HISTORY_PATH, vs._henrik_get, vs.time.sleep, vs._current_act
    calls = []

    def fake_get(path, params=None):
        calls.append(dict(params or {}))
        start = (params or {}).get("start", 0)
        n = 25 if (params or {}).get("mode") == "competitive" else 12
        return {"data": [_v4(i, (params or {}).get("mode") or "unrated") for i in range(start, min(n, start + 10))]}
    try:
        vs.HISTORY_PATH = d / "h.json"
        vs._henrik_get, vs._current_act = fake_get, (lambda: None)
        vs.time.sleep = lambda s: None
        vs._history.update({"puuid": None, "rows": {}, "backfill_at": 0.0})
        vs._hist_loaded = False
        vs._stored_rows = []
        vs._backfill("eu", "pc", "me")
        rows = vs._hist_rows()
        assert len(rows) == 25                         # 25 compétitifs ; les « tous modes » ont les mêmes ids
        assert [c.get("start") for c in calls][:3] == [0, 10, 20]
        saved = vs.json.loads((d / "h.json").read_text(encoding="utf-8"))
        assert saved["puuid"] == "me" and len(saved["rows"]) == 25 and saved["backfill_at"] > 0
        st = vs._state["stats"]
        assert st["sources"]["local"] == 25 and st["all"]["games"] == 25
    finally:
        vs.HISTORY_PATH, vs._henrik_get, vs.time.sleep, vs._current_act = old_path, old_get, old_sleep, old_act
        vs._history.update({"puuid": None, "rows": {}, "backfill_at": 0.0})
        vs._hist_loaded = False


def _detail_match():
    pl = lambda pu, team, party, name: {"puuid": pu, "team_id": team, "party_id": party, "name": name,
                                         "agent": {"name": "Hush"}, "stats": {}}
    players = [pl("me", "Red", "P", "Salt"), pl("ami", "Red", "P", "Pote"), pl("x", "Red", "Q", "Inconnu"),
               pl("e1", "Blue", "B", "A"), pl("e2", "Blue", "B", "B")]
    k = lambda rnd, t, ki, vi, w="Vandal", ass=(): {"round": rnd, "time_in_round_in_ms": t, "killer": {"puuid": ki},
                                                  "victim": {"puuid": vi}, "weapon": {"name": w},
                                                  "assistants": [{"puuid": a} for a in ass]}
    kills = [k(0, 1000, "me", "e1", "Ghost"), k(0, 2000, "e2", "ami"), k(0, 3000, "e2", "x"), k(0, 4000, "me", "e2", "Ghost"),
             k(1, 1000, "e1", "me"), k(1, 3000, "ami", "e1"),
             k(12, 500, "e1", "ami", ass=()), k(12, 900, "x", "e1", ass=("me",))]
    eco = lambda v: [{"player": {"puuid": "me"}, "economy": {"loadout_value": v}}]
    rounds = [{"id": 0, "winning_team": "Red", "stats": eco(800), "plant": {"player": {"puuid": "me"}, "round_time_in_ms": 2500}},
              {"id": 1, "winning_team": "Blue", "stats": eco(1000)},
              {"id": 2, "winning_team": "Red", "stats": eco(4700)}] + \
             [{"id": i, "winning_team": "Blue", "stats": eco(3000)} for i in range(3, 12)] + \
             [{"id": 12, "winning_team": "Red", "stats": eco(800), "defuse": {"player": {"puuid": "me"}}}]
    return {"metadata": {"match_id": "d1", "queue": {"id": "competitive"}}, "players": players,
            "kills": kills, "rounds": rounds}


def test_detail_from_v4():
    d = vs.detail_from_v4(_detail_match(), "me")
    assert d["rounds"] == 13 and d["fb"] == 1 and d["fd"] == 1
    assert d["clutch"] == {"1": 1}                                  # seul contre e2 en manche 1, manche gagnée
    assert d["clutch_try"] == {"1": 1} and d["v"] == vs.DETAIL_VERSION == 7
    assert d["weapons"] == {"Ghost": 2} and d["plants"] == 1 and d["defuses"] == 1
    assert d["pistol"] == [2, 2]                                     # manches 1 et 13 gagnées
    assert d["sides"]["atk"] == [2, 12] and d["sides"]["def"] == [1, 1]   # rouge attaque 12 manches puis défend
    assert d["eco"]["eco"] == [0, 1, 0] and d["eco"]["full"] == [1, 1, 0] and d["eco"]["force"] == [0, 9, 0]
    # KAST : M1 kills, M2 mort vengée en 2 s (échange), M3 à M12 survie, M13 assist → 13 / 13
    assert d["kast"] == 13
    assert d["mates"] == ["Pote"]
    # Suite des manches : M1 gagnée, M2 perdue, M3 gagnée, M4 à M12 perdues, M13 gagnée ; rouge part en attaque
    assert d["seq"] == "VDV" + "D" * 9 + "V" and d["start"] == "atk" and len(d["ends"]) == 13
    assert d["eco_us"][:3] == [8, 10, 47] and d["eco_them"][:3] == [0, 0, 0]
    # Chronologie : M1 = e1 meurt (1 s), ami meurt (2 s), spike posée (2,5 s), x meurt (3 s), e2 meurt (4 s)
    assert d["tl"][0] == "k10d20p25d30k40" and d["tl"][1] == "d10k30" and d["tl"][2] == ""
    assert len(d["tl"]) == 13 and len(d["rem_us"]) == 13 and d["rem_them"][0] == 0
    assert vs.detail_from_v4(_detail_match(), "personne") is None
    assert d["deaths"] == []                                         # ce match d'essai n'a aucune position


def test_kill_positions():
    # Forme HenrikDev v4 (les deux écritures de player_locations), ancienne forme, et positions absentes
    k = {"killer": {"puuid": "e1"}, "victim": {"puuid": "me"}, "location": {"x": 1200.4, "y": -3400.6},
         "player_locations": [{"puuid": "me", "location": {"x": 1, "y": 2}},
                              {"player": {"puuid": "e1"}, "location": {"x": 5000, "y": -100}}]}
    assert vs.kill_positions(k) == ([1200, -3401], [5000, -100])
    flat = dict(k, player_locations=[{"puuid": "e1", "location": {"x": 7, "y": 8}}])
    assert vs.kill_positions(flat) == ([1200, -3401], [7, 8])
    old = {"killer": {"puuid": "e1"}, "victim": {"puuid": "me"}, "victim_death_location": {"x": 10, "y": 20},
           "player_locations_on_kill": [{"player_puuid": "e1", "location": {"x": 30, "y": 40}}]}
    assert vs.kill_positions(old) == ([10, 20], [30, 40])
    assert vs.kill_positions({"killer": {"puuid": "me"}, "victim": {"puuid": "me"}, "location": {"x": 5, "y": 6},
                              "player_locations": [{"puuid": "me", "location": {"x": 5, "y": 6}}]}) == ([5, 6], None)   # spike
    assert vs.kill_positions({"killer": {"puuid": "e1"}, "victim": {"puuid": "me"}}) == (None, None)
    assert vs.kill_positions({"location": {"x": 0, "y": 0}}) == (None, None)       # 0, 0 = position absente
    assert vs.kill_positions({"location": {"x": "abc"}, "player_locations": ["x", None]}) == (None, None)


def test_detail_deaths():
    m = _detail_match()
    loc = lambda x, y: {"x": x, "y": y}
    for k in m["kills"]:
        if k["victim"]["puuid"] == "me":                            # manche 2 (id 1), tué par e1 à 1 s
            k["location"] = loc(1500, -2500)
            k["player_locations"] = [{"puuid": "e1", "location": loc(3000, -2000)}, {"puuid": "me", "location": loc(1500, -2500)}]
    m["kills"].append({"round": 12, "time_in_round_in_ms": 45000, "killer": {"puuid": "me"}, "victim": {"puuid": "me"},
                       "weapon": {"name": None}, "assistants": [], "location": loc(-800, 400)})   # mort à la spike, en défense
    m["kills"].append({"round": 3, "time_in_round_in_ms": 9000, "killer": {"puuid": "e2"}, "victim": {"puuid": "me"},
                       "weapon": {"name": "Operator"}, "assistants": []})                          # sans position : ignorée
    d = vs.detail_from_v4(m, "me")
    assert d["deaths"] == [[2, 10, "atk", 1500, -2500, 3000, -2000, 1, "Vandal"],
                           [13, 450, "def", -800, 400, None, None, 0, "Spike"]]
    assert d["fd"] == 2 and d["v"] == 7
    row = vs.row_from_v4(dict(m, teams=[{"team_id": "Red", "rounds": {"won": 4, "lost": 9}}]), "me")
    assert row["detail"]["deaths"] == d["deaths"]
    # Un match déjà gardé en version 6 est remplacé par sa version 7 (rattrapage)
    old_row = dict(row, detail=dict(d, v=6, deaths=None))
    merged = vs.merge_rows([old_row], [row])
    assert merged[0]["detail"]["v"] == 7 and len(merged[0]["detail"]["deaths"]) == 2


def test_extra_stats():
    base = vs.parse_stored({"data": [_stored(i, "Hush" if i % 2 else "Reyna", "Ascent" if i < 4 else "Bind", "Red",
                                             13 if i % 3 else 14, 11 if i % 3 else 12) for i in range(6)]}, "me")
    for r in base:
        r["dmg_rcv"] = 2000
        r["detail"] = vs.detail_from_v4(_detail_match(), "me")
    s = vs.aggregate_stats(base, min_games=2, roles={"Hush": "Duelliste", "Reyna": "Duelliste"})
    assert s["roles"][0]["role"] == "Duelliste" and s["roles"][0]["games"] == 6
    assert s["game_types"]["close"]["games"] == 6 and s["game_types"]["overtime"]["games"] == 2
    assert s["damage"]["ddelta"] == round((6 * 2600 - 6 * 2000) / sum(r["rw"] + r["rl"] for r in base))
    assert s["combos"]["best"][0]["games"] >= 2
    assert s["detail_games"] == 6 and s["duels"]["fb"] == 6 and s["duels"]["clutches"] == 6
    assert s["kast"] == 100 and s["sides"]["pistol"] == 100 and s["weapons"][0]["name"] == "Ghost"
    assert s["party"]["group"]["games"] == 6 and s["party"]["mates"][0]["name"] == "Pote"


def test_stats_standard_modes_only():
    rows = vs.parse_stored({"data": [_stored(0, "Reyna", "Ascent", "Red", 13, 7), _stored(1, "Reyna", "Bind", "Red", 7, 13),
                                     _stored(2, "Jett", "Ascent", "Red", 13, 13)]}, "me")
    dm = dict(rows[0], id="dm", mode="deathmatch", map="District", agent="Jett", rw=40, rl=0, k=40,
              detail={"rounds": 1, "multis": {"3K": 0, "4K": 0, "ACE": 1}, "fb": 0, "fd": 0})
    gauntlet = dict(rows[0], id="g", mode="abilitydraftarena", map="Gauntlet", agent="Unknown", rw=0, rl=15, score=9000)
    sk = dict(rows[0], id="sk", mode="skirmish_2v2", map="Skirmish C", dmg=0)
    s = vs.aggregate_stats(rows + [dm, gauntlet, sk], min_games=1)
    assert s["games"] == 3 and s["other_games"] == 3
    assert s["wins"] == 1 and s["losses"] == 1 and s["winrate"] == 50          # le nul ne compte pas
    names = {m["name"] for m in s["best_maps"] + s["worst_maps"]}
    assert not names & {"District", "Gauntlet", "Skirmish C"}
    assert s["records"]["acs"]["agent"] != "Unknown" and s["records"]["kills"]["value"] == 15
    assert vs.aggregate_stats([dm, sk])["games"] == 0


def test_prudent_ranking_and_gaps():
    assert vs._prudent(1, 0) < vs._prudent(6, 2) and vs._prudent(0, 0) == 50
    assert vs._margin(0, 0) is None and vs._margin(50, 50) == 10 and vs._margin(5, 5) == 31
    assert vs._wr(3, 1) == 75 and vs._wr(0, 0) is None
    assert vs._gap([30, 10], [20, 20]) == {"diff": 25, "sig": True}
    assert vs._gap([3, 1], [2, 2]) == {"diff": 25, "sig": False}            # trop peu de matchs
    assert vs._gap([22, 20], [20, 22])["sig"] is False                      # écart trop petit
    data = [_stored(0, "Skye", "Icebox", "Red", 13, 2)] + [_stored(1 + i, "Omen", "Bind", "Red", 13 if i < 6 else 2, 13 if i >= 6 else 2)
                                                            for i in range(8)]
    s = vs.aggregate_stats(vs.parse_stored({"data": data}, "me"), min_games=1)
    assert s["best_agents"][0]["name"] == "Omen"                             # 6 sur 8 passe devant 1 sur 1
    assert s["best_maps"][0]["name"] == "Bind" and "score" in s["best_maps"][0] and "margin" in s["best_maps"][0]


def test_stats_duels_economy_form_elo():
    base = vs.parse_stored({"data": [_stored(i % 28, "Hush" if i % 2 else "Reyna", "Ascent", "Red", 13 if i % 3 else 5, 8 if i % 3 else 13)
                                     for i in range(40)]}, "me")
    for i, r in enumerate(base):
        r["id"] = f"m{i}"
        r["at"] = f"2026-10-{1 + i % 28:02d}T{10 + i // 28:02d}:00:00Z"
        r["detail"] = vs.detail_from_v4(_detail_match(), "me")
    base.sort(key=lambda r: r["at"])
    elo = [{"at": "2026-09-01T00:00:00Z", "elo": 900}] + [{"at": r["at"], "elo": 900 + 10 * i} for i, r in enumerate(base)]
    s = vs.aggregate_stats(base, min_games=2, elo=elo)
    du = s["duels"]
    assert du["fb_pct"] == round(100 * 40 / (13 * 40), 1) and du["fd_pct"] == du["fb_pct"]
    assert du["clutch_try"] == {"1": {"won": 1 * 40, "tried": 40, "rate": 100}} and du["clutch_try_games"] == 40
    assert [a["name"] for a in s["duels_agents"]] and s["duels_agents"][0]["fd_pct"] == round(100 / 13, 1)
    te = s["team_economy"]
    assert te["games"] == 40 and te["after_pistol"]["won"]["rounds"] == 40     # M13 est la dernière : seule M2 compte
    assert te["after_pistol"]["won"]["winrate"] == 0                          # M1 gagnée, M2 perdue
    assert te["eco"]["rounds"] == 40 * 11                                    # équipement < 7 500 hors pistolets
    f = s["form"]
    assert f["games"] == 20 and f["diff_wr"] == f["winrate"] - s["winrate"]
    assert s["elo_history"][0] == 900 and len(s["elo_history"]) == 40          # le point d'avant la période est exclu
    assert vs.aggregate_stats(base[:10], min_games=2)["form"] is None          # moins de 40 matchs : pas de forme


def test_elo_parsers():
    riot = {"Matches": [{"MatchID": "a", "MatchStartTime": 1795880000000, "TierAfterUpdate": 12, "RankedRatingAfterUpdate": 82,
                         "RankedRatingEarned": -18},
                        {"MatchID": "b", "MatchStartTime": 1795870000000, "TierAfterUpdate": 0, "RankedRatingAfterUpdate": 0}]}
    r = vs.parse_comp_updates(riot)
    assert r == [{"id": "a", "at": vs._iso_ms(1795880000000), "elo": 982, "earned": -18}]
    hen = {"data": [{"match_id": "c", "elo": 1001, "mmr_change_to_last_game": 21, "date_raw": 1795880000},
                    {"match_id": "d", "currenttier": 13, "ranking_in_tier": 5, "date_raw": 1795870000}, {"elo": 5}]}
    h = vs.parse_mmr_history(hen)
    assert [x["elo"] for x in h] == [1001, 1005] and h[0]["at"].endswith("Z") and h[0]["earned"] == 21
    assert vs.elo_of(3, 0) == 0 and vs.elo_of(0, 50) is None and vs.elo_of(None, 1) is None
    assert vs.parse_comp_updates(None) == [] and vs.parse_mmr_history({}) == []


def test_map_report():
    import datetime as dt
    data = [_stored(0, "Reyna", "Ascent", "Red", 13, 7), _stored(1, "Reyna", "Ascent", "Red", 13, 9),
            _stored(2, "Omen", "Ascent", "Red", 5, 13), _stored(3, "Omen", "Bind", "Red", 13, 5),
            _stored(4, "Jett", "Ascent", "Red", 13, 11, mode="unrated"), _stored(5, "Sage", "Ascent", "Red", 4, 13)]
    rows = vs.parse_stored({"data": data}, "me")
    roles = {"Reyna": "Duelliste", "Jett": "Duelliste", "Omen": "Contrôleur", "Sage": "Sentinelle"}
    r = vs.map_report(rows, "Ascent", roles, competitive=True)
    assert r["scope"] == "Compétition" and r["games"] == 4 and r["wins"] == 2 and r["winrate"] == 50
    assert r["agents"][0]["name"] == "Reyna" and r["agents"][0]["role"] == "Duelliste"
    assert r["recent"][-1]["res"] == "D" and r["recent"][-1]["score"] == "4-13"
    assert r["tip"] and r["overall"]["games"] == 5 and r["map_rank"] == 1 and r["maps_ranked"] == 1
    assert r["form"]["streak"] == 1 and r["form"]["streak_kind"] == "D" and len(r["form"]["last"]) == 6
    today = vs._local_date(rows[-1]["at"])
    assert vs.map_report(rows, "Ascent", roles, today=today)["form"]["today"]["games"] >= 1
    b = vs.map_report(rows, "Bind", roles, competitive=True)            # 1 seul match classé : repli tous modes
    assert b["scope"] == "Tous les modes" and b["games"] == 1 and b["tip"]
    assert vs.map_report(rows, "", roles) is None
    assert vs.map_report(rows, "Inconnue", roles)["games"] == 0


def _tip_row(i, agent, mp, win, fb=1, fd=1, mates=(), at=None, mode="competitive", pistol=(1, 2), force=(1, 4)):
    return {"id": f"t{i}", "at": at or f"2026-10-{1 + i % 28:02d}T{10 + i // 28:02d}:00:00Z", "mode": mode, "map": mp,
            "agent": agent, "season": "", "season_id": "", "tier": 13, "k": 15, "d": 15, "a": 3, "score": 3000,
            "dmg": 2500, "dmg_rcv": 2500, "head": 5, "body": 20, "leg": 0, "rw": 13 if win else 8, "rl": 8 if win else 13,
            "detail": {"v": 3, "rounds": 21, "fb": fb, "fd": fd, "mates": list(mates), "pistol": list(pistol),
                       "sides": {"atk": [6, 12], "def": [7, 9]} if win else {"atk": [3, 12], "def": [5, 9]},
                       "eco": {"eco": [0, 2, 0], "force": list(force), "full": [6, 10, 8]}}}


def test_trend_stats():
    """Tendance du tir : courbe glissante sur 10 matchs, les 20 derniers contre ceux d'avant (40 au plus) ;
    « net » seulement au-delà de la marge d'erreur."""
    import random
    rnd = random.Random(4)

    def rows(n, kills, head=lambda i: 5):
        return [{**_tip_row(i, "Reyna", "Ascent", i % 2 == 0), "k": kills(i), "d": 15, "score": 21 * (150 + 10 * kills(i)),
                 "head": head(i), "body": 20, "detail": None} for i in range(n)]
    up = vs.trend_stats(rows(70, lambda i: 12 if i < 50 else 20))             # 20 derniers bien meilleurs
    kd = up["kd"]
    assert up["n"] == 20 and up["before_n"] == 40 and len(kd["serie"]) == 60
    assert kd["recent"] == round(20 / 15, 2) and kd["before"] == round(12 / 15, 2) and kd["net"]
    assert up["acs"]["diff"] == 80 and up["acs"]["net"]
    assert kd["serie"][0] == round(12 / 15, 2) and kd["serie"][-1] == round(20 / 15, 2)
    assert kd["marge"] == 0.0 and up["acs"]["marge"] == 0                     # aucun écart d'un match à l'autre
    m = up["matchs"]
    assert len(m) == 60 and m[-1]["kd"] == round(20 / 15, 2) and m[-1]["acs"] == 350.0 and m[-1]["res"] in "VDN"
    assert set(m[0]) == {"at", "agent", "map", "res", "k", "d", "kd", "acs", "hs"}
    flat = vs.trend_stats(rows(60, lambda i: rnd.randint(8, 22)))           # du bruit : rien de net
    assert flat["kd"]["recent"] is not None and not flat["kd"]["net"] and not flat["acs"]["net"]
    assert flat["kd"]["marge"] > abs(flat["kd"]["diff"]) - 0.05
    few = vs.trend_stats(rows(25, lambda i: 15))                            # moins de 40 matchs : la courbe seule
    assert few["before_n"] == 0 and few["kd"]["recent"] is None and len(few["kd"]["serie"]) == 16
    assert vs.trend_stats(rows(8, lambda i: 15))["kd"]["serie"] == []        # trop court pour une courbe
    assert few["kd"]["marge"] is None and len(few["matchs"]) == 25
    nohs = vs.trend_stats([{**r, "head": 0, "body": 0, "leg": 0} for r in rows(45, lambda i: 15)])
    assert nohs["hs"]["serie"] == [] and nohs["hs"]["recent"] is None       # pas de tirs connus : pas de headshots
    hs = vs.trend_stats(rows(45, lambda i: 15, head=lambda i: 2 if i < 25 else 10))
    assert hs["before_n"] == 25 and hs["hs"]["recent"] == round(100 * 10 / 30) and hs["hs"]["net"]
    assert vs.aggregate_stats(rows(45, lambda i: 15), min_games=2)["trend"]["kd"]["recent"] == 1.0


def test_pregame_tips():
    roles = {"Reyna": "Duelliste", "Jett": "Duelliste", "Phoenix": "Duelliste", "Omen": "Contrôleur",
             "Sova": "Initiateur", "Killjoy": "Sentinelle", "Veto": "Sentinelle"}
    rows = ([_tip_row(i, "Reyna", "Haven", i % 4 == 0, fb=1, fd=4) for i in range(8)]          # 2 V sur 8 ici
            + [_tip_row(10 + i, "Phoenix", "Haven", i % 4 != 0) for i in range(8)]             # 6 V sur 8 ici
            + [_tip_row(20 + i, "Omen", "Bind", i % 3 != 0) for i in range(9)]
            + [_tip_row(30 + i, "Reyna", "Ascent", i % 2 == 0, fb=1, fd=4) for i in range(10)]
            + [_tip_row(50 + i, "Jett", "Skirmish A", True, mode="skirmish_2v2") for i in range(20)])
    rep = vs.map_report(rows, "Haven", roles, competitive=True)
    assert rep["overall"]["games"] == 35                      # les escarmouches 2v2 ne comptent pas
    rep["role_of"] = roles
    ctx = vs.tips_context(rows, "Haven", True)
    team = [{"agent": "Reyna", "self": True}, {"agent": "Jett"}, {"agent": "Sova"}, {"agent": "Killjoy"}]
    live = {"state": "PREGAME", "agent": "Reyna", "agent_state": "selected", "team": team, "side": "defense"}
    tips = vs.pregame_tips(rep, ctx, live, now=vs._ts("2026-12-20T12:00:00Z"))
    ks = [t["k"] for t in tips]
    assert 1 <= len(tips) <= 5 and ks[0] == "Compo" and "Omen" in tips[0]["t"] and "contrôleur" in tips[0]["t"]
    agent = next(t for t in tips if t["k"] == "Ton agent")
    assert "Phoenix" in agent["t"] and "2 V sur 8" in agent["t"] and agent["cls"] == "bad"
    assert "Duels" in ks and "premières morts" in next(t for t in tips if t["k"] == "Duels")["t"]
    assert "Économie" in ks                                   # force-buy à 25 % contre 60 % en full
    assert all(t["t"].count("<b>") == t["t"].count("</b>") for t in tips)
    # Verrouillé : plus de conseil sur le choix, il reste le jeu
    live_l = dict(live, agent_state="locked")
    ks_l = [t["k"] for t in vs.pregame_tips(rep, ctx, live_l, now=vs._ts("2026-12-20T12:00:00Z"))]
    assert "Compo" not in ks_l and "Ton agent" not in ks_l and "Duels" in ks_l
    # Noms échappés, aucune casse sur un rapport vide
    rep2 = dict(rep, agents=[], agents_all=[])
    assert vs.pregame_tips(None, ctx, live) == []
    assert isinstance(vs.pregame_tips(rep2, {}, {"agent": "<x>", "team": []}), list)
    # Session : après 2 défaites de suite, l'historique dit si ça tourne mal (au moins 20 cas comparables)
    seq = [_tip_row(100 + i, "Omen", "Bind", w, at=f"2026-09-{1 + i // 4:02d}T{17 + i % 4}:00:00Z")
           for i, w in enumerate([True, False, False, False] * 24)]
    ctx2 = vs.tips_context(seq, "Haven", True)
    s_tips = vs.pregame_tips(rep, ctx2, dict(live, agent_state="locked"), now=vs._ts("2026-09-24T21:00:00Z"))
    sess = next(t for t in s_tips if t["k"] == "Session")
    assert "3 défaites de suite" in sess["t"] and "0 %" in sess["t"] and sess["cls"] == "bad"
    # Session finie depuis plus de 2 h : rien
    late = vs.pregame_tips(rep, ctx2, dict(live, agent_state="locked"), now=vs._ts("2026-09-25T09:00:00Z"))
    assert not any(t["k"] == "Session" for t in late)


# ── Récap immédiat lu chez Riot (pd /match-details) ─────────────────────────

VANDAL, SHERIFF, HEAVY = "9c82e19d-4575-0200-1a81-3eacf00cf872", "e336c6b8-418d-9340-d77f-7a9e4cfe0702", "822bcab2-40a2-324e-c137-e09195ad7692"


def _riot_match():
    def pl(pu, team, cid, party, k, d, a, score, tier):
        return {"subject": pu, "gameName": "Nom" + pu, "tagLine": "T", "teamId": team, "partyId": party,
                "characterId": cid.upper(), "competitiveTier": tier, "isObserver": False, "accountLevel": 100,
                "stats": {"score": score, "roundsPlayed": 2, "kills": k, "deaths": d, "assists": a}}
    players = [pl("me", "Red", "a-reyna", "P1", 2, 1, 0, 600, 14), pl("ami", "Red", "a-sage", "P1", 0, 1, 1, 200, 13),
               pl("e1", "Blue", "a-jett", "P5", 1, 1, 0, 300, 15), pl("e2", "Blue", "a-sova", "P6", 0, 2, 0, 100, 0),
               {"subject": "obs", "teamId": "Neutral", "isObserver": True, "characterId": ""}]
    def dmg(rcv, d, h=1, b=2):
        return {"receiver": rcv, "damage": d, "headshots": h, "bodyshots": b, "legshots": 0}
    def ps(pu, val, weapon, kills=(), damage=()):
        return {"subject": pu, "kills": list(kills), "damage": list(damage), "score": 100,
                "economy": {"loadoutValue": val, "weapon": weapon, "armor": HEAVY, "remaining": 800, "spent": val}}
    def k(rnd, t, killer, victim, typ="Weapon", item=VANDAL.upper(), assist=()):
        return {"round": rnd, "roundTime": t, "gameTime": 60000 * rnd + t, "killer": killer, "victim": victim,
                "assistants": list(assist), "finishingDamage": {"damageType": typ, "damageItem": item}}
    kills = [k(0, 9000, "e1", "ami"), k(0, 12000, "me", "e1", assist=["ami"]), k(0, 15000, "me", "e2", item=SHERIFF.upper()),
             k(1, 20000, "e2", "e2", typ="Bomb", item=""), k(1, 8000, "e1", "me")]
    rounds = [
        {"roundNum": 0, "roundResult": "Eliminated", "roundResultCode": "Elimination", "winningTeam": "Red",
         "roundCeremony": "CeremonyDefault", "bombPlanter": "me", "plantRoundTime": 30000, "plantSite": "A",
         "playerStats": [ps("me", 3900, VANDAL, damage=[dmg("e1", 150), dmg("e2", 140, 2, 1)]),
                         ps("ami", 900, SHERIFF), ps("e1", 4700, VANDAL, damage=[dmg("ami", 150)]), ps("e2", 2000, SHERIFF)]},
        {"roundNum": 1, "roundResult": "Bomb detonated", "roundResultCode": "Detonate", "winningTeam": "Blue",
         "roundCeremony": "CeremonyThrifty", "bombPlanter": "e1", "plantRoundTime": 40000, "plantSite": "B",
         "bombDefuser": None,
         "playerStats": [ps("me", 1000, SHERIFF), ps("ami", 800, SHERIFF), ps("e1", 4000, VANDAL, damage=[dmg("me", 160)]),
                         ps("e2", 1000, SHERIFF)]},
    ]
    return {"matchInfo": {"matchId": "riot1", "mapId": "/Game/Maps/Ascent/Ascent", "gameLengthMillis": 1500000,
                          "gameStartMillis": 1795880000000, "isCompleted": True, "queueID": "competitive",
                          "seasonId": "S1", "provisioningFlowID": "Matchmaking"},
            "players": players, "teams": [{"teamId": "Red", "won": False, "roundsPlayed": 2, "roundsWon": 1},
                                          {"teamId": "Blue", "won": False, "roundsPlayed": 2, "roundsWon": 1}],
            "roundResults": rounds, "kills": kills}


_AGENTS = {"a-reyna": "Reyna", "a-sage": "Sage", "a-jett": "Jett", "a-sova": "Sova"}
_WEAPONS = {VANDAL: "Vandal", SHERIFF: "Sheriff"}


def test_riot_to_v4_and_recap():
    conv = vs.riot_to_v4(_riot_match(), _AGENTS, _WEAPONS, {HEAVY: "Heavy Shields"})
    meta = conv["metadata"]
    assert meta["match_id"] == "riot1" and meta["map"]["name"] == "Ascent" and meta["queue"]["id"] == "competitive"
    assert meta["started_at"].endswith("Z") and meta["started_at"].startswith("2026-")
    assert len(conv["players"]) == 4                                 # l'observateur est ignoré
    me = next(p for p in conv["players"] if p["puuid"] == "me")
    assert me["agent"]["name"] == "Reyna" and me["stats"]["damage"]["dealt"] == 290
    assert (me["stats"]["headshots"], me["stats"]["bodyshots"]) == (3, 3)
    assert me["stats"]["damage"]["received"] == 160
    assert conv["teams"][0]["rounds"] == {"won": 1, "lost": 1}
    assert conv["kills"][2]["weapon"]["name"] == "Sheriff" and conv["kills"][3]["weapon"]["name"] == "Spike"

    r = vs.parse_match_recap(conv, "me")
    assert r["map"] == "Ascent" and r["mode"] == "Compétition" and r["result"] == "draw"
    assert [x["kind"] for x in r["rounds"]] == ["elim", "spike"]
    assert r["rounds"][1]["ceremony"] == "Thrifty"
    rows = r["players"]
    by = {p["agent"]: p for p in rows}
    assert by["Reyna"]["kills"] == 2 and by["Reyna"]["fb"] == 0 and by["Reyna"]["fd"] == 1
    assert by["Reyna"]["plants"] == 1 and by["Jett"]["plants"] == 1 and by["Reyna"]["dmg"] == 290
    assert by["Reyna"]["rank"] == "OR 3" and by["Jett"]["rank"] == "PLAT 1" and by["Sova"]["rank"] == ""
    # Groupes : le tien d'abord (Reyna + Sage), les joueurs seuls n'ont pas de numéro
    assert by["Reyna"]["group"] == 1 and by["Sage"]["group"] == 1 and by["Jett"]["group"] is None
    # Pseudos : toi et ton groupe seulement
    assert by["Sage"]["name"] == "Nomami" and by["Jett"]["name"] == "" and by["Sova"]["name"] == ""
    # Détail de la manche 1 : fil des kills (dans l'ordre), équipement de chaque joueur
    r1 = r["rounds"][0]
    idx = {p["agent"]: i for i, p in enumerate(rows)}
    assert [(f["k"], f["v"]) for f in r1["kf"]] == [(idx["Jett"], idx["Sage"]), (idx["Reyna"], idx["Jett"]), (idx["Reyna"], idx["Sova"])]
    assert r1["kf"][1]["a"] == [idx["Sage"]] and r1["kf"][2]["w"] == "Sheriff"
    me_pl = r1["pl"][idx["Reyna"]]
    assert me_pl["w"] == "Vandal" and me_pl["ar"] == "Heavy Shields" and me_pl["val"] == 3900
    assert me_pl["k"] == 2 and me_pl["dmg"] == 290 and me_pl["dead"] is False
    assert r1["pl"][idx["Sage"]]["dead"] is True
    assert r1["plant"] == {"p": idx["Reyna"], "t": 30000, "site": "A"} and r1["defuse"] is None
    # Mort à la spike : pas de tueur, arme « Spike »
    spike = next(f for f in r["rounds"][1]["kf"] if f["w"] == "Spike")
    assert spike["k"] is None and spike["v"] == idx["Sova"]
    # La ligne d'historique se construit aussi
    row = vs.row_from_v4(conv, "me")
    assert row["id"] == "riot1" and row["k"] == 2 and row["dmg"] == 290 and row["detail"]["plants"] == 1
    assert row["detail"]["deaths"] == [] and "at" not in r1["kf"][0]      # Riot n'a pas donné de position ici


def test_riot_positions():
    # Riot donne victimLocation et playerLocations : gardés dans le récap (at, from) et dans l'historique (deaths)
    m = _riot_match()
    for k in m["kills"]:
        if k["victim"] == "me":                                           # manche 2, tué par e1 à 8 s
            k["victimLocation"] = {"x": 2100, "y": -4300}
            k["playerLocations"] = [{"subject": "e1", "viewRadians": 1.5, "location": {"x": 2600, "y": -5200}},
                                    {"subject": "me", "viewRadians": 0.1, "location": {"x": 2100, "y": -4300}}]
        if k["victim"] == "e1" and k["killer"] == "me":
            k["victimLocation"] = {"x": 900, "y": 100}
    conv = vs.riot_to_v4(m, _AGENTS, _WEAPONS)
    mine = next(k for k in conv["kills"] if k["victim"]["puuid"] == "me")
    assert mine["location"] == {"x": 2100, "y": -4300} and mine["player_locations"][0]["player"]["puuid"] == "e1"
    assert vs.kill_positions(mine) == ([2100, -4300], [2600, -5200])
    r = vs.parse_match_recap(conv, "me")
    idx = {p["agent"]: i for i, p in enumerate(r["players"])}
    death = next(f for f in r["rounds"][1]["kf"] if f["v"] == idx["Reyna"])
    assert death["at"] == [2100, -4300] and death["from"] == [2600, -5200]
    kill = next(f for f in r["rounds"][0]["kf"] if f["v"] == idx["Jett"])
    assert kill["at"] == [900, 100] and "from" not in kill                 # position du tueur inconnue
    row = vs.row_from_v4(conv, "me")
    assert row["detail"]["deaths"] == [[2, 80, "atk", 2100, -4300, 2600, -5200, 1, "Vandal"]]   # rouge attaque d'abord


def test_deathmap_api():
    import pathlib, tempfile
    import valorant_maps as vm
    d = pathlib.Path(tempfile.mkdtemp())
    saved = (vs.HISTORY_PATH, dict(vs._history), vs._hist_loaded, vs._hist_file, list(vs._stored_rows), dict(vs._state["account"]),
             vs._state.get("stats"), dict(vs._cfg), vs._load_config, vm.ensure_async, dict(vm._maps), dict(vm._state), vm.ICONS_DIR)
    try:
        vs.HISTORY_PATH = d / "h.json"
        vs._load_config = lambda: None
        vm.ensure_async = lambda pool=(), then=None: None                  # pas de réseau dans les tests
        vm.ICONS_DIR = d / "maps_icons"
        vm._maps.clear()
        vm._maps["Ascent"] = {"uuid": "u", "xm": 7e-05, "ym": -7e-05, "xa": 0.813895, "ya": 0.573242, "icon": "",
                              "zones": [["A Tree", 3981, -5939], ["B Site", 4000, -1000]]}
        vm._state.update({"loaded": True, "at": 1e12, "running": False, "error": ""})
        row = {"id": "m1", "at": "2026-12-01T20:00:00Z", "mode": "competitive", "map": "Ascent", "agent": "Hush",
               "season": "e11a6", "season_id": "sid", "rw": 13, "rl": 5, "k": 1, "d": 1, "a": 0, "score": 1, "dmg": 1,
               "detail": {"v": 7, "deaths": [[1, 120, "atk", 3980, -5938, 4000, -1000, 1, "Vandal"]]}}
        dm = dict(row, id="m2", mode="deathmatch")                         # pas une partie à manches : ignorée
        (d / "h.json").write_text(vs.json.dumps({"puuid": "me", "rows": {"m1": row, "m2": dm}, "v": 7}), encoding="utf-8")
        # 1. Sans compte chargé : l'historique est lu sur le disque
        vs._state["account"]["puuid"] = ""
        vs._state["stats"] = {"season": "e11a6", "season_label": "V26 · Acte 6"}
        vs._cfg["map_pool"] = []
        out = vs.deathmap()
        assert out["pool"] == list(vm.POOL_DEFAULT) and out["season_label"] == "V26 · Acte 6" and out["backfill"] is False
        asc = next(m for m in out["maps"] if m["name"] == "Ascent")
        assert not asc["pool"] and len(asc["deaths"]) == 1 and asc["zones"] == ["A Tree"] and asc["games"] == 1
        assert out["total"] == 1 and len(out["maps"]) == 8                 # les 7 du pool + Ascent, jouée hors pool
        # 2. Pool choisi dans valorant_config.json (les noms internes passent aussi)
        vs._cfg["map_pool"] = ["Ascent", "/Game/Maps/Jam/Jam", "", 3]
        assert vs.map_pool() == ["Ascent", "Lotus"]
        out = vs.deathmap()
        assert [m["name"] for m in out["maps"]] == ["Ascent", "Lotus"] and out["maps"][0]["pool"]
        # 3. Avec le compte chargé : même résultat, par l'historique en mémoire
        vs._state["account"]["puuid"] = "me"
        vs._hist_loaded, vs._hist_file = False, None
        vs._stored_rows = []
        assert vs.deathmap()["total"] == 1
        # 4. Le bilan de coaching est écrit à côté de l'historique, et pas réécrit s'il n'a pas changé
        path = vs.write_deathmap_report()
        text = pathlib.Path(path).read_text(encoding="utf-8")
        assert path.endswith("_deathmap.md") and "## Ascent · 1 mort sur 1 match" in text and "A Tree 1 (100 %)" in text
        before = pathlib.Path(path).stat().st_mtime_ns
        assert vs.write_deathmap_report() == path and pathlib.Path(path).stat().st_mtime_ns == before
    finally:
        (vs.HISTORY_PATH, hist, vs._hist_loaded, vs._hist_file, vs._stored_rows, acc, vs._state["stats"], cfg,
         vs._load_config, vm.ensure_async, maps, state, vm.ICONS_DIR) = saved
        vs._history.clear(); vs._history.update(hist)
        vs._state["account"].clear(); vs._state["account"].update(acc)
        vs._cfg.clear(); vs._cfg.update(cfg)
        vm._maps.clear(); vm._maps.update(maps)
        vm._state.clear(); vm._state.update(state)


def test_riot_kills_only_in_rounds():
    m = _riot_match()
    flat = m.pop("kills")
    for r in m["roundResults"]:
        for ps in r["playerStats"]:
            ps["kills"] = [k for k in flat if k["round"] == r["roundNum"] and k["killer"] == ps["subject"]]
    conv = vs.riot_to_v4(m, _AGENTS, _WEAPONS)
    assert len(conv["kills"]) == len(flat)
    assert vs.riot_to_v4({"nope": 1}) is None


def test_comp_update_and_rank_override():
    payload = {"Matches": [{"MatchID": "autre"}, {"MatchID": "riot1", "TierAfterUpdate": 15, "TierBeforeUpdate": 14,
                                                   "RankedRatingAfterUpdate": 8, "RankedRatingBeforeUpdate": 90,
                                                   "RankedRatingEarned": 18, "AFKPenalty": 0}]}
    rr = vs.parse_comp_update(payload, "riot1")
    assert rr["earned"] == 18 and rr["after"] == 8 and rr["tier"] == "Platine 1" and rr["move"] == "up"
    assert vs.parse_comp_update(payload, "x") is None
    vs._riot_rank.clear()
    vs._riot_rank.update({"at": vs.time.time(), "tier_id": 15, "rr": 8, "earned": 18})
    old = {"tier_id": 14, "tier": "Or 3", "rr": 90, "elo": 1190, "last_change": -12, "peak_tier": "Platine 2"}
    new = vs._apply_rank_override(old)
    assert new["tier"] == "Platine 1" and new["rr"] == 8 and new["last_change"] == 18 and new["elo"] == 1208
    assert new["peak_tier"] == "Platine 2"
    # HenrikDev a rattrapé : plus rien à corriger
    same = {"tier_id": 15, "rr": 8, "elo": 1208}
    assert vs._apply_rank_override(same) is same and not vs._riot_rank


def test_recap_never_goes_back():
    saved = vs._state.get("recap")
    try:
        vs._state["recap"] = {"match_id": "new", "started_at": "2026-11-28T15:00:00.000Z", "rr": {"earned": 18}, "source": "riot"}
        vs._set_recap("recap", {"match_id": "old", "started_at": "2026-11-28T14:00:00.000Z"})
        assert vs._state["recap"]["match_id"] == "new"              # HenrikDev en retard : on garde le match lu chez Riot
        vs._set_recap("recap", {"match_id": "new", "started_at": "2026-11-28T15:00:00.000Z", "source": "henrik"})
        assert vs._state["recap"]["source"] == "henrik" and vs._state["recap"]["rr"] == {"earned": 18}
        vs._set_recap("recap", None)
        assert vs._state["recap"]["match_id"] == "new"
    finally:
        vs._state["recap"] = saved
    old = [{"match_id": "riot1", "started_at": "2026-11-28T15:00", "source": "riot"}, {"match_id": "a", "started_at": "2026-11-28T14:00"}]
    henrik = [{"match_id": "a", "started_at": "2026-11-28T14:00"}, {"match_id": "b", "started_at": "2026-11-28T13:00"}]
    assert [r["match_id"] for r in vs.keep_newer(henrik, old)] == ["riot1", "a", "b"]
    henrik2 = [{"match_id": "riot1", "started_at": "2026-11-28T15:00"}] + henrik
    assert [r["match_id"] for r in vs.keep_newer(henrik2, old)] == ["riot1", "a", "b"]


def test_tier_short():
    assert vs.tier_short(14) == "OR 3" and vs.tier_short(27) == "RAD" and vs.tier_short(0) == "" and vs.tier_short(None) == ""


def test_riot_recap_flow():
    """Fin de match : le détail arrive au 3e essai, puis le RR. Rien n'est écrit hors d'un dossier temporaire."""
    import tempfile, pathlib
    d = pathlib.Path(tempfile.mkdtemp())
    saved = {k: getattr(vs, k) for k in ("HISTORY_PATH", "CACHE_PATH", "ITEMS_PATH", "RECAPS_PATH", "_riot_ready", "_pd_get", "_recompute_stats")}
    saved_state = {k: vs._state[k] for k in ("rank", "matches", "matches_comp", "recap", "recap_comp")}
    saved_wait, saved_hist = vs._stop.wait, dict(vs._history)
    vs.RECAPS_PATH = d / "r.json"
    calls = []

    def fake_pd(path, timeout=8):
        calls.append(path)
        if "match-details" in path:
            if sum("match-details" in c for c in calls) < 3:
                raise vs.urllib.error.HTTPError(path, 404, "pas prêt", {}, None)
            return _riot_match()
        return {"Matches": [{"MatchID": "riot1", "TierAfterUpdate": 15, "TierBeforeUpdate": 14,
                             "RankedRatingAfterUpdate": 8, "RankedRatingBeforeUpdate": 90, "RankedRatingEarned": 18}]}
    try:
        vs.HISTORY_PATH, vs.CACHE_PATH, vs.ITEMS_PATH = d / "h.json", d / "c.json", d / "i.json"
        vs._riot_ready, vs._pd_get, vs._recompute_stats = (lambda: True), fake_pd, (lambda newest=None: None)
        vs._stop.wait = lambda s: False
        vs._agents.update(_AGENTS)
        vs._items.update({"weapons": _WEAPONS, "gear": {}, "at": vs.time.time()})
        vs._history.update({"puuid": "me", "rows": {}, "backfill_at": 0.0})
        vs._hist_loaded = True
        vs._state.update({"rank": {"tier_id": 14, "rr": 90}, "matches": [{"match_id": "old", "started_at": "2026-01-01"}],
                          "matches_comp": [], "recap": None, "recap_comp": None})
        vs._riot_rank.clear()
        vs._riot_recap("riot1", "me")
        assert sum("match-details" in c for c in calls) == 3 and "competitiveupdates" in calls[-1]
        assert vs._state["recap"]["match_id"] == "riot1" and vs._state["recap"]["rr"]["earned"] == 18
        assert vs._state["recap_comp"]["match_id"] == "riot1"
        assert [m["match_id"] for m in vs._state["matches"]] == ["riot1", "old"]
        assert vs._state["rank"]["tier_id"] == 15 and vs._state["rank"]["rr"] == 8
        assert "riot1" in vs._history["rows"]
        assert vs._recap_cached("riot1", "me")["match_id"] == "riot1"      # gardé pour le choix du récap
    finally:
        for k, v in saved.items():
            setattr(vs, k, v)
        vs._state.update(saved_state)
        vs._stop.wait = saved_wait
        vs._recaps.clear()
        vs._history.clear(); vs._history.update(saved_hist)
        vs._riot_rank.clear()


# ── Corrections du 28/11 ────────────────────────────────────────────────────

def test_coregame_retries_then_stops_polling():
    """Partie : un échec du détail est retenté ; une fois lu, plus de requête avant 60 s."""
    saved = (vs._glz_prepare, vs._glz_get, dict(vs._glz))
    calls = {"id": 0, "detail": 0}

    def fake(path):
        if path.startswith("/core-game/v1/players/"):
            calls["id"] += 1
            return {"MatchID": "M1"}
        calls["detail"] += 1
        if calls["detail"] == 1:
            raise TimeoutError("réseau lent")
        return {"Players": [{"Subject": "me", "TeamID": "Blue", "CharacterID": "", "PlayerIdentity": {}}]}
    try:
        vs._glz_prepare, vs._glz_get = (lambda p, a: True), fake
        vs._glz.update(core_match=None, core_full=None, core_checked=0.0, last_match=None)
        for _ in range(5):
            vs._glz["next"] = 0
            vs._poll_agent(1, "a", "me", "INGAME")
        assert vs._glz["core_match"] == "M1" and vs._glz["core_full"]["players"]
        assert vs._glz["last_match"] == "M1"
        assert calls == {"id": 2, "detail": 2}          # 1 échec + 1 réussite, puis plus rien
        vs._glz["core_checked"] -= 61                     # une minute plus tard : une seule vérif de l'ID
        vs._glz["next"] = 0
        vs._poll_agent(1, "a", "me", "INGAME")
        assert calls == {"id": 3, "detail": 2}
        vs._set_live_off()                                # jeu fermé : match oublié, last_match gardé
        assert vs._glz["core_match"] is None and vs._glz["last_match"] == "M1"
    finally:
        vs._glz_prepare, vs._glz_get = saved[0], saved[1]
        vs._glz.clear(); vs._glz.update(saved[2])


def test_backfill_retries_same_page():
    import tempfile, pathlib
    d = pathlib.Path(tempfile.mkdtemp())
    old = (vs.HISTORY_PATH, vs._henrik_get, vs.time.sleep, vs._current_act)
    starts, refused = [], {"n": 0}

    def fake_get(path, params=None):
        p = params or {}
        if p.get("mode") == "competitive" and p.get("start") == 10 and not refused["n"]:
            refused["n"] += 1
            raise vs._HenrikError("limite", retry_after=1)
        starts.append((p.get("mode"), p.get("start")))
        n = 25 if p.get("mode") == "competitive" else 0
        return {"data": [_v4(i, "competitive") for i in range(p.get("start", 0), min(n, p.get("start", 0) + 10))]}
    try:
        vs.HISTORY_PATH = d / "h.json"
        vs._henrik_get, vs._current_act, vs.time.sleep = fake_get, (lambda: None), (lambda s: None)
        vs._history.update({"puuid": None, "rows": {}, "backfill_at": 0.0})
        vs._hist_loaded = False
        vs._stored_rows = []
        vs._backfill("eu", "pc", "me")
        comp = [s for m, s in starts if m == "competitive"]
        assert comp == [0, 10, 20], comp                 # la page 10 refusée est bien redemandée
        assert len(vs._hist_rows()) == 25
    finally:
        vs.HISTORY_PATH, vs._henrik_get, vs.time.sleep, vs._current_act = old
        vs._history.update({"puuid": None, "rows": {}, "backfill_at": 0.0})
        vs._hist_loaded = False


def test_history_one_file_per_account():
    """Un 2e compte ne doit jamais écraser l'historique du premier."""
    import tempfile, pathlib
    d = pathlib.Path(tempfile.mkdtemp())
    old_path, saved_hist = vs.HISTORY_PATH, dict(vs._history)
    try:
        vs.HISTORY_PATH = d / "valorant_history.json"
        vs.HISTORY_PATH.write_text(json.dumps({"puuid": "aaaa1111-main", "v": vs.HISTORY_VERSION,
                                               "rows": {"m1": {"id": "m1"}}, "backfill_at": 1.0,
                                               "elo": {"m1": {"at": "2026-11-01", "elo": 900}}}), encoding="utf-8")
        vs._hist_loaded = False
        vs._hist_add([], "aaaa1111-main")                 # compte principal chargé (avec sa courbe Elo)
        assert list(vs._history["elo"]) == ["m1"]
        vs._hist_add([{"id": "x1", "at": "2026-11-28"}], "bbbb2222-smurf")
        vs._hist_save()
        main = json.loads(vs.HISTORY_PATH.read_text(encoding="utf-8"))
        assert main["puuid"] == "aaaa1111-main" and list(main["rows"]) == ["m1"]
        other = json.loads((d / "valorant_history.bbbb2222.json").read_text(encoding="utf-8"))
        assert other["puuid"] == "bbbb2222-smurf" and list(other["rows"]) == ["x1"]
        assert not other.get("elo")                       # la courbe Elo du compte principal ne fuit pas
        vs._hist_add([{"id": "m2", "at": "2026-11-28"}], "aaaa1111-main")   # retour sur le compte principal
        vs._hist_save()
        main = json.loads(vs.HISTORY_PATH.read_text(encoding="utf-8"))
        assert sorted(main["rows"]) == ["m1", "m2"] and "x1" not in main["rows"]
        assert list(main["elo"]) == ["m1"]
    finally:
        vs.HISTORY_PATH = old_path
        vs._history.clear(); vs._history.update(saved_hist)
        vs._hist_loaded = False


def test_account_switch_clears_everything():
    saved = json.loads(json.dumps(vs._state, default=str))
    try:
        with vs._lock:
            vs._state.update({"rank": {"tier_id": 12}, "matches": [1], "matches_comp": [1],
                              "recap": {"match_id": "a"}, "recap_comp": {"match_id": "a"}, "stats": {"v": 3}})
            vs._riot_rank.update({"at": 1.0, "tier_id": 12, "rr": 5, "earned": 1})
            vs._reset_account_data()
        for k in ("rank", "recap", "recap_comp", "stats"):
            assert vs._state[k] is None, k
        assert vs._state["matches"] == [] and vs._state["matches_comp"] == [] and not vs._riot_rank
        assert vs._stored_rows == [] and vs._stored_loaded is False
    finally:
        vs._state.update(saved)
        vs._riot_rank.clear()


def test_henrik_rate_limit_waits():
    old = (vs.HENRIK_PER_MIN, vs.time.sleep, list(vs._henrik_calls))
    waits = []
    try:
        vs.HENRIK_PER_MIN = 3
        vs._henrik_calls.clear()
        def fake_sleep(s):
            waits.append(s)
            vs._henrik_calls.pop(0)                       # simule le temps qui passe
        vs.time.sleep = fake_sleep
        for _ in range(5):
            vs._henrik_slot()
        assert len(waits) == 2 and all(0 < w <= 60.1 for w in waits)
    finally:
        vs.HENRIK_PER_MIN, vs.time.sleep = old[0], old[1]
        vs._henrik_calls[:] = old[2]


def test_panel_snapshot_is_light():
    vs._thread = vs._thread or types.SimpleNamespace(is_alive=lambda: True)
    snap = vs.panel_snapshot()
    assert set(snap) >= {"account", "live", "rank", "matches", "henrik", "configured", "screen"}
    assert "stats" not in snap and "recap" not in snap and "select" not in snap


def test_screen_agents():
    """Les agents de chaque équipe (client Riot) sont passés à valo_hud pour le tableau Tab."""
    import copy
    saved = copy.deepcopy(vs._state["live"])
    try:
        al = ["Jett", "KAY/O", "Sage", "Omen", "Viper"]
        vs._state["live"]["players"] = [{"team": "ally", "agent": a} for a in al] + \
                                       [{"team": "enemy", "agent": a} for a in ["Raze", "Sova", "", "Fade", "Neon"]]
        assert vs.screen_agents() == (["jett", "kay-o", "sage", "omen", "viper"], None)   # équipe d'en face incomplète
    finally:
        vs._state["live"] = saved


def test_hud_scoreboard_agents():
    """valo_hud : l'icône de chaque ligne du tableau est comparée aux images de agents_icons/."""
    import tempfile
    from pathlib import Path
    import numpy as np
    from PIL import Image
    import valo_hud as vh
    rng = np.random.default_rng(3)
    names = ["alpha", "bravo", "charlie", "delta", "echo", "fox"]
    with tempfile.TemporaryDirectory() as d:
        icons = {}
        for n in names:                                   # icônes de test : taches de couleur, fond transparent
            a = np.zeros((90, 90, 4), np.uint8)
            a[10:85, 8:80, :3] = rng.integers(0, 255, (75, 72, 3), dtype=np.uint8)
            a[10:85, 8:80, 3] = 255
            Image.fromarray(a, "RGBA").save(Path(d) / f"{n}.png")
            icons[n] = Image.fromarray(a, "RGBA").resize((vh.AGENT_SIZE, vh.AGENT_SIZE), Image.BOX)
        old = vh.AGENTS_DIR
        try:
            vh.AGENTS_DIR = Path(d)
            frame = Image.new("RGB", (1920, 1080), (40, 90, 80))
            order = ["charlie", "alpha", "echo", "bravo", "delta"]
            for n, y in zip(order, vh.SB_ROWS[:5]):
                ic = icons[n]
                if n == "echo":                              # joueur mort : icône assombrie
                    ic = Image.fromarray((np.asarray(ic).astype(float) * [0.5, 0.5, 0.5, 1]).astype(np.uint8), "RGBA")
                frame.paste(ic, (vh.AGENT_X, y + vh.AGENT_DY), ic)
            rgb = np.asarray(frame)
            rows = vh.SB_ROWS[:5]
            assert vh.read_sb_agents(rgb, rows, ["alpha", "bravo", "charlie", "delta", "echo"]) == order
            assert vh.read_sb_agents(rgb, rows) == order                     # sans liste : le plus proche
            assert vh.read_sb_agents(rgb, rows, ["alpha", "bravo", "charlie", "delta"]) == order   # liste incomplète : sans liste
            vh.AGENTS_DIR = Path(d) / "absent"
            assert vh.read_sb_agents(rgb, rows) == [None] * 5                # pas d'images : rien
        finally:
            vh.AGENTS_DIR = old


def test_panel_screen_view():
    """Panel en partie : argent en phase d'achat, vivants en manche, spike en rouge ; rien si la lecture est vieille."""
    import render_valorant as rv
    now = 1000.0
    live = {"state": "INGAME", "score_ally": 4, "score_enemy": 3}
    row = lambda c: {"ult": [1, 7], "k": 0, "d": 0, "a": 0, "credits": c}
    board = {"at": now, "round": 8, "allies": [row(6000)] * 5, "enemies": [row(4000)] * 4 + [row(None)]}
    def snap(hud, upd=now - 0.5, sb=board, state="INGAME"):
        return {"live": dict(live, state=state), "screen": {"active": True, "updated": upd, "match": "m", "hud": hud, "scoreboard": sb}}
    shop = {"shop": True, "score": [4, 3], "credits": 6000, "min_next": 9000}
    mode, d = rv.screen_view(snap(shop), now)
    assert mode == "shop" and d["ally"] == 30000 and d["ally_miss"] == 0 and d["enemy"] == 16000 and d["enemy_miss"] == 1
    assert rv._money(d["enemy"], d["enemy_miss"]) == "≥ 16 000" and rv._buy(30000) == "ACHAT COMPLET" and rv._buy(7000) == "ÉCO"
    assert rv.screen_view(snap(shop, sb=dict(board, round=7)), now) is None          # tableau d'une autre manche
    rnd = {"shop": False, "score": [4, 3], "timer": 81, "spike": False, "alive": [3, 2]}
    assert rv.screen_view(snap(rnd), now) == ("round", {"alive": [3, 2], "round": 8})
    assert rv.screen_view(snap(rnd, upd=now - 6), now) is None                       # lecture trop vieille
    assert rv.screen_view(snap(dict(rnd, score=[5, 3])), now) is None                # fin de manche
    assert rv.screen_view(snap(dict(rnd, alive=[3, None])), now) is None             # vivants illisibles
    assert rv.screen_view(snap(rnd, state="PREGAME"), now) is None
    rv._spike_seen.clear()
    spk = dict(rnd, timer=None, spike=True, alive=[2, 1])
    mode, d = rv.screen_view(snap(spk, upd=now), now)
    assert mode == "spike" and d["left"] == rv.SPIKE_S
    mode, d = rv.screen_view(snap(spk, upd=now + 10), now + 10)
    assert d["left"] == rv.SPIKE_S - 10                                               # compté depuis la première vue
    t = rv.time.time()
    for s2, want in ((snap(shop, upd=t), "shop"), (snap(rnd, upd=t), "round"), (snap(spk, upd=t), "spike")):
        assert rv.screen_view(s2)[0] == want
        img = rv._build(None, 1920, 462, s2, "live")
        assert img.size == (1920, 462)
    assert rv._build(None, 1920, 462, snap(spk, upd=t), "live").getpixel((960, 20))[0] > 120   # fond rouge
    rv._spike_seen.clear()


def test_panel_frame_is_cached():
    """Le boîtier peut demander 30 images / s : l'état n'est relu que toutes les 0,5 s."""
    import render_valorant as rv
    orig = (vs.panel_snapshot, vs.panel_mode)
    n = {"snap": 0}
    def fake_snap():
        n["snap"] += 1
        return {"live": {"state": "MENUS"}, "rank": None, "account": {"name": "x", "tag": "1"},
                "matches": [], "henrik": {}, "configured": True}
    try:
        vs.panel_snapshot, vs.panel_mode = fake_snap, (lambda: "menu")
        rv._frame_cache.update(at=0.0, key=None, img=None, pulse=False)
        frames = [rv.build_frame(width=320, height=80) for _ in range(10)]
        assert n["snap"] == 1 and all(f.size == (320, 80) for f in frames)
        assert frames[0] is not frames[1]                 # chaque appel reçoit sa copie
        rv._frame_cache["at"] -= rv.FRAME_TTL + 0.01
        rv.build_frame(width=320, height=80)
        assert n["snap"] == 2
    finally:
        vs.panel_snapshot, vs.panel_mode = orig
        rv._frame_cache.update(at=0.0, key=None, img=None, pulse=False)


def test_today_report():
    import datetime as dt
    day = dt.date(2026, 11, 28)
    def row(i, h, rw, rl, mode="competitive", k=20, d=10):
        return {"id": f"m{i}", "at": f"2026-11-{28 if h >= 0 else 27}T{abs(h):02d}:00:00", "mode": mode, "map": "Bind",
                "agent": "Reyna", "k": k, "d": d, "a": 4, "score": 4000, "rw": rw, "rl": rl, "head": 10, "body": 30, "leg": 0}
    det = lambda n, kast: {"rounds": n, "kast": kast, "fb": 3, "fd": 2, "multis": {"3K": 1}}
    rows = [row(0, -20, 13, 5),                                  # la veille : ne compte pas
            {**row(1, 14, 13, 7), "dmg": 3200, "detail": det(20, 16)},
            {**row(2, 15, 9, 13, k=10, d=20), "dmg": 2100, "detail": det(22, 12)},
            row(3, 16, 10, 2, mode="skirmish2v2"),               # escarmouche : à part
            row(4, 17, 13, 11, mode="unrated"),
            row(5, 7, 13, 0), {**row(6, 0, 13, 0), "at": "2026-11-29T07:59:00"}]   # avant 8 h : veille / ce jour-là
    elo = [{"id": "m0", "at": "2026-11-27T20:00:00", "elo": 960, "earned": 20},
           {"id": "m1", "at": "2026-11-28T14:00:00", "elo": 982, "earned": 22},
           {"id": "m2", "at": "2026-11-28T15:00:00", "elo": 1005, "earned": None}]   # promu : 23 RR d'écart
    t = vs.today_report(rows, elo, day)
    a, c = t["all"], t["competitive"]
    assert (a["games"], a["wins"], a["losses"], a["others"]) == (4, 3, 1, 1)
    assert [m["id"] for m in a["matches"]] == ["m1", "m2", "m4", "m6"]
    assert (c["games"], c["wins"], c["losses"]) == (3, 2, 1)
    assert [m["res"] for m in a["matches"]] == ["win", "loss", "win", "win"]
    assert a["matches"][0]["rr"] == 22 and a["matches"][1]["rr"] == 23 and a["matches"][2]["rr"] is None
    assert a["kd"] == round(70 / 50, 2) and a["hs"] == 25
    p1, p2 = vs.row_perf(rows[1]), vs.row_perf(rows[2])          # m4 et m6 n'ont pas de détail : pas de note
    assert p1 and p2 and a["perf_games"] == 2 and a["perf"] == round((p1 + p2) / 2)
    assert a["grade"] == vs.perf_grade(a["perf"]) and a["matches"][0]["perf"] == p1 and a["matches"][2]["perf"] is None
    assert c["perf"] == a["perf"]
    rr = t["rr"]
    assert (rr["start"], rr["now"], rr["delta"], rr["games"], rr["list"]) == (960, 1005, 45, 2, [22, 23])
    assert (rr["start_tier"], rr["start_rr"], rr["now_tier"], rr["now_rr"]) == (12, 60, 13, 5)
    assert vs.game_day("2026-11-29T07:59:00") == day and vs.game_day("2026-11-29T08:00:00") == dt.date(2026, 11, 29)
    empty = vs.today_report(rows, elo, dt.date(2026, 11, 29))
    assert empty["all"]["games"] == 0 and empty["rr"] is None and empty["all"]["perf"] is None
    assert vs.tier_of_elo(2150) == (24, 50) and vs.tier_of_elo(0) == (3, 0)
    last = vs.last_day_report(rows, elo, dt.date(2026, 11, 30))   # rien le 29 : on remonte au 28
    assert last["date"] == "2026-11-28" and last["all"]["games"] == 4 and last["rr"]["delta"] == 45
    assert vs.last_day_report(rows, elo, dt.date(2026, 11, 27)) is None
    only_dm = [row(9, 14, 13, 2, mode="deathmatch")]                  # pas de match à manches : rien à montrer
    assert vs.last_day_report(only_dm, [], dt.date(2026, 11, 30)) is None
    kd = vs.kd_trend(vs.merge_rows(rows))                              # sans l'escarmouche, du plus ancien au plus récent
    assert [p["res"] for p in kd["all"]] == ["win", "win", "win", "loss", "win", "win"] and len(kd["competitive"]) == 5
    assert kd["all"][3]["k"] == 10 and kd["all"][3]["d"] == 20 and len(vs.kd_trend(vs.merge_rows(rows), 2)["all"]) == 2


def test_rr_from_elo():
    rr = vs.rr_from_elo(vs.elo_of(13, 5), 20)          # Or 1 85 RR → Or 2 5 RR
    assert (rr["tier_id"], rr["after"], rr["before"], rr["move"], rr["tier_before"]) == (13, 5, 85, "up", "Or 1")
    rr = vs.rr_from_elo(vs.elo_of(12, 50), -18)
    assert (rr["earned"], rr["after"], rr["before"], rr["move"]) == (-18, 50, 68, "")
    assert vs.rr_from_elo(None, 5) is None and vs.rr_from_elo(900, None) is None


def test_match_list_rows():
    rows = [
        {"id": "a", "at": "2026-11-27T20:00:00Z", "mode": "competitive", "map": "Lotus", "agent": "Hush",
         "k": 14, "d": 18, "a": 4, "score": 4200, "rw": 13, "rl": 8, "detail": {"rounds": 21}},
        {"id": "b", "at": "2026-11-28T20:00:00Z", "mode": "deathmatch", "map": "Bind", "agent": "Jett",
         "k": 30, "d": 20, "a": 2, "score": 6000, "rw": 0, "rl": 1},
        {"id": "c", "at": "2026-11-26T20:00:00Z", "mode": "unrated", "map": "Haven", "agent": "Sova",
         "k": 10, "d": 10, "a": 10, "score": 3000, "rw": 11, "rl": 13},
    ]
    out = vs.match_list_rows(rows, {"a": {"elo": 1000, "earned": 21}}, cached=["c"])
    assert [m["id"] for m in out] == ["b", "a", "c"]                    # la plus récente d'abord
    a = out[1]
    assert (a["result"], a["comp"], a["acs"], a["rr"], a["mode_name"], a["cached"]) == ("win", True, 200, 21, "Compétition", False)
    assert out[0]["result"] is None and out[0]["acs"] is None           # deathmatch : ni score ni ACS
    assert (a["score"], a["rounds"], out[0]["rounds"]) == (4200, 21, 0)
    assert a["perf"] is None and out[0]["perf"] is None              # sans détail / deathmatch : pas de note
    assert out[2]["result"] == "loss" and out[2]["cached"] and out[2]["rr"] is None


def test_row_perf():
    r = {"mode": "competitive", "k": 14, "d": 18, "a": 4, "dmg": 2773, "rw": 13, "rl": 8,
         "detail": {"rounds": 21, "fb": 2, "fd": 3, "kast": 13, "multis": {"3K": 0, "4K": 1, "ACE": 0},
                    "clutch": {"2": 1}}}
    expected = vs.perf_score({"kills": 14, "deaths": 18, "assists": 4, "adr": 132, "kast": 13, "fb": 2, "fd": 3,
                              "multi_pts": 2, "clutch_pts": 1.0}, 21, 13 / 21)["score"]
    assert vs.row_perf(r) == expected and 0 < expected < 1000
    assert vs.row_perf({**r, "detail": {"rounds": 21}}) is None       # vieux format sans KAST


def test_recap_for_any_match():
    """Récap d'une game au choix : Riot d'abord, HenrikDev si Riot ne l'a pas, puis gardé sur disque."""
    import tempfile, pathlib
    d = pathlib.Path(tempfile.mkdtemp())
    keys = ("RECAPS_PATH", "_riot_ready", "_pd_get", "_henrik_get", "_api_key", "_load_agents", "_load_items")
    saved = {k: getattr(vs, k) for k in keys}
    saved_state = {k: vs._state[k] for k in ("recap", "recap_comp")}
    saved_acc, saved_hist = dict(vs._state["account"]), dict(vs._history)
    mid1, mid2 = "11111111-2222-3333-4444-555555555555", "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    calls = []

    def fake_pd(path, timeout=8):
        calls.append(("riot", path))
        if mid2 in path:
            raise vs.urllib.error.HTTPError(path, 404, "absent", {}, None)
        return _riot_match()

    def fake_henrik(path, params=None):
        calls.append(("henrik", path))
        assert path == f"/valorant/v4/match/eu/{mid2}"
        return {"data": _recap_match()}
    try:
        vs.RECAPS_PATH = d / "r.json"
        vs._recaps.clear()
        vs._recaps_loaded = False
        vs._riot_ready, vs._pd_get, vs._henrik_get, vs._api_key = (lambda: True), fake_pd, fake_henrik, (lambda: "k")
        vs._load_agents = vs._load_items = lambda: None
        vs._agents.update(_AGENTS)
        vs._items.update({"weapons": _WEAPONS, "gear": {}, "at": vs.time.time()})
        vs._state["account"].update({"puuid": "me", "region": "eu"})
        vs._state.update({"recap": None, "recap_comp": None})
        vs._history.update({"elo": {}})
        assert not vs.recap_for("pas-un-id")["ok"]
        r = vs.recap_for(mid1)
        assert r["ok"] and r["recap"]["source"] == "riot" and r["recap"]["players"]
        n = len(calls)
        assert vs.recap_for(mid1.upper())["ok"] and len(calls) == n       # 2e fois : lu sur le disque, aucune requête
        vs._recaps.clear()
        vs._recaps_loaded = False
        assert vs.recap_for(mid1)["ok"] and len(calls) == n                # même après un redémarrage
        r2 = vs.recap_for(mid2)
        assert r2["ok"] and r2["recap"]["source"] == "henrik", r2
        assert [c[0] for c in calls[n:]] == ["riot", "henrik"]
        vs._riot_ready, vs._api_key = (lambda: False), (lambda: "")
        bad = vs.recap_for("99999999-2222-3333-4444-555555555555")
        assert not bad["ok"] and "Riot" in bad["error"]
    finally:
        for k, v in saved.items():
            setattr(vs, k, v)
        vs._state.update(saved_state)
        vs._state["account"].clear()
        vs._state["account"].update(saved_acc)
        vs._history.clear()
        vs._history.update(saved_hist)
        vs._recaps.clear()
        vs._recaps_loaded = False


def test_screen_round_log(tmp_path=None):
    """Journal des manches lues à l'écran : premier et dernier tableau de chaque manche, écrit au plus toutes les 20 s."""
    import copy
    import tempfile
    from pathlib import Path
    tmp = Path(tmp_path or tempfile.mkdtemp())
    saved = (vs.SCREEN_LOG_PATH, copy.deepcopy(vs._screen_log))
    try:
        vs.SCREEN_LOG_PATH = tmp / "valorant_screen_rounds.json"
        vs._screen_log.update({"loaded": False, "data": {"v": 1, "matches": {}}, "dirty": False, "saved": 0.0})
        with vs._lock:
            vs._screen_log_note("m1", 8, {"credits": 32300, "ults_ready": 1}, 100.0)
            vs._screen_log_note("m1", 8, {"credits": 9000, "ults_ready": 1}, 130.0)
            vs._screen_log_note(None, 8, {"credits": 1}, 130.0)          # pas de match connu : rien
        vs._screen_log_flush(131.0)
        d = json.loads(vs.SCREEN_LOG_PATH.read_text(encoding="utf-8"))
        r = d["matches"]["m1"]["rounds"]["8"]
        assert r["first"]["credits"] == 32300 and r["last"]["credits"] == 9000 and list(d["matches"]) == ["m1"]
        with vs._lock:
            vs._screen_log_note("m1", 9, {"credits": 5000}, 140.0)
        vs._screen_log_flush(141.0)                                          # moins de 20 s : pas encore écrit
        assert "9" not in json.loads(vs.SCREEN_LOG_PATH.read_text(encoding="utf-8"))["matches"]["m1"]["rounds"]
        vs._screen_log_flush(142.0, force=True)
        assert "9" in json.loads(vs.SCREEN_LOG_PATH.read_text(encoding="utf-8"))["matches"]["m1"]["rounds"]
    finally:
        vs.SCREEN_LOG_PATH = saved[0]
        vs._screen_log.clear()
        vs._screen_log.update(saved[1])


def test_win_model_file():
    """Réglage des chances : lu depuis valorant_model.json, relu s'il change, ignoré s'il est invalide."""
    import os
    import tempfile
    from pathlib import Path
    saved = (vs.MODEL_PATH, dict(vs._model_cache))
    try:
        vs.MODEL_PATH = Path(tempfile.mkdtemp()) / "valorant_model.json"
        vs._model_cache.update({"mtime": None, "data": None})
        assert vs.win_model() is None                                       # pas de fichier
        vs.MODEL_PATH.write_text(json.dumps({"v": 1, "next": {"bias": 0.1}, "live": None}), encoding="utf-8")
        assert vs.win_model()["next"]["bias"] == 0.1
        vs.MODEL_PATH.write_text("{pas du json", encoding="utf-8")
        os.utime(vs.MODEL_PATH, (1, 1))
        assert vs.win_model() is None                                       # fichier abîmé : ignoré
    finally:
        vs.MODEL_PATH = saved[0]
        vs._model_cache.clear()
        vs._model_cache.update(saved[1])


def test_screen_reading_flow():
    from unittest.mock import patch
    """Lecture d'écran : seulement en partie et jeu au premier plan, tableau rangé par manche."""
    import copy
    import time
    saved_rt = dict(vs._screen_rt)
    saved_scr = copy.deepcopy(vs._state["screen"])
    saved_live = copy.deepcopy(vs._state["live"])
    saved_cfg = dict(vs._cfg)
    saved_fg = vs._screen_foreground
    saved_ev = vs.SCREEN_EVENTS_PATH
    import tempfile
    from pathlib import Path
    vs.SCREEN_EVENTS_PATH = Path(tempfile.mkdtemp()) / "events.jsonl"
    step = vs._screen_step
    vs._screen_step = lambda now=None: 1.0      # le vrai fil de lecture (lancé par d'autres tests) reste à l'écart
    time.sleep(1.2)
    grabs = []

    class Cap:
        name = "faux"

        def grab(self):
            grabs.append(1)
            return "image"

        def close(self):
            grabs.append("close")

    allies = [{"ult": "ready", "k": 1, "d": 0, "a": 0, "credits": 5300, "me": True}] + \
             [{"ult": (1, 8), "k": 0, "d": 0, "a": 0, "credits": 100} for _ in range(4)]
    enemies = [{"ult": (0, 8), "k": 0, "d": 0, "a": 0, "credits": 800} for _ in range(5)]
    reading = {"ok": True, "shop": False, "score": [4, 3], "timer": 28, "spike": False,
               "alive": [5, 5], "credits": 4850, "scoreboard": [allies, enemies]}
    fake = types.SimpleNamespace(
        Capturer=Cap, read_frame=lambda f: dict(reading),
        team_summary=lambda t: {"credits": sum(p["credits"] for p in t),
                                "ults_ready": sum(p["ult"] == "ready" for p in t)})
    try:
        vs._screen_rt.update({"cap": None, "hud_mod": fake, "import_error": None, "idle_since": 0.0})
        vs._cfg.update({"enabled": True, "screen_read": True})
        now = time.time()
        vs._state["live"].update({"running": True, "state": "MENUS", "updated": now})
        vs._screen_foreground = lambda: True
        assert step(now) == 1.0 and not grabs                      # pas en partie
        vs._state["live"].update({"state": "INGAME", "score_ally": 4, "score_enemy": 3})
        vs._screen_foreground = lambda: False
        assert step(now) == 1.0 and not grabs                      # jeu en arrière-plan
        vs._screen_foreground = lambda: True
        assert step(now) == vs.SCREEN_PERIOD and grabs == [1]
        snap = vs.screen_snapshot()
        assert snap["active"] and snap["fresh"] and snap["hud"]["alive"] == [5, 5]
        assert "scoreboard" not in snap["hud"]
        sb = snap["scoreboard"]
        assert sb["round"] == 8, sb                                           # 4-3 : manche 8
        assert sb["summary"]["allies"]["credits"] == 5700
        assert sb["summary"]["enemies"]["credits"] == 4000
        assert snap["rounds"]["8"]["allies"]["ults_ready"] == 1
        with patch.object(vs, "start"):
            json.dumps(vs.snapshot()["screen"])                               # publiable en JSON
        vs._cfg["screen_read"] = False                                        # réglage coupé
        assert step(now + 1) == 1.0 and grabs == [1]
        step(now + 2 + vs.SCREEN_RELEASE_S)
        assert grabs[-1] == "close" and vs._screen_rt["cap"] is None          # capture libérée
        vs._screen_apply({"ok": True, "score": [0, 0]}, now, "autre-match")
        assert vs.screen_snapshot()["rounds"] == {}                           # nouveau match
        vs._screen_apply({"ok": False, "error": "image noire"}, now, "autre-match")
        assert vs.screen_snapshot()["error"] == "image noire"
        vs._cfg["screen_read"] = True
        vs._screen_rt.update({"hud_mod": None, "import_error": "valo_hud indisponible : test"})
        with patch.object(vs, "_screen_module", return_value=None):
            assert step(now) == 30.0 and "indisponible" in vs.screen_snapshot()["error"]
    finally:
        vs._screen_rt.clear()
        vs._screen_rt.update(saved_rt)
        vs._state["screen"] = saved_scr
        vs._state["live"].clear()
        vs._state["live"].update(saved_live)
        vs._cfg.clear()
        vs._cfg.update(saved_cfg)
        vs._screen_foreground = saved_fg
        vs._screen_step = step
        vs.SCREEN_EVENTS_PATH = saved_ev


def test_screen_events_log():
    """Journal des événements et stabilisation : une ligne par changement sûr, les lectures isolées
    écartées, et le tableau Tab de fin de manche compté pour la manche finie (score lu à l'écran)."""
    import copy
    import tempfile
    import time
    from pathlib import Path
    saved = (vs.SCREEN_EVENTS_PATH, vs.SCREEN_LOG_PATH, dict(vs._screen_rt), dict(vs._screen_ev),
             copy.deepcopy(vs._stab), copy.deepcopy(vs._state["screen"]), copy.deepcopy(vs._state["live"]),
             dict(vs._cfg), copy.deepcopy(vs._screen_log))
    d = Path(tempfile.mkdtemp())
    summ = lambda t: {"credits": sum(p["credits"] for p in t), "ults_ready": 0}
    try:
        vs.SCREEN_EVENTS_PATH, vs.SCREEN_LOG_PATH = d / "events.jsonl", d / "rounds.json"
        vs._screen_log.update(loaded=True, data={"v": 1, "matches": {}}, dirty=False)
        vs._screen_rt["hud_mod"] = types.SimpleNamespace(team_summary=summ)
        vs._screen_ev.update(last=None, tab=None, err=None)
        vs._state["screen"]["match"] = None
        vs._state["live"].update({"score_ally": 2, "score_enemy": 1})
        vs._cfg["screen_log"] = True
        now = time.time()
        hud = {"ok": True, "score": [2, 1], "timer": 80, "spike": False, "alive": [5, 5],
               "shop": False, "credits": 3900, "ult": (2, 8)}
        team = lambda c: [{"ult": (1, 8), "k": 0, "d": 0, "a": 0, "credits": c}] * 5
        ap = lambda h, t: vs._screen_apply(dict(h), now + t, "m1")
        ap(hud, 0)
        ap(dict(hud, timer=79), 1)                                       # chrono seul : rien
        h2 = dict(hud, timer=60, alive=[4, 5])
        ap(h2, 2)                                                        # un mort, vu une fois : pas encore
        ap(h2, 2.5)                                                      # vu deux fois : une ligne
        h3 = dict(h2, spike=True, timer=None)
        ap(h3, 3)                                                        # spike posée
        ap(dict(h3, credits=900), 3.5)                                   # crédits qui baissent hors menu : écartés
        ap(dict(h3, alive=[2, 5]), 4)                                    # -2 d'un coup, vu une fois : écarté
        ap(dict(h3, alive=[5, 5]), 4.5)                                  # remontée à 5 en pleine manche : écartée
        assert vs.screen_snapshot()["hud"]["alive"] == [4, 5] and vs.screen_snapshot()["hud"]["credits"] == 3900
        ap(dict(h3, scoreboard=[team(100), team(800)]), 5)               # tableau : une ligne
        ap(dict(h3, scoreboard=[team(100), team(800)]), 5.5)             # même tableau : rien
        vs._state["live"].update({"score_ally": 3})                      # fin de manche 4 (le client Riot suit)
        h4 = dict(h2, score=[3, 1], timer=6, spike=False)
        ap(dict(h4, scoreboard=[team(600), team(800)]), 7)               # tableau de fin de manche : manche 4
        assert vs.screen_snapshot()["post_round"] is True
        h5 = dict(h4, alive=[5, 5], timer=28, credits=6000)              # achat de la manche 5
        ap(dict(h5, scoreboard=[team(600), team(3000)]), 20)
        ap(dict(h5, scoreboard=[team(600), team(3000)]), 20.5)
        assert vs.screen_snapshot()["post_round"] is False
        ap({"ok": False, "error": "image noire"}, 21)
        ap({"ok": False, "error": "image noire"}, 22)
        lines = [json.loads(x) for x in vs.SCREEN_EVENTS_PATH.read_text(encoding="utf-8").splitlines()]
        kinds = [x["type"] for x in lines]
        # l'ultime n'est accepté qu'à la 2e lecture (d'où les lignes « hud » 2 et 10)
        assert kinds == ["match", "hud", "hud", "hud", "hud", "tab", "hud", "tab", "hud", "tab", "hud",
                         "erreur"], kinds
        assert lines[1]["round"] == 4 and lines[1]["score_riot"] == [2, 1] and lines[1]["ecarte"] == {"ult": [2, 8]}
        assert lines[3]["alive"] == [4, 5] and lines[4]["spike"] is True
        assert lines[5]["summary"]["allies"]["credits"] == 500
        assert lines[6]["round"] == 4 and lines[7]["round"] == 4         # fin de manche : encore la 4
        assert lines[8]["alive"] == [5, 5] and lines[8]["round"] == 5    # 5 contre 5 de l'achat : manche 5
        assert lines[9]["round"] == 5
        r = vs._screen_log["data"]["matches"]["m1"]["rounds"]
        assert r["4"]["last"]["enemies"]["credits"] == 4000 and r["5"]["first"]["enemies"]["credits"] == 15000
        # Un sort lancé, sans autre changement : une ligne tout de suite, avec les charges
        ch = {"Q": 2, "E": 1, "C": 2, "X": 0}
        h6 = dict(h5, timer=80, abilities={"Q": True, "E": True, "C": True, "X": False}, charges=ch)
        ap(h6, 25)
        ap(dict(h6, timer=79), 25.5)                                     # chrono seul : rien
        ap(dict(h6, charges=dict(ch, C=1)), 26)                          # une smoke : une ligne
        more = [json.loads(x) for x in vs.SCREEN_EVENTS_PATH.read_text(encoding="utf-8").splitlines()][len(lines):]
        assert [x.get("charges", {}).get("C") for x in more] == [2, 1], more
        lines += more
        vs._cfg["screen_log"] = False                                    # réglage coupé
        ap(dict(h5, alive=[4, 4]), 30)
        ap(dict(h5, alive=[4, 4]), 30.5)
        assert len(vs.SCREEN_EVENTS_PATH.read_text(encoding="utf-8").splitlines()) == len(lines)
    finally:
        (vs.SCREEN_EVENTS_PATH, vs.SCREEN_LOG_PATH, rt, ev, stab, scr, live, cfg, lg) = saved
        vs._screen_rt.clear(); vs._screen_rt.update(rt)
        vs._screen_ev.clear(); vs._screen_ev.update(ev)
        vs._stab.clear(); vs._stab.update(stab)
        vs._state["screen"] = scr
        vs._state["live"].clear(); vs._state["live"].update(live)
        vs._cfg.clear(); vs._cfg.update(cfg)
        vs._screen_log.clear(); vs._screen_log.update(lg)


def test_screen_killfeed():
    """Kill feed : une ligne vue deux lectures de suite devient une élimination (gardée pour la partie,
    notée au journal sans écraser l'heure) ; ton 4e kill de la manche fait flasher les LED."""
    import copy
    import tempfile
    import time
    from pathlib import Path
    import numpy as np
    import valo_killfeed
    saved = (vs.SCREEN_EVENTS_PATH, vs.SCREEN_LOG_PATH, dict(vs._screen_rt), dict(vs._screen_ev),
             copy.deepcopy(vs._stab), copy.deepcopy(vs._state["screen"]), copy.deepcopy(vs._state["live"]),
             dict(vs._cfg), dict(vs._kf_rt), sys.modules.get("led_fans"))
    d = Path(tempfile.mkdtemp())
    effets = []
    try:
        vs.SCREEN_EVENTS_PATH, vs.SCREEN_LOG_PATH = d / "events.jsonl", d / "rounds.json"
        vs._screen_ev.update(last=None, tab=None, err=None)
        vs._kf_rt["suivi"] = None
        vs._state["screen"]["match"] = None
        vs._state["live"].update({"score_ally": 2, "score_enemy": 1, "custom": False,
                                  "players": [{"team": "ally", "agent": "Reyna", "self": True}]})
        vs._cfg["screen_log"] = True
        sys.modules["led_fans"] = types.SimpleNamespace(effet=effets.append)
        assert vs.screen_my_agent() == "reyna"

        def ligne(case, nv, moi="tueur"):
            m = np.zeros((11, 30), bool)
            m[:, nv * 4:nv * 4 + 3] = True
            return {"case": case, "x": 1780 - case, "gauche": 1500, "tueur": "allie", "victime": "ennemi",
                    "moi": moi, "aide": False, "headshot": True, "mur": False, "icones": 0, "arme_forme": [60, 20],
                    "arme": "Vandal", "agent_tueur": "reyna", "agent_victime": None,
                    "_nom_t": np.ones((11, 20), bool), "_nom_v": m}
        now = time.time()
        hud = {"ok": True, "score": [2, 1], "timer": 80, "spike": False, "alive": [5, 5], "shop": False}
        vus = []
        for i in range(4):
            vus.append(ligne(i, i))
            vs._screen_apply(dict(hud, killfeed=list(vus)), now + 2 * i, "m1")
            vs._screen_apply(dict(hud, killfeed=list(vus)), now + 2 * i + 0.5, "m1")
        snap = vs.screen_snapshot()
        assert [k["serie"] for k in snap["kills"]] == [1, 2, 3, 4], snap["kills"]
        assert snap["kills"][0]["premier"] and snap["kills"][0]["manche"] == 4
        assert len(snap["killfeed"]) == 4 and "_nom_t" not in snap["killfeed"][0]
        assert effets == ["place"]
        lines = [json.loads(x) for x in vs.SCREEN_EVENTS_PATH.read_text(encoding="utf-8").splitlines()]
        kills = [x for x in lines if x["type"] == "kill"]
        assert len(kills) == 4 and kills[0]["round"] == 4 and kills[0]["t"].startswith("20"), kills[0]
        vs._screen_apply(dict(hud, killfeed=[]), now + 30, "m2")       # nouvelle partie : on repart de zéro
        assert vs.screen_snapshot()["kills"] == []
    finally:
        (vs.SCREEN_EVENTS_PATH, vs.SCREEN_LOG_PATH, rt, ev, stab, scr, live, cfg, kfrt, led) = saved
        vs._screen_rt.clear(); vs._screen_rt.update(rt)
        vs._screen_ev.clear(); vs._screen_ev.update(ev)
        vs._stab.clear(); vs._stab.update(stab)
        vs._state["screen"] = scr
        vs._state["live"].clear(); vs._state["live"].update(live)
        vs._cfg.clear(); vs._cfg.update(cfg)
        vs._kf_rt.clear(); vs._kf_rt.update(kfrt)
        if led is None:
            sys.modules.pop("led_fans", None)
        else:
            sys.modules["led_fans"] = led


def test_screen_stabilize_ult_and_mode():
    """Ultime : ne redescend qu'à 0, total stable ; lecture coupée hors parties à manches."""
    import copy
    saved = copy.deepcopy(vs._stab)
    try:
        vs._stab.clear()
        base = {"score": [1, 1], "alive": [5, 5], "shop": False, "credits": 800}
        st = lambda u, t: vs._screen_stabilize(dict(base, ult=u), t)[0]["ult"]
        assert st((4, 8), 0) is None                                     # total pas encore établi
        assert st((4, 8), 0.5) == [4, 8]
        assert st((2, 8), 1) == [4, 8] and st((2, 8), 1.5) == [4, 8]     # baisse non nulle : écartée
        assert st((4, 4), 2) == [4, 8]                                   # total impossible : écarté
        assert st((0, 8), 2.5) == [4, 8] and st((0, 8), 3) == [0, 8]     # ultime lancé : accepté
        assert st(None, 3.5) == [0, 8]                                   # illisible : on garde 3 s
        assert st(None, 7) is None
    finally:
        vs._stab.clear(); vs._stab.update(saved)
    assert vs.screen_round_mode({"queue_id": "competitive", "score_ally": 3, "score_enemy": 2})
    assert vs.screen_round_mode({"queue_id": "", "score_ally": None, "score_enemy": None})
    assert not vs.screen_round_mode({"queue_id": "deathmatch"})
    assert not vs.screen_round_mode({"queue_id": "hurm", "score_ally": 10, "score_enemy": 20})
    assert not vs.screen_round_mode({"queue_id": "", "score_ally": 2, "score_enemy": 90})


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"OK    {name}")
            except Exception as e:
                fails += 1
                print(f"ECHEC {name} : {e!r}")
    sys.exit(1 if fails else 0)
