"""Independent audit of committed replays and the actual offline viewer payload.

Run: python3 tests/completion_contract_audit.py replay.json [replay.json ...]
Add --viewer FILE.zip to authenticate its replays and offline HTML; supply
--require-kind KIND for each mechanic this checkpoint claims to exercise, and
--v1-engine ../v1/engine.py for independent schema-2 verification.
"""
import argparse
from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
from html.parser import HTMLParser
import importlib.util
import json
from pathlib import Path, PurePosixPath
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import engine


def check(condition, detail):
    if not condition:
        raise ValueError(detail)


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def digest(obj):
    return sha256(canonical(obj).encode()).hexdigest()


def load_other_engine(path, name):
    path = Path(path).resolve()
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@contextmanager
def engine_at(path):
    """Temporarily isolate sibling imports from an explicitly supplied engine snapshot."""
    if path is None:
        yield engine
        return
    path = Path(path).resolve()
    names = {p.stem for p in path.parent.glob("*.py")} | {"world", "civic", "society", "diplomacy", "orders"}
    saved = {n: sys.modules.pop(n) for n in names if n in sys.modules}
    sys.path.insert(0, str(path.parent))
    try:
        yield load_other_engine(path, "audit_frozen_engine")
    finally:
        sys.path.pop(0)
        for n in names:
            sys.modules.pop(n, None)
        sys.modules.update(saved)


def entities(state, key):
    data = state.get(key, {})
    if type(data) is list:
        check(all(type(value) is dict and type(value.get("id")) is str for value in data), f"{key}: not ID-bearing records")
        by_id = {value["id"]: value for value in data}
        check(len(by_id) == len(data), f"{key}: duplicate ID")
        return by_id
    check(type(data) is dict, f"{key}: not a dictionary")
    check(all(type(value) is dict and value.get("id", ref) == ref for ref, value in data.items()), f"{key}: mismatched ID")
    return data


def check_observation(observation, before, seat, tiles, mail_window=None):
    """Only enforce visibility from the committed decision-time state."""
    o = observation
    check(o["seat"] == seat and o["own"] == before["seats"][seat], f"{seat}: wrong own-seat snapshot")
    for tile_id, public in o["tiles"].items():
        check(tile_id in tiles, f"{seat}: tile outside scenario")
        seen = before["memory"][seat].get(tile_id)
        check(seen is not None, f"{seat}: tile absent from saved memory")
        check(public == {**seen, "status": "known" if seen["last_seen"] == before["turn"] else "stale"}, f"{seat}: stale or future tile data")
    check(set(o["tiles"]) == set(before["memory"][seat]), f"{seat}: observation lost memory tiles")
    check(all(seat in (offer["from"], offer["to"]) and offer in before["offers"] for offer in o["offers"]), f"{seat}: offer leak")
    check(all(seat in treaty["parties"] and treaty in before["treaties"] for treaty in o["treaties"]), f"{seat}: treaty leak")
    for key in ("fields", "units", "training", "water_sources"):
        current = {} if key == "water_sources" else entities(before, key)
        for ref, item in entities(o, key).items():
            owner = item.get("seat", item.get("owner"))
            tile_id = item.get("tile", item.get("at"))
            sight = item.get("sight", item.get("status", "known"))
            value = {k: v for k, v in item.items() if k not in {"sight", "last_seen"}}
            if owner == seat:
                check(ref in current and value == current[ref], f"{seat}: wrong own {key}/{ref}")
            else:
                memo = o["tiles"].get(tile_id, {})
                recorded = ([memo["water_source"]] if memo.get("water_source") else []) if key == "water_sources" else memo.get(key, [])
                check(memo.get("status") == sight and item.get("last_seen") == memo.get("last_seen") and value in recorded,
                      f"{seat}: {key}/{ref} has no exact decision-time memory record")
                if key == "units":
                    check(not set(value) & {"provisions", "shortages", "housed", "training_cost"},
                          f"{seat}: opposing group contains private supplies or housing data")
    if "civic" in o:
        world = before["civic"]
        local = o["civic"]
        check(local["reserve"] == world["reserves"][seat], f"{seat}: wrong private reserve view")
        for ref, item in local["projects"].items():
            check(item == world["projects"].get(ref) and item["seat"] == seat, f"{seat}: unrelated road project")
        for ref, item in local["roads"].items():
            check(item == world["roads"].get(ref) and (item["seat"] == seat or all(
                o["tiles"].get(t, {}).get("status") == "known" for t in item["endpoints"])), f"{seat}: unseen road")
        for ref, item in local["cargo"].items():
            check(item == world["cargo"].get(ref) and seat in (item["seller"], item["buyer"]), f"{seat}: unrelated cargo")
    if "society" in o:
        local = {k: v for k, v in o["society"].items() if k not in {"rules", "paths"}}
        check(local == before["society"][seat], f"{seat}: unrelated household records or future society state")
    if "diplomacy" in o:
        world, local = before["diplomacy"], o["diplomacy"]
        for ref, item in local["mail"].items():
            check(item == world["mail"].get(ref) and (item["from"] == seat or
                  item["to"] == seat and item["deliver_turn"] <= o["turn"]), f"{seat}: unrelated or premature message")
            check(mail_window is None or o["turn"] < item["deliver_turn"] + mail_window,
                  f"{seat}: message shown after its mail window")
        for ref, item in local["covenants"].items():
            check(item == world["covenants"].get(ref) and seat in (item["from"], item["to"]), f"{seat}: unrelated covenant")
        for ref, item in local["scouts"].items():
            check(item == world["scouts"].get(ref) and seat == item["seat"], f"{seat}: unrelated scout")
    if "settlement_development" in o:
        world, local = before["settlement_development"], o["settlement_development"]
        for key in ("projects", "colonies"):
            for ref, item in local[key].items():
                check(item == world[key].get(ref) and item["seat"] == seat,
                      f"{seat}: unrelated settlement cohort/provisions information")
    if "market" in o:
        m = before["market"]
        check(o["market"]["own"] == m["workshops"][seat],
              f"{seat}: other player's private workshop stock exposed")
        fields = ("id", "seat", "side", "good", "price", "placed", "expires")
        check(o["market"]["book"] == [{k: x[k] for k in fields} for _,x in sorted(m["book"].items())],
              f"{seat}: public order book exposes escrow or omits orders")
    if "ecology" in o:
        basin = o["ecology"]["basin"]
        local = before["ecology"]
        reality = local["basins"][basin["id"]]
        check(seat in (basin["upstream"], basin["downstream"]) and
              basin == {k: reality[k] for k in basin} and "allocations" not in basin and
              o["ecology"]["services"] == local["services"][seat] and
              o["ecology"]["own_last_allocation"] == reality["allocations"].get(seat),
              f"{seat}: watershed observation contains unauthorized or future information")
        check(set(o["ecology"]["soil"]) <= {fid for fid, field in o["fields"].items() if field["seat"] == seat},
              f"{seat}: other player's private soil status exposed")
    if "institutions" in o:
        local = {k: v for k, v in o["institutions"].items() if k not in {"rules", "eligibility_preview"}}
        check(local == before["institutions"][seat], f"{seat}: future or unrelated council record")
    if "generations" in o:
        local = o["generations"]
        w = before["generations"][seat]
        check(local["school"] == w["school"] and local["era"] == w["era"] and
              not any(k in local for k in ("residents", "other_seats")), f"{seat}: wrong age-cohort perspective")
        check(sum(sum(x[k] for k in ("young", "adult", "elder")) for x in local["by_location"].values()) ==
              before["seats"][seat]["population"], f"{seat}: observing someone else's population or omitting own residents")
    if "accords" in o:
        world = before["accords"]; local = o["accords"]
        allowed = {k: p for k, p in world["projects"].items() if seat in p["members"]}
        check(local["projects"] == allowed and local["petitions"] == {
            k: v for k, v in world["petitions"].items() if v["project"] in allowed},
            f"{seat}: multilateral budget or petition visible outside membership")
    for family, metadata in (("welfare", {"rules"}), ("mobility", {"rules", "wealth_bands"})):
        if family in o:
            check({k: v for k, v in o[family].items() if k not in metadata} == before[family][seat],
                  f"{seat}: other seats' or future {family} data exposed")
    if "finance" in o:
        f, local = before["finance"], o["finance"]
        check(local["own_loans"] == {k:v for k,v in f["loans"].items() if v["borrower"] == seat},
              f"{seat}: private terms exposed beyond borrower")
        check(all(local[k] == f[k] for k in ("pool_tokens","funded_tokens","fees_received","defaulted_principal")),
              f"{seat}: wrong public credit snapshot")
    if "culture" in o:
        c = before["culture"]
        local = {k:v for k,v in o["culture"].items() if k not in {"rules","exchanges"}}
        check(local == c["local"][seat] and o["culture"]["exchanges"] == {
            k:v for k,v in c["exchanges"].items() if v["from"]==seat or
            v["to"]==seat and v["status"]!="in_transit"}, f"{seat}: unseen or premature cultural transfer")
    if "municipal" in o:
        g, local = before["land_governance"][seat], o["municipal"]
        known = set(o["own_tiles"])
        check(all(local[k]==g[k] for k in ("leader","term","next_election","nominees","election")) and
              local["titles"] == {k:v for k,v in g["titles"].items() if k in known} and
              local["appeals"] == g["appeals"] and set(local["municipalities"]) == known and
              local["compacts"] == {k:v for k,v in g["compacts"].items() if set(v["endpoints"])<=known},
              f"{seat}: unrelated or future title/appeal/compact")
    if "transport" in o:
        w, local = before["transport"], o["transport"]
        check(local["projects"] == {k:x for k,x in w["projects"].items() if x["seat"]==seat} and
              local["offers"] == {k:x for k,x in w["offers"].items() if seat in (x["sender"],x["recipient"])
                                   and x["expires"]>=o["turn"]} and
              local["freight"] == {k:x for k,x in w["freight"].items() if seat in (x["sender"],x["recipient"])},
              f"{seat}: unauthorized, expired, or future freight details")
    if "resources" in o:
        loc=before["resources"]["groves"]; known=o["tiles"]
        check(o["resources"]["groves"]=={k:v for k,v in loc.items() if known.get(k,{}).get("status")=="known"}
              and set(o["resources"]["usable"]) <= set(o["resources"]["groves"]),
              f"{seat}: hidden/stale dynamic timber stocks exposed")
    if "recovery" in o:
        w=before["recovery"]; local=o["recovery"]; visible=o["tiles"]
        check(local["pacts"]=={k:v for k,v in w["pacts"].items() if seat in v["parties"]},
              f"{seat}: unrelated recovery pact")
        for k,x in local["sites"].items():
            original=w["sites"][k]; parties=(original["owner"],original["previous"],original["delegates_seat"])
            if seat in parties:
                check(x==original,f"{seat}: own recovery record differs")
            else:
                check(visible.get(k,{}).get("status")=="known" and x=={f:v for f,v in original.items() if f!="delegation_home"},
                      f"{seat}: unseen or private delegation home")
    if "revenue" in o:
        w=before["revenue"]; local=o["revenue"]
        check({k:v for k,v in local.items() if k not in {"active_today","authority_controls","history","rules"}}==w["local"][seat] and
              local["history"]=={k:v for k,v in w["assessments"].items() if v["recipient"]==seat},
              f"{seat}: unrelated local dues or future customs assessment")
    if "vital_records" in o:
        local=o["vital_records"]
        check({k:v for k,v in local.items() if k not in {"rules","age_totals"}}==before["vital_records"][seat] and
              sum(local["age_totals"].values())==before["seats"][seat]["population"],
              f"{seat}: another population's vital data or wrong total")
    if "infrastructure" in o:
        local={k:v for k,v in o["infrastructure"].items() if k not in {"rules","shock_now"}}
        check(local==before["infrastructure"][seat],f"{seat}: unrelated or future service state disclosed")
    if "migration" in o:
        w=before["migration"]; local=o["migration"]
        check(local["summary"]==w["summaries"][seat] and local["requests"]=={
            k:v for k,v in w["requests"].items() if seat in (v["source"],v["host"])},
              f"{seat}: migration identity or consent exposed to a nonparty")
    if "heritage" in o:
        w=before["heritage"][seat]; view=o["heritage"]
        check({k:v for k,v in view.items() if k not in {"memory_count","recent_memory","rules"}}==
              {k:v for k,v in w.items() if k!="memory"} and view["memory_count"]==len(w["memory"]) and
              view["recent_memory"]==w["memory"][-3:],f"{seat}: unrelated or future heritage state")
    if "habitat" in o:
        check(o["habitat"]["visible"]=={k:v for k,v in before["habitat"].items() if k in o["resources"]["groves"]},
              f"{seat}: a habitat value bypassed current grove visibility")
    if "contract_terms" in o:
        terms={(q["food"],q["timber"]) for q in o["contract_terms"]}
        for kind in ("offer_food","offer_timber"):
            for target in o["targets"][kind]:
                peer,q=target.split("@"); f,w=map(int,q.split(":"))
                check(peer in o["contacts"] and (f,w) in terms,f"{seat}: untranslated or undiscovered contract target")
    if "offered_terms" in o.get("diplomacy",{}):
        terms={(q["food"],q["turns"]) for q in o["diplomacy"]["offered_terms"]}
        for target in o["targets"]["offer_covenant"]:
            peer,q=target.split("@"); f,n=map(int,q.split(":"))
            check(peer in o["contacts"] and (f,n) in terms,f"{seat}: unknown covenant counterparty or invalid terms")
    if "arbitration" in o:
        w=before["arbitration"]["cases"]
        allowed={k:v for k,v in w.items() if seat in v["parties"] or v["authorized_turn"] is not None and seat==v["reviewer"]}
        check(o["arbitration"]["cases"]==allowed,f"{seat}: before-consent or unrelated arbitration evidence")
    for c in o.get("ceasefires", []):
        check(seat in c["parties"] and c in before["ceasefires"] and c["until"] >= o["turn"], f"{seat}: unrelated or expired ceasefire")


def replay(data, verifier):
    expected = data["replay_sha256"]
    check(digest({k: v for k, v in data.items() if k != "replay_sha256"}) == expected, "replay hash does not reconcile")
    check(digest(data["scenario"]) == data["scenario_sha256"], "scenario hash does not reconcile")
    check(verifier.verify(data), "engine replay verification failed")
    config = verifier.prepare(data["scenario"])
    seats = set(data["seats"])
    tiles = {t["id"] for t in data["tiles"]}
    check(len(tiles) == len(data["tiles"]) and len(seats) == 4, "invalid tile/seat count")
    check(len({s["home"] for s in data["seats"].values()}) == len(seats), "duplicate seat home")
    initial = data["initial"]
    rt=data.get("runtime",{}); plan=rt.get("seat_plan")
    if plan:
        from seat_plan import normalize,labels,parse_pasted_reply
        check(normalize(plan)==plan,"inference assignment is not a valid exact four-seat plan")
        check({s:data["seats"][s]["policy"] for s in data["seats"]}==labels(plan),"model assignments and viewer seat labels disagree")
        if data["mode"]=="manual-relay":
            check("not provider-attested" in rt["manual_model_identity"],"manual transfer claims provider-attested identity")
        else:
            check(all(v["mode"]=="local" and rt["assignments"][s]["id"].split(":")[0]==v["model"]
                      for s,v in plan["seats"].items()),"local weights do not match the explicitly selected models")

    ids = set()
    event_types = Counter()
    sources = Counter()
    before = initial
    interfaces = 0
    controls = None
    if any(log.get("interface_sha256") for row in data["turns"]
           for d in row["decisions"].values() for log in d.get("attempts", [])):
        from orders import model_grammar
        def controls(obs):
            return ({"grammar": model_grammar(obs, verifier.allowed_orders(obs))}
                    if obs.get("order_targets_version") else {"json_schema": verifier.action_schema(obs)})
    for idx, t in enumerate(data["turns"], 1):
        after = t["after"]
        check(t["turn"] == idx and after["turn"] == idx and t["before"] == before, f"turn {idx}: broken before/after chain")
        check(digest(after) == t["checkpoint_sha256"], f"turn {idx}: checkpoint hash mismatch")
        check(set(t["decisions"]) == set(t["observations"]) == seats, f"turn {idx}: missing seat")
        for seat, observation in t["observations"].items():
            check_observation(observation, before, seat, tiles, config.get("mail_window"))
            d = t["decisions"][seat]
            attempts = d.get("attempts", [])
            if controls and attempts:
                expected_interface = digest(controls(observation))
                for log in attempts:
                    check(log.get("interface_sha256") == expected_interface,
                          f"turn {idx}, {seat}: interface hash is not reproducible from actual observation")
                    interfaces += 1
            sources[d["source"]] += 1
            if d["source"] == "scripted":
                check(not d.get("attempts"), f"turn {idx}, {seat}: script mislabeled as inference")
            elif d["source"] == "manual-external":
                from orders import interpret
                check(data["mode"]=="manual-relay" and plan["seats"][seat]==d["assignment"] and
                      d["assignment"]["mode"]=="manual" and attempts and not attempts[-1].get("error") and
                      all(x.get("transport")=="user-pasted" and x.get("input")==verifier.prompt(observation) for x in attempts),
                      "manual action was not submitted against its own observation")
                pasted=parse_pasted_reply(attempts[-1]["output"])
                normalized=verifier.validate(pasted,observation)
                if observation.get("order_targets_version"):normalized=interpret(normalized,observation)
                check(pasted==d["raw_action"] and normalized==d["action"],"committed manual action differs from submitted JSON")
            elif d["source"] == "model":
                check(d.get("attempts") and not d["attempts"][-1].get("error"),
                      f"turn {idx}, {seat}: no successful inference response")
                accepted = json.loads(d["attempts"][-1]["output"])
                check(accepted == d.get("raw_action", d["action"]),
                      f"turn {idx}, {seat}: decision and raw accepted response differ")
            elif d["source"] == "fallback":
                check(d.get("attempts") and all(a.get("error") for a in d["attempts"]),
                      f"turn {idx}, {seat}: missing fallback reason")
        for event in t["events"]:
            eid, kind = event["id"], event["kind"]
            check(eid not in ids, f"turn {idx}: duplicate event {eid}")
            ids.add(eid)
            event_types[kind] += 1
            for key in ("tile", "target_tile"):
                check(event.get(key) is None or event[key] in tiles, f"turn {idx}: event {eid} points outside map")
        check_inventory(t, seats, config["rules"])
        if "fields" in before:
            check_world_transitions(t, tiles, config["rules"])
        if "civic" in before:
            check_civic_transitions(t, tiles)
        if "society" in before:
            check_society_transitions(t)
        if "diplomacy" in before:
            check_diplomacy_transitions(t)
        if "settlement_development" in before:
            check_settlement_transitions(t)
        if "market" in before:
            check_market_transitions(t)
        if "ecology" in before:
            check_ecology_transitions(t)
        if "institutions" in before:
            check_institution_transitions(t)
        if "generations" in before:
            check_generation_transitions(t)
        if "accords" in before:
            check_accord_transitions(t)
        check_extension_transitions(t)
        before = after
    c = config
    n = len(data["turns"]) // 2
    prefix = json.loads(json.dumps(data["turns"][:n], sort_keys=True))
    resumed = verifier.resume(c, prefix)
    for idx, old in enumerate(data["turns"][n:], n):
        reproduced = verifier.record(c, resumed, old["decisions"], idx)
        check(reproduced == old, f"turn {idx+1}: serialized checkpoint continuation differed")
        resumed = reproduced["after"]
    check(resumed == before, "restart produced a different final state")
    return {"turns": len(data["turns"]), "schema": data["schema_version"], "mode": data["mode"],
            "replay_sha256": expected, "final_state_sha256": digest(before),
            "restart_after_turn": n, "events": dict(sorted(event_types.items())), "sources": dict(sources),
            "verified_inference_interfaces": interfaces}


def verify_feature_fixture(data):
    """Tests a deliberately paired environmental contrast and an actual legality change."""
    check(data["mode"] == "scripted" and data["schema_version"] == 3, "expected the authored v3 mechanics fixture")
    dry_pairs = []
    blocked_contests = []
    for t in data["turns"]:
        harvests = [e for e in t["events"] if e["kind"] == "field_harvested" and e["dry_season"]]
        for dry in (e for e in harvests if e["water"] == "dry"):
            for wet in (e for e in harvests if e["water"] == "irrigated"):
                bd = t["before"]["fields"][dry["field"]]
                bw = t["before"]["fields"][wet["field"]]
                if bd["progress"] == bw["progress"] and dry["seat"] != wet["seat"]:
                    check(wet["food"] > dry["food"], "irrigation failed to improve paired drought yield")
                    check("irrigation" in t["before"]["seats"][wet["seat"]]["projects"] and
                          "irrigation" not in t["before"]["seats"][dry["seat"]]["projects"],
                          "paired field water label differs from built irrigation state")
                    dry_pairs.append({"turn": t["turn"], "dry": dry["food"], "irrigated": wet["food"]})
        for event in (e for e in t["events"] if e["kind"] == "ceasefire"):
            for peer, d in t["decisions"].items():
                a = d["action"]
                if peer != event["target_seat"] or a["order"] != "contest":
                    continue
                target = a["target"]
                if "@" not in target or target not in t["observations"][peer]["targets"]["contest"]:
                    continue
                tile = target.rsplit("@", 1)[1]
                check(t["before"]["ownership"].get(tile) == t["after"]["ownership"].get(tile),
                      "same-turn ceasefire failed to protect contested ownership")
                check(any(e["seat"] == peer and e["kind"] == "order_deferred" and
                          "peace" in e.get("reason", "") for e in t["events"]), "ceasefire deferred outcome was not attributable")
                blocked_contests.append({"turn": t["turn"], "tile": tile})
    check(dry_pairs and blocked_contests, "fixture omitted paired drought harvest or same-turn truce")
    return {"paired_drought_harvests": dry_pairs, "same_turn_ceasefire_blocks": blocked_contests}


def check_world_transitions(turn, tiles, rules):
    before, after = turn["before"], turn["after"]
    events = turn["events"]
    for state in (before, after):
        fields, units = entities(state, "fields"), entities(state, "units")
        check(len({f["tile"] for f in fields.values()}) == len(fields), f"turn {turn['turn']}: different fields overlap")
        check(all(obj["tile"] in tiles and obj["seat"] in state["seats"] for obj in (*fields.values(), *units.values())),
              f"turn {turn['turn']}: entity outside map or invalid owner")
        for seat, stock in state["seats"].items():
            housed = sum(u["housed"] for u in units.values() if u["seat"] == seat)
            assigned = sum(u["members"] for u in units.values() if u["seat"] == seat)
            check(housed == stock["lodging_used"] and assigned == stock["assigned_groups"] and stock["open_lodging"] >= 0,
                  f"turn {turn['turn']}: {seat} housing/recruitment does not reconcile")
            check(stock["open_lodging"] + housed + stock["population"] == stock["shelter"],
                  f"turn {turn['turn']}: {seat} shelter balance mismatch")
    costs = rules["cost_effort_timber"]
    for event in events:
        k, s = event["kind"], event["seat"]
        f, u = event.get("field"), event.get("unit")
        if k == "field_planted":
            a = after["fields"][f]
            check(a["status"] == "planted" and a["progress"] == 0 and a["tile"] == event["tile"] and a["seat"] == s,
                  "plant event did not register the field at the recorded location")
            check(event["deltas"] == {"timber": -costs["plant"][1]}, "one-time planting charge differs")
        elif k == "field_tended":
            b, a = before["fields"][f], after["fields"][f]
            check(a["status"] == "tended" and a["progress"] == b["progress"] + 1 == event["progress"],
                  "tend event did not advance persisted work exactly once")
        elif k == "field_harvested":
            b, a = before["fields"][f], after["fields"][f]
            check(b["status"] == "tended" and a["status"] == "harvested" and
                  a["water"] == event["water"] and a["reserve"] == event["food"] == event["deltas"]["food"],
                  "harvest, water and stock receipt do not agree")
        if k in ("field_tended","field_harvested") and event.get("standing"):
            prior=before["fields"][f];put=after["fields"][f]
            assigned=[e for e in events if e["kind"]=="production" and e["seat"]==s and e.get("standing_field")==f]
            action=turn["decisions"][s]["action"]
            check(prior.get("standing") and action["farm"]>=1 and event["farm_workers"]==1 and
                  len(assigned)==1 and assigned[0]["direct_farm_workers"]==action["farm"]-1 and
                  put["progress"]==prior["progress"]+1 and put.get("standing")== (k=="field_tended"),
                  "standing field work lacked a booked assigned farmer or correct progress")
        elif k == "group_recruited":
            a = after["units"][u]
            check(u not in before["units"] and a["status"] == "training" and a["members"] == event["members"]
                  and event["deltas"]["workers"] == -event["members"] and event["deltas"]["timber"] == -costs["recruit"][1],
                  "recruitment, unit members and one-time ledger do not agree")
        elif k == "group_trained":
            b, a = before["units"][u], after["units"].get(u)
            check(b["status"] == "training" and event["progress"] == b["progress"] + 1 and (a is None or a["progress"] == event["progress"]),
                  "training did not advance exactly once")
        elif k == "group_moved":
            b, a = before["units"][u], after["units"].get(u)
            ox, oy = map(int, event["tile"].split("-")[1:])
            nx, ny = map(int, event["target_tile"].split("-")[1:])
            check(b["status"] != "training" and abs(ox-nx)+abs(oy-ny) == 1 and b["tile"] == event["tile"] and
                  (a is None or a["tile"] == event["target_tile"]) and event["deltas"]["food"] == -event["food"],
                  "movement was not a recorded one-tile move or was not charged")
        elif k == "group_upkeep":
            check(event["food"] >= 0 and event["shortfall"] >= 0 and event["deltas"]["food"] == -event["food"],
                  "group-upkeep payment is not the recorded charge")
        elif k == "group_disbanded":
            check(u not in after["units"] and event["deltas"]["workers"] == event["members"],
                  "disbanding did not release recorded members to work")
        elif k == "ceasefire":
            matching = [f for f in after["ceasefires"] if f["id"] == event["ceasefire"]]
            check(len(matching) == 1 and s in matching[0]["parties"] and event["until"] == matching[0]["until"],
                  "ceasefire was not recorded exactly once")


def check_society_transitions(t):
    b, a = (t[k] for k in ("before", "after"))
    for seat, p in a["society"].items():
        before_p = b["society"][seat]
        cohorts = p["cohorts"]
        stock = a["seats"][seat]
        check(sum(x["population"] for x in cohorts.values()) == stock["population"], "household population total does not reconcile")
        check(all(0 <= x["worker_base"] <= x["population"] <= x["shelter"] for x in cohorts.values()),
              "household labor or shelter exceeds available people/space")
        e = [ev for ev in t["events"] if ev["seat"] == seat]
        household = [ev for ev in e if ev["kind"] == "household_meals"]
        meals = [ev for ev in e if ev["kind"] == "meals"]
        check(len(meals) == 1 and {ev["cohort"] for ev in household} == set(cohorts) and len(household) == len(cohorts),
              "household access omitted or duplicated a cohort")
        check(sum(ev["private"] for ev in household) == meals[0]["food"] and
              sum(ev["public"] for ev in household) == meals[0].get("public_food", 0) and
              sum(ev["missing"] for ev in household) == meals[0]["unfed"], "household access differs from seat allocation")
        for ev in household:
            ref = ev["cohort"]
            check(ev["private"] + ev["public"] == ev["supplied"] and
                  ev["missing"] + ev["supplied"] == ev["demand"] == before_p["cohorts"][ref]["population"],
                  "household meals exceeded booked demand or changed a previous cohort")
            check(cohorts[ref]["fed"] == ev["supplied"] and cohorts[ref]["worker_loss"] == ev["worker_loss"],
                  "household record disagrees with state impact")
        check(sum(x["worker_base"] for x in cohorts.values()) >= stock["workers"] + stock["assigned_groups"],
              "household workforce created extra workers")
        for ev in e:
            kind = ev["kind"]
            if kind == "study_started":
                check(before_p["study"] is None and p["study"]["id"] == ev["study"] and p["study"]["progress"] == 0 and
                      ev["deltas"]["timber"] == -t["observations"][seat]["society"]["paths"][ev["study"]]["timber"],
                      "study queue or one-time timber booking is wrong")
            elif kind == "study_worked":
                check(p["study"]["progress"] == before_p["study"]["progress"] + 1 and not ev["deltas"],
                      "studying changed progress incorrectly or repaid")
            elif kind == "study_completed":
                check(p["study"] is None and ev["study"] in p["capabilities"] and
                      ev["study"] not in before_p["capabilities"] and not ev["deltas"],
                      "capability did not unlock exactly once without extra charge")


def check_diplomacy_transitions(t):
    b, a = (t[k]["diplomacy"] for k in ("before", "after"))
    for e in t["events"]:
        s, peer, kind = e["seat"], e["target_seat"], e["kind"]
        if "note" in e:
            record = a["mail"][e["note"]]
            check(set(e["private_to"]) == {record["from"], record["to"]}, "note event leaked beyond parties")
            if kind == "note_sent":
                check(e["note"] not in b["mail"] and s == record["from"] and
                      record["sent_turn"] == t["turn"] < record["deliver_turn"] and peer == record["to"],
                      "note dispatch bypassed timing or addressed the wrong peer")
                check(all(e["note"] not in o["diplomacy"]["mail"] for o in t["observations"].values()),
                      "note was present in the decision-time snapshots of its own dispatch turn")
            elif kind == "note_arrived":
                check(s == record["to"] and record["deliver_turn"] == t["turn"] and peer == record["from"],
                      "delivered note has inconsistent timing or peer")
                check(t["observations"][s]["diplomacy"]["mail"].get(e["note"]) == record,
                      "recipient lacked the note at its documented delivery decision")
            elif kind == "note_lapsed":
                check(s == record["to"] and peer == record["from"] and record["deliver_turn"] < t["turn"] and
                      b["mail"].get(e["note"]) == record,
                      "lapsed note has inconsistent timing or peer, or its record changed")
                check(all(e["note"] not in t["observations"][x]["diplomacy"]["mail"] for x in (s, peer)),
                      "a party still saw the note in the round it lapsed")
        if "covenant" in e:
            cid = e["covenant"]
            p = a["covenants"][cid]
            check(set(e["private_to"]) == {p["from"], p["to"]}, "covenant event leaked beyond parties")
            if kind in {"covenant_fulfilled", "covenant_breached"}:
                check(t["turn"] in b["covenants"][cid]["due"] and
                      p["history"] == b["covenants"][cid]["history"] + [
                          {"turn": t["turn"], "state": kind.removeprefix("covenant_")}],
                      "covenant resolution not linked to scheduled obligation")
            if "terms" in p:
                z=p["terms"]
                if kind=="covenant_offered":
                    check(z in t["observations"][s]["diplomacy"]["offered_terms"] and z==e["terms"],
                          "covenant recorded terms other than the party's selected public schedule")
                else:
                    check(z==b["covenants"][cid]["terms"], "a party unilaterally edited covenant terms")
                if kind=="covenant_accepted":
                    check(p["due"]==list(range(t["turn"]+1,t["turn"]+1+z["turns"])),
                          "accepted covenant due schedule does not match negotiated length")
                if kind=="covenant_fulfilled":
                    check(e["transfers"]=={p["from"]:{"food":-z["food"]},p["to"]:{"food":z["food"]}},
                          "fulfilled transfer did not match accepted grain quote")
            if kind == "covenant_withdrawn":
                check(p["status"] == "withdrawn" and p["ended_turn"] == t["turn"],
                      "covenant withdrawal did not end obligation")


def check_settlement_transitions(t):
    bs, astate = (t[k] for k in ("before", "after"))
    b, a = (v["settlement_development"] for v in (bs, astate))
    towns = {s["id"]: s for s in astate["settlements"]}
    for seat, stock in astate["seats"].items():
        local = [v for v in a["colonies"].values() if v["seat"] == seat]
        check(towns["home-"+seat]["population"] + sum(x["population"] for x in local) == stock["population"],
              "outpost duplicated household population")
        for town in local:
            # Settlement provisioning is booked before later vital events. Reverse
            # only resulting births/exits to reconstruct the contemporaneous mouths.
            pop_delta=sum(e.get("deltas",{}).get("population",0) for e in t["events"]
                          if e["seat"]==seat and e.get("location")==town["id"] and
                          e["kind"] in ("vital_birth","vital_lifespan_ended"))
            check(town["population"] == towns[town["id"]]["population"] <= town["shelter"] and
                  town["meals_served"] + town["meals_missing"] == town["population"]-pop_delta,
                  "outpost shelter or contemporaneous local meals disagree with its population ledger")
            check(town["public_meals"] <= town["meals_served"] <=
                  astate["society"][seat]["cohorts"][town["cohort"]]["fed"], "outpost double-counted household meal allotments")
    for e in t["events"]:
        k, s, ref = e["kind"], e["seat"], e.get("settlement")
        if k == "colony_queued":
            p = a["projects"][ref]
            check(ref not in b["projects"] and ref not in b["colonies"] and p["paid_food"] == -e["deltas"]["food"]
                  and p["paid_timber"] == -e["deltas"]["timber"], "colony queue missing single reservation")
        elif k == "colony_worked":
            check(a["projects"][ref]["work_done"] == b["projects"][ref]["work_done"]+1 and not e["deltas"],
                  "colony work did not advance or duplicate-charged supplies")
        elif k == "colony_founded":
            check(ref in b["projects"] and ref not in a["projects"] and ref not in b["colonies"] and
                  towns[ref]["development"] == "inhabited" and a["colonies"][ref]["population"] == e["relocated"] and
                  e["deltas"] == {"shelter": a["colonies"][ref]["shelter"]}, "colony completion did not relocate people once")
        elif k == "colony_provisioned":
            check(not e["deltas"], "local meal overlay also charged the reserve")
        elif k == "colony_cancelled":
            check(ref not in a["projects"] and not e["deltas"], "colony cancellation left a project or unexpected refund")


def check_extension_transitions(t):
    b, a, events = t["before"], t["after"], t["events"]
    if "arbitration" in b:
        prior,new=(w["arbitration"]["cases"] for w in (b,a))
        for ev in (x for x in events if x["kind"].startswith("arbitration_") and x.get("case")):
            ref=ev["case"]; k=ev["kind"]; case=new[ref]
            allowed=set(case["parties"])
            if case["authorized_turn"] is not None and k!="arbitration_consented":allowed.add(case["reviewer"])
            check(set(ev["private_to"])==allowed,"arbitration event audience exceeds recorded permission")
            if k=="arbitration_requested":
                check(ref not in prior and case["evidence"] is None and case["status"]=="awaiting_consent",
                      "arbitration request opened unpublished evidence early")
            elif k=="arbitration_authorized":
                allowed_fields={"covenant","respondent","claimant","offered_turn","accepted_turn","installment"}
                evidence=case["evidence"]
                check(case["authorized_turn"]==t["turn"] and set(case["consents"])==set(case["parties"]) and
                      set(evidence)==allowed_fields and set(evidence["installment"])=={"turn","state","food_due"},
                      "arbitration authority or private evidence minimization not established")
            elif k=="arbitration_settled":
                food=ev["food_paid"]
                check(prior[ref]["status"]=="authorized" and case["reviewer"]==ev["seat"] and
                      ev["seat"] not in case["parties"] and 0<food<=case["max_food"] and
                      case["outcome"]["food_paid"]==food and ev["transfers"]=={
                          case["respondent"]:{"food":-food},case["claimant"]:{"food":food}},
                      "arbitration award lacked proper authority or actual funding")
            elif k in {"arbitration_unfunded","arbitration_withdrawn","arbitration_expired","arbitration_dismissed"}:
                check(not ev.get("transfers"),"closed unawarded review moved food")
    if "migration" in b:
        old,new=b["migration"],a["migration"]
        for k,q in new["requests"].items():
            pre=old["requests"].get(k,{})
            moves=[e for e in events if e.get("request")==k and e["kind"].startswith("migration_")]
            source,host,pid=q["source"],q["host"],q["resident"]
            check(all(set(e["private_to"])=={source,host} and e["resident"]==pid for e in moves),
                  "migration event revealed identity or consent beyond counterparties")
            for e in moves:
                kind=e["kind"]; d=e["deltas"]; now=t["turn"]
                if kind=="migration_proposed":
                    check(not pre and q["status"]=="proposed" and q["proposed_turn"]==now and
                          d=={"timber":-q["timber_escrow"]} and q["timber_escrow"]>0, "migration proposal escrow was not booked once")
                elif kind=="migration_scheduled":
                    check(pre["status"]=="proposed" and q["status"]=="scheduled" and e["seat"]==host and
                          q["accepted_turn"]==now<q["due_turn"] and q["timber_escrow"]==pre["timber_escrow"] and not d,
                          "host consent did not create a distinct future-dated scheduled outcome")
                elif kind in {"migration_cancelled","migration_expired","migration_failed"}:
                    check(pre["status"] in ("proposed","scheduled") and q["status"]==kind.removeprefix("migration_") and
                          q["timber_escrow"]==0 and d=={"timber":pre["timber_escrow"]} and not any(
                          x["kind"] in ("migration_arrived","migration_departed") for x in moves),
                          "migration failure did not refund exactly once or erroneously completed")
            if any(e["kind"]=="migration_arrived" for e in moves):
                check(Counter(e["kind"] for e in moves)==Counter(["migration_arrived","migration_departed"]) and
                      pre["status"]=="scheduled" and q["status"]=="completed" and q["finished_turn"]==q["due_turn"]==t["turn"] and
                      q["timber_escrow"]==0 and q["timber_spent"]==pre["timber_escrow"],
                      "migration completion failed to spend its reserve once or pair population postings")
                origin=b["generations"][source]["residents"][pid]; person=a["generations"][host]["residents"][pid]
                check(pid not in a["generations"][source]["residents"] and pid not in b["generations"][host]["residents"] and
                      all(person[x]==origin[x] for x in ("id","birth_index","entered_turn","occupation")) and
                      person["place"]==q["destination_home"] and person["cohort"]==q["host_cohort"] and
                      person["migration_lineage"][-1]=={"request":k,"turn":t["turn"],"from":source,"to":host,
                          "origin":q["source_home"],"destination":q["destination_home"]},
                      "migration duplicated a resident or changed immutable identity/provenance")
                check(sum(e["deltas"]["population"] for e in moves)==0 and
                      next(e for e in moves if e["kind"]=="migration_arrived")["deltas"]["food"]==-q["host_food_paid"],
                      "migration minted population or omitted host food payment")
        for seat,summary in new["summaries"].items():
            for k,ev in (("moved_in","migration_arrived"),("moved_out","migration_departed")):
                check(summary[k]-old["summaries"][seat][k]==sum(e["kind"]==ev and e["seat"]==seat for e in events),
                      "migration summary contradicts actual committed transfers")
    if "heritage" in b:
        for seat,now in a["heritage"].items():
            was=b["heritage"][seat]
            check({k:(v["identity"],v["language"]) for k,v in now["groups"].items()}==
                  {k:(v["identity"],v["language"]) for k,v in was["groups"].items()}, "study or ceremony replaced a founding identity")
            check(now["memory"][:len(was["memory"])]==was["memory"],"institutional memory rewrote a historical record")
            for e in (e for e in events if e["seat"]==seat):
                kind=e["kind"]
                if kind=="expressive_work_created":
                    work=now["art"][e["cohort"]]
                    check(work["id"]==e["work"] and work["language"]==now["groups"][e["cohort"]]["language"],
                          "expressive work severed local language lineage")
                if kind=="ceremonial_gathering_held":
                    check(e["private_to"]==[seat] and e["deltas"]=={"food":-1} and all(
                          a["society"][seat]["cohorts"][k]["fed"]>=v>0 and
                          a["society"][seat]["cohorts"][k]["missing"]==0 for k,v in e["attendance"].items()),
                          "ceremonial attendance booked without allowed meals or private lineage")
                if kind=="localized_archive_read":
                    check(e["archive"] in was["interpreted"] and e["archive"] not in was["readings"] and
                          e["education_delta"]==now["readings"][e["archive"]]["academy_education"]==2 and
                          a["culture"]["local"][seat]["education_points"]-b["culture"]["local"][seat]["education_points"]==2,
                          "archive reading had no exact lasting educational effect or repeated points")
    if "infrastructure" in b:
        for seat, local in a["infrastructure"].items():
            e=[x for x in events if x["seat"]==seat and x.get("module")=="infrastructure"]
            n=sum(x.get("deltas",{}).get("boards",0) for x in e)
            check(local["boards"]-b["infrastructure"][seat]["boards"]==n and local["boards"]>=0,
                  "workshop board buffer duplicated or lost stock")
            paid=[x for x in e if x["kind"]=="service_paid"]
            products=[x for x in e if x["kind"] in ("mill_produced","joinery_produced")]
            check(len(paid)<=1 and bool(paid)==bool(products), "unproductive service spent fuel or unpaid workshop produced")
            if products:
                check(local["hub"]["enabled"] and not local["hub"]["faulted"], "faulted or paused hub supplied workshop")
                for item in (local["mill"],local["joinery"]):
                    if item and item.get("on"):
                        check(all(edge in a["civic"]["roads"] and a["civic"]["roads"][edge]["condition"]=="open"
                                  for edge in item["road_edges"]), "workshop received service across an unavailable road")
    if "habitat" in b:
        rules=next(iter(t["observations"].values()))["habitat"]["rules"]
        draw=Counter()
        changed={}
        for ev in events:
            k=ev.get("habitat")
            if ev["kind"]=="forest_stock_drawn":
                draw[ev["grove"]]-=ev["stock_delta"]
            if ev["kind"]=="habitat_changed":
                check(k not in changed,"habitat changed twice in one turn")
                changed[k]=ev
            if ev["kind"]=="habitat_order_committed":
                seat=ev["seat"]
                check(a["ownership"].get(k)==seat and k in t["observations"][seat]["targets"][ev["order"]],
                      "habitat order bypassed ownership or authorized target scope")
                if ev["order"]=="restore_habitat":
                    check(ev["deltas"]=={"timber":-rules["restore_timber"]} and
                          a["habitat"][k]["restore_until"]==t["turn"]+rules["restoration_duration"] and
                          a["resources"]["groves"][k]["rest_until"]==a["habitat"][k]["restore_until"],
                          "paid habitat restoration failed to reserve time/materials or close the grove")
        for k,row in a["habitat"].items():
            before=b["habitat"][k]
            rest=row["restore_until"]>=t["turn"]
            if before["restore_until"]>=t["turn"]:
                check(draw[k]==0,"grove cut while a previously active restoration was in force")
            x,y=map(int,k.split("-")[1:])
            adjacent=[f"t-{u:02d}-{v:02d}" for u,v in ((x-1,y),(x+1,y),(x,y-1),(x,y+1))]
            nearby=[b["habitat"][ref]["quality"] for ref in adjacent if ref in b["habitat"]]
            recovery=(2 if rest else int(bool(row["protected_by"] and t["turn"]%2==0 and
                                               (not nearby or max(nearby)>=4))))
            n=max(rules["quality_min"],min(rules["quality_max"],before["quality"]-
                 int(draw[k]>=rules["stress_cut_at"])+recovery))
            check(row["quality"]==n and (k in changed)==(n!=before["quality"]),
                  "habitat output did not follow measured removals/protection/rest")
            if k in changed:
                ev=changed[k]
                check((ev["quality_before"],ev["quality_after"],ev["counted_cut"],ev["scheduled_rest"])==
                      (before["quality"],n,draw[k],rest),"habitat event not attributable to actual restoration/extraction")
    if "resources" in b:
        old,new=(x["resources"]["groves"] for x in (b,a))
        draw=Counter(); per_seat=Counter()
        rules=next(iter(t["observations"].values()))["resources"]["rules"]
        for ev in events:
            if ev["kind"]=="forest_stock_drawn":
                k,s=ev["grove"],ev["seat"]
                check(k in t["observations"][s]["resources"]["usable"] and ev["stock_delta"]<0,
                      "unseen or incorrectly booked grove draw")
                draw[k]-=ev["stock_delta"];per_seat[s]-=ev["stock_delta"]
            elif ev["kind"]=="production":
                check(ev["timber"]-ev["timber_from_land"]==per_seat[ev["seat"]], "wood output mismatches registry draw")
        for k,x in old.items():
            y=new[k];renew=(rules["resting_renewal"] if y["rest_until"]>=t["turn"] else rules["natural_renewal"])
            check(draw[k]<=x["stock"] and y["stock"]==min(rules["forest_capacity"],x["stock"]-draw[k]+renew),
                  "finite natural stock overdrawn or regrowth not accounted")
    if "recovery" in b:
        new=a["recovery"]
        for ev in events:
            k,s,site=ev["kind"],ev["seat"],ev.get("tile")
            if k=="civic_administration_suspended":
                x=new["sites"][site]
                check(x["owner"]==s and x["administration"] is None and x["status"]=="suspended",
                      "abstract ownership automatically transferred administration")
            if k=="civic_services_reopened":
                x=new["sites"][site]
                check(x["status"]=="reopened" and x["administration"]==s and x["completion"]==t["turn"],
                      "civilian service did not reopen after paid recovery")
            if k=="recovery_pact_ratified":
                x=new["pacts"][ev["pact"]]
                check(x["ratified_turn"]==t["turn"] and x["confirmed"]==x["parties"],
                      "peace ratified without both independent confirmations")
    if "revenue" in b:
        old,new=b["revenue"],a["revenue"]
        for seat, vals in new["local"].items():
            es=[e for e in events if e["seat"]==seat]
            d=Counter()
            for ev in es:
                if ev["kind"] in {"public_dues","customs_assessed"}:
                    assert_id=ev["assessment"]; row=new["assessments"][assert_id]
                    g=row["asset"]; paid=row["collected"]
                    check(assert_id not in old["assessments"] and row["turn"]==t["turn"] and
                          row["recipient"]==seat and ev["deltas"]=={g:-paid,"public_"+g:paid},
                          "revenue duplicated assessment or booked only one side")
                    d[g]+=paid
                    if ev["kind"]=="customs_assessed":
                        key=ev["cargo"]
                        check(any(x["kind"] in ("freight_delivered","cargo_delivered") and
                              key==x.get("freight",x.get("cargo")) for x in events) and
                              row["assessed"]==row["delivered"]*row["rate"]//100,
                              "customs assessed on something other than actually delivered freight or rounded incorrectly")
                elif ev["kind"]=="revenue_policy_set":
                    check(vals["pending"][ev["policy"]]=={"rate":ev["rate"],"effective_turn":t["turn"]+1},
                          "rate change took effect prematurely")
            for g,n in vals["treasury"].items():
                check(n-old["local"][seat]["treasury"][g]==d[g], "local public revenue balance mismatch")
    if "vital_records" in b:
        for seat, local in a["vital_records"].items():
            es=[e for e in events if e["seat"]==seat and e["kind"] in ("vital_birth","vital_lifespan_ended")]
            old=b["vital_records"][seat]
            check(sum(e["kind"]=="vital_birth" for e in es)==local["births"]-old["births"] and
                  sum(e["kind"]=="vital_lifespan_ended" for e in es)==local["lifespan_ends"]-old["lifespan_ends"],
                  "vital records do not reconcile separately from migration")
            check(all(e["private_to"]==[seat] and e["deltas"]=={"population":1 if e["kind"]=="vital_birth" else -1}
                      for e in es), "vital event published or counted twice")
    if "transport" in b:
        old,new=b["transport"],a["transport"]
        for ref in new["freight"]:
            r, q = old["freight"].get(ref,{}), new["freight"][ref]
            es = [e for e in events if e.get("freight")==ref]
            check(all(set(e.get("participants", ())) == {q["sender"], q["recipient"]} for e in es),
                  "freight event participants do not match manifest")
            escrow = sum(e.get("deltas", {}).get("freight_food",0) for e in es)
            check(q["food_reserved"]-r.get("food_reserved",0)==escrow, "freight escrow double-booked or missing")
            for e in es:
                kind=e["kind"]; d=e["deltas"]
                if kind=="freight_dispatched":
                    check(not r and q["status"]=="traveling" and q["eta_turn"]==t["turn"]+q["route"]["duration_turns"]
                          and q["step_index"]==0 and q["step_elapsed"]==0 and d["food"]==-d["freight_food"],
                          "dispatch moved prematurely or failed to reserve exact sender food")
                    steps=q["route"]["steps"]
                    check(sum(x["turns"] for x in steps)==q["route"]["duration_turns"] and all(
                        x["to"]==y["from"] for x,y in zip(steps,steps[1:])), "freight route disconnected or ETA invalid")
                    for step in steps:
                        if step["mode"]=="transfer":
                            check(all(step["port"] in t["observations"][s]["transport"]["ports"]
                                      for s in (q["sender"],q["recipient"])), "port transfer not jointly charted")
                elif kind=="freight_held":
                    check(q["eta_turn"]==r["eta_turn"]+1 and q["tile"]==r["tile"] and not d, "held freight moved, credited or failed to delay")
                elif kind=="freight_delivered":
                    check(r["status"]!="delivered" and q["status"]=="delivered" and
                          q["delivered_turn"]==q["eta_turn"]==t["turn"] and e["seat"]==q["recipient"] and
                          d["food"]==-d["freight_food"], "freight delivery timing or credit is false")
        for e in events:
            if e["kind"]=="port_queued":
                p=new["projects"][e["port"]]
                check(e["port"] not in old["projects"] and p["paid_food"]==-e["deltas"]["food"] and
                      p["paid_timber"]==-e["deltas"]["timber"], "port work failed single booking")
            if e["kind"]=="port_opened":
                check(e["port"] not in new["projects"] and new["ports"][e["port"]]["open"] and not e["deltas"],
                      "completed port did not open or was charged twice")
    if "finance" in b:
        old,new=b["finance"],a["finance"]
        credits=[e for e in events if e["kind"].startswith("credit_")]
        check(new["pool_tokens"]-old["pool_tokens"]==sum(e.get("deltas",{}).get("credit_pool",0) for e in credits) and
              new["pool_tokens"]>=0, "public credit pool imbalance")
        for e in credits:
            kind=e["kind"]; d=e.get("deltas",{})
            check(d.get("tokens",0)==-d.get("credit_pool",0), "credit transfer is not zero-sum")
            if e.get("loan"):
                x=new["loans"][e["loan"]]
                check(e["private_to"]==[x["borrower"]], "a borrower's obligation was disclosed to another seat")
                if kind=="credit_issued":
                    check(e["loan"] not in old["loans"] and x["owed"]==x["principal"]+x["fee"] and
                          not any(y["kind"]=="credit_freeze" for y in credits), "credit issue violates terms or freeze")
                if kind=="credit_defaulted":
                    check(x["status"]=="defaulted" and x["due_turn"]==t["turn"] and not d,
                          "default fabricated a collection or closed before deadline")
    if "culture" in b:
        for seat, local in a["culture"]["local"].items():
            old=b["culture"]["local"][seat]
            check({k:v["initial_identity"] for k,v in local["traditions"].items()}=={
                   k:v["initial_identity"] for k,v in old["traditions"].items()}, "culture exchange overwrote local identities")
        for e in (e for e in events if e["kind"]=="practice_delivered"):
            x=a["culture"]["exchanges"][e["exchange"]]
            check(x["status"]=="delivered" and x["expected_turn"]==t["turn"] and
                  set(e["private_to"])=={x["from"],x["to"]}, "culture delivery wrong date or audience")
    for seat in a["seats"]:
        es=[e for e in events if e["seat"]==seat]
        if "welfare" in b:
            old,new=b["welfare"][seat],a["welfare"][seat]
            check(sum(x["stock"] for x in new["stock"])-sum(x["stock"] for x in old["stock"])==
                  sum(e.get("variety_delta",0) for e in es), "meal variety stock lost or double-booked")
            for ref,state in new["cohorts"].items():
                check(state["served_meals"]==a["society"][seat]["cohorts"][ref]["fed"] and
                      state["variety"]<=state["served_meals"], "variety counted as extra meals")
        if "mobility" in b:
            old,new=b["mobility"][seat],a["mobility"][seat]
            total=lambda x:x["treasury"]+x["cooperative"]["escrow"]+sum(y["savings"] for y in x["accounts"].values())
            check(total(old)==total(new) and new["treasury"]>=0, "livelihood transfer minted or lost credits")
            check(new["treasury"]-old["treasury"]==sum(e.get("treasury_delta",0) for e in es) and
                  new["cooperative"]["escrow"]-old["cooperative"]["escrow"]==sum(e.get("escrow_delta",0) for e in es),
                  "mobility treasury or cooperative escrow changes not booked")
            for ref,x in new["accounts"].items():
                check(x["savings"]-old["accounts"][ref]["savings"]==sum(e.get("savings_delta",0) for e in es if e.get("cohort")==ref)
                      and x["savings"]>=0, "cohort savings inconsistent with grant, tuition and wage events")
        if "land_governance" in b:
            old,new=b["land_governance"][seat],a["land_governance"][seat]
            for e in es:
                kind=e["kind"]; k=e.get("tile")
                if kind=="title_registered":
                    check(new["titles"][k]["use"]==e["title_after"] and a["ownership"][k]==seat
                          and e["delegate"]==new["leader"], "title not enforceable under elected local authority")
                if kind in {"title_appeal_upheld","title_appeal_denied"}:
                    x=new["appeals"][e["appeal"]]
                    check(x["reviews_at"]<=t["turn"]==x["closed_turn"] and x["status"]==kind.rsplit("_",1)[-1],
                          "jurisdiction appeal did not resolve on recorded schedule")
                    check(new["titles"][k]["use"]==("mixed" if x["status"]=="upheld" else old["titles"][k]["use"]),
                          "adjudication effect did not change or retain enforceable rights as claimed")


def check_accord_transitions(t):
    b, a = (t[k]["accords"] for k in ("before", "after"))
    for ref, p in a["projects"].items():
        old = b["projects"].get(ref, {})
        es = [e for e in t["events"] if e.get("accord") == ref]
        check(sum(e.get("pool_delta", 0) for e in es) == p["pool"] - old.get("pool", 0) and p["pool"] >= 0,
              "multilateral food pool missed or double-counted a transaction")
        for e in es:
            check(set(e["private_to"]) == set(p["members"]) and e["seat"] in p["members"],
                  "accord budget/event assigned outside membership")
            if e["kind"] == "accord_contributed":
                check(e["pool_delta"] == -e["deltas"]["food"] > 0, "contribution booked food on only one side")
            if e["kind"] == "accord_relief_granted":
                j = a["petitions"][e["petition"]]
                check(j["status"] == "granted" and j["requester"] == e["seat"] and
                      set(e["reviewers"]) <= set(p["members"]) - {e["seat"]} and
                      -e["pool_delta"] == e["deltas"]["food"] > 0, "self-approved or unbalanced relief release")
            if e["kind"] == "accord_activated":
                check(p["status"] == "active" and p["members"] == p["ratified"], "activated without unanimous ratification")
            if e["kind"] == "accord_project_committed":
                check(old.get("built_turn") is None and p["built_turn"] == t["turn"], "pooled project not booked once")


def check_institution_transitions(t):
    b, a = (t[k]["institutions"] for k in ("before", "after"))
    for seat, council in a.items():
        events = [e for e in t["events"] if e["seat"] == seat and e["kind"].startswith("council_")]
        change = sum(e.get("deltas", {}).get("council_timber", 0) for e in events)
        check(council["public_timber"] - b[seat]["public_timber"] == change and council["public_timber"] >= 0,
              "public council stock did not reconcile")
        for e in events:
            k, ds = e["kind"], e.get("deltas", {})
            check(e["jurisdiction"] == council["jurisdiction"], "acted outside local council")
            if k == "council_funded":
                check(ds["timber"] < 0 and ds["timber"] == -ds["council_timber"], "council contribution duplicated timber")
            elif k in {"council_proposed", "council_vote", "council_expired", "council_withdrawn"}:
                check(not ds, "proposal/ballot/expiry booked resources before implementation")
                if k == "council_vote":
                    yes = sum(r["resident_weight"] for r in e["detail"] if r["vote"] == "yes")
                    total = sum(r["resident_weight"] for r in e["detail"])
                    check(e["passed"] == (yes * 2 > total and any(r["eligible"] for r in e["detail"])),
                          "council vote did not follow eligibility and strict quorum")
            elif k == "council_program_delivered":
                check(b[seat]["active"]["status"] == "approved", "unapproved program consumed budget")
                recs = e["households"]
                check(sum(r["shelter_after"]-r["shelter_before"] for r in recs) == ds["shelter"] and
                      all((r["shelter_after"] > r["shelter_before"]) == r["eligible"] for r in recs) and
                      sum(r["trust_after"] for r in recs) == e["legitimacy_after"], "shelter benefit/trust not scoped to eligibility")


def check_generation_transitions(t):
    b, a = (t[k]["generations"] for k in ("before", "after"))
    for seat, w in a.items():
        people = w["residents"]; old = b[seat]["residents"]
        events = [e for e in t["events"] if e["seat"] == seat]
        births = {e["resident"] for e in events if e["kind"] in ("resident_arrived","vital_birth","migration_arrived")}
        exits = {e["resident"] for e in events if e["kind"] in ("resident_departed","vital_lifespan_ended","migration_departed")}
        check(set(people) - set(old) == births and set(old) - set(people) == exits and
              len(people) == t["after"]["seats"][seat]["population"], "resident arrivals/departures disagree with prior registry")
        by_cohort = Counter(p["cohort"] for p in people.values())
        for cid, g in t["after"]["society"][seat]["cohorts"].items():
            check(by_cohort[cid] == g["population"], "resident count disagrees with household cohort")
        for e in events:
            if e["kind"] in {"resident_arrived", "resident_departed", "resident_relocated", "resident_aged"}:
                check(not e["deltas"], "demography overlay charged a duplicate household delta")
            if e["kind"] == "resident_relocated":
                pid = e["resident"]
                check(people[pid]["place"] == e["destination"] and e["origin"] != e["destination"],
                      "resident relocation failed to commit its destination")
            if e["kind"] == "occupation_enrolled":
                check(e["deltas"]["timber"] < 0 and w["school"]["resident"] == e["resident"], "enrollment charge or queue inconsistent")
            if e["kind"] == "occupation_completed":
                check(not e["deltas"] and people[e["resident"]]["occupation"] == e["occupation"], "graduation did not commit occupation")
            if e["kind"] == "era_advanced":
                check(e["prior_era"] == b[seat]["era"] and e["era"] == w["era"] != b[seat]["era"], "era advancement did not persist")


def check_ecology_transitions(t):
    b, a = (t[k]["ecology"] for k in ("before", "after"))
    for bid, basin in a["basins"].items():
        contributed = [ev for ev in t["events"] if ev["kind"] == "watershed_harvest" and ev["basin"] == bid]
        used = [ev for ev in contributed if ev["withdrawn"]]
        consumed = {s for s, x in basin["allocations"].items() if x["consumed"]}
        check(len(consumed) == len(used) == basin["drawn"] <= basin["capacity"] and
              consumed == {ev["seat"] for ev in used}, "watershed allocated more water than authorized or booked twice")
        for ev in contributed:
            fid, s = ev["field"], ev["seat"]
            check(fid in a["fields"] and ev["soil_after"] == a["fields"][fid]["fertility"] and
                  ev["soil_before"] >= ev["soil_after"] >= 0 and not ev["deltas"], "soil loss or water audit is inconsistent")
            crop = [x for x in t["events"] if x["kind"] == "field_harvested" and x["field"] == fid and x["seat"] == s]
            check(len(crop) == 1 and crop[0]["deltas"]["food"] == crop[0]["food"],
                  "water-adjusted harvest did not book exactly once")
    for ev in t["events"]:
        if ev["kind"] == "soil_restored":
            fid = ev["field"]
            check(b["fields"][fid]["fertility"] == ev["soil_before"] < ev["soil_after"] ==
                  a["fields"][fid]["fertility"], "soil restoration did not increase measured fertility")


def paired_watershed(paths):
    a, b = (json.loads(Path(p).read_text()) for p in paths)
    for data in (a, b):
        engine.verify(data)
    check(a["scenario"] == b["scenario"] and a["initial"] == b["initial"], "paired watershed map or initial state differs")
    differences = [(t["turn"], s, t["decisions"][s]["action"], u["decisions"][s]["action"])
                   for t, u in zip(a["turns"], b["turns"]) for s in t["decisions"] if t["decisions"][s] != u["decisions"][s]]
    check(len(differences) == 1, "watershed comparison did not hold other authored decisions fixed")
    turn, seat, x, y = differences[0]
    check(set((x["order"], y["order"])) == {"water_priority", "none"} and
          all(x[k] == y[k] for k in ("farm", "wood", "effort")), "watershed comparison changed work or another mechanic")
    result = []
    for data in (a, b):
        events = [(t["turn"], e) for t in data["turns"] for e in t["events"] if e["kind"] == "watershed_harvest"]
        result.append([(n, e["seat"], e["food_bonus"]) for n, e in events])
    by_party = [{(n,s): v for n,s,v in run} for run in result]
    check(by_party[0].keys() == by_party[1].keys() and
          all(sum(x.values()) == 2 for x in by_party) and by_party[0] != by_party[1],
          "paired result did not relocate exactly one drought water allotment")
    return {"seed": a["scenario"]["seed"], "only_changed_order": [turn, seat, x["order"], y["order"]],
            "harvest_bonuses": result, "hashes": [a["replay_sha256"], b["replay_sha256"]]}


def check_market_transitions(t):
    b, a = (t[k]["market"] for k in ("before", "after"))
    delt = Counter()
    day_fills = [e["transaction"] for e in t["events"] if e["kind"] == "market_filled"]
    check(a["fills"] == b["fills"] + day_fills and len({x["id"] for x in a["fills"]}) == len(a["fills"]),
          "market fill was not recorded uniquely")
    check(a["public_levy"] - b["public_levy"] == sum(x["levy"] for x in day_fills),
          "public levy differs from completed fills")
    def totals(x):
        tokens = x["public_levy"] + sum(w["tokens"] for w in x["workshops"].values())
        escrow = Counter()
        for o in x["book"].values():
            tokens += o["escrow_tokens"]
            escrow[o["good"]] += o["escrow_goods"]
        return {g: escrow[g] + sum(w[g] for w in x["workshops"].values()) for g in ("fuel", "tools")} | {"tokens": tokens}
    for e in t["events"]:
        if e["kind"] == "goods_crafted":
            delt.update(e["outputs"])
            delt.subtract(e["inputs"])
        if e.get("module") in ("infrastructure","specialization"):
            delt.update({k:n for k,n in e.get("deltas",{}).items() if k in ("fuel","tools")})
    stock_a, stock_b = totals(a), totals(b)
    stock_a["tokens"] += t["after"].get("finance", {}).get("pool_tokens", 0)
    stock_b["tokens"] += t["before"].get("finance", {}).get("pool_tokens", 0)
    stock_a["tokens"] += sum(x["treasury"]["tokens"] for x in t["after"].get("revenue", {}).get("local", {}).values())
    stock_b["tokens"] += sum(x["treasury"]["tokens"] for x in t["before"].get("revenue", {}).get("local", {}).values())
    check(all(stock_a[k] - stock_b[k] == delt[k] for k in stock_a),
          "combined private, escrow and public market totals lost or duplicated assets")
    check(all(n >= 0 for w in a["workshops"].values() for n in w.values()),
          "market allowed negative private stock")


def check_civic_transitions(t, tiles):
    b, a = (t[k]["civic"] for k in ("before", "after"))
    event_counts = Counter()
    for e in t["events"]:
        k = e["kind"]
        if k in {"cargo_dispatched", "cargo_failed", "cargo_delivered"}:
            oid = e["cargo"]
            event_counts[oid] += 1
            x = a["cargo"][oid]
            check(all(k in tiles for k in x["path"]) and len(x["edge_turns"]) == len(x["path"])-1 and
                  all(type(d) is int and d>0 for d in x["edge_turns"]), "cargo path or transit durations invalid")
            check(x["eta_turn"] == x["departed_turn"] + sum(x["edge_turns"]), "cargo ETA differs from frozen route")
            if k == "cargo_dispatched":
                offer=next(o for o in t["before"]["offers"] if o["id"]==oid)
                if "terms" in offer:
                    check(x["food"]==offer["terms"]["food"] and x["timber"]==offer["terms"]["timber"] and
                          t["decisions"][offer["to"]]["action"]["target"]==oid and
                          offer in t["observations"][offer["to"]]["offers"],
                          "cargo did not debit exact signed observable terms")
                obs_a, obs_b = (t["observations"][s] for s in (x["seller"], x["buyer"]))
                both = obs_a["tiles"].keys() & obs_b["tiles"].keys()
                common_roads = obs_a["civic"]["roads"].keys() & obs_b["civic"]["roads"].keys()
                costs = {"plains": 2, "forest": 3, "ridge": 4}
                path = x["path"]
                is_chart=x.get("path_basis")=="public_land_chart"
                chart_a=obs_a.get("economy",{}).get("public_charters",{}).get(x["buyer"])
                chart_b=obs_b.get("economy",{}).get("public_charters",{}).get(x["seller"])
                if is_chart:
                    check(chart_a and chart_b and chart_a["path"]==path and chart_b["path"]==path[::-1]
                          and chart_a["edge_turns"]==x["edge_turns"] and chart_b["edge_turns"]==x["edge_turns"][::-1]
                          and chart_a["terrain"]==chart_b["terrain"]
                          and set(chart_a["terrain"])==set(path)
                          and e.get("path_basis")=="public_land_chart", "missing or mismatched disclosed cargo chart")
                check(path[0] == obs_a["home"] and path[-1] == obs_b["home"] and
                      len(set(path)) == len(path) and (is_chart or set(path) <= both),
                      "cargo route goes outside both parties' recorded knowledge or has wrong endpoint")
                for n, (l, r) in enumerate(zip(path, path[1:])):
                    ux, uy = map(int, l.split("-")[1:]); vx, vy = map(int, r.split("-")[1:])
                    terrain = [(chart_a["terrain"][k] if is_chart else obs_a["tiles"][k]["terrain"]) for k in (l, r)]
                    check(abs(ux-vx) + abs(uy-vy) == 1 and all(k in costs for k in terrain),
                          "cargo incorrectly traverses nonadjacent or nonland edge")
                    edge = "@".join(sorted((l, r)))
                    recorded_road = not is_chart and edge in common_roads and a["roads"].get(edge, {}).get("condition") == "open"
                    check(x["edge_turns"][n] == (1 if recorded_road else max(costs[k] for k in terrain)),
                          "cargo uses unsupported road bonus or travel time")
                check(oid not in b["cargo"] and x["status"] == "traveling" and x["departed_turn"] == t["turn"] and
                      x["food_tile"] == x["path"][0] and x["timber_tile"] == x["path"][-1] and
                      x["food"] == e["food_reserved"] and x["timber"] == e["timber_reserved"],
                      "cargo reserved improperly or moved in dispatch turn")
            elif k == "cargo_failed":
                check(b["cargo"][oid]["status"] == "traveling" and x["status"] == "failed" and
                      x["settled_turn"] == t["turn"] and x["food"] == e["food_returned"] and
                      x["timber"] == e["timber_returned"], "failed cargo status or refund inconsistent")
            elif k == "cargo_delivered":
                check(b["cargo"][oid]["status"] == "traveling" and x["status"] == "delivered" and
                      x["food_tile"] == x["path"][-1] and x["timber_tile"] == x["path"][0] and
                      x["settled_turn"] == x["eta_turn"] == t["turn"] and
                      x["food"] == e["food_delivered"] and x["timber"] == e["timber_delivered"], "delivery did not apply according to frozen transit")
        elif k == "road_queued":
            check(e["edge"] not in b["projects"] and e["edge"] not in b["roads"] and
                  a["projects"][e["edge"]]["paid_timber"] == e["timber_paid"], "road paid twice or queue charge missing")
        elif k == "road_completed":
            check(e["edge"] in b["projects"] and e["edge"] not in a["projects"] and
                  a["roads"][e["edge"]]["completed_turn"] == t["turn"], "queued road did not open")
        elif k == "road_canceled":
            check(e["edge"] in b["projects"] and e["edge"] not in a["projects"], "canceled road remained queued")
    check(all(n == 1 for n in event_counts.values()), "cargo reserved or settled twice in one turn")


def check_inventory(t, seats, rules):
    """Independent per-seat ledger: unknown changes fail, not silently inferred."""
    delta = {s: Counter() for s in seats}
    for e in t["events"]:
        kind, s = e["kind"], e["seat"]
        if kind == "production":
            delta[s].update(food=e["food"], timber=e["timber"])
        elif kind == "meals":
            delta[s]["food"] -= e["food"]
            delta[s]["unfed_total"] += e["unfed"]
        elif kind == "overflow":
            delta[s]["food"] -= e["food_lost"]
        elif kind == "project_completed":
            delta[s]["timber"] -= e["timber"]
            if e["project"] == "granary":
                delta[s]["capacity"] += rules["granary_capacity_bonus"]
        elif kind in ("expanded", "contested"):
            order = "expand" if kind == "expanded" else "contest"
            delta[s]["timber"] -= rules["cost_effort_timber"][order][1]
        elif kind == "trade_cleared":
            seller, buyer = e["food_from"], e["food_to"]
            delta[seller].update(food=-e["food"], timber=e["timber"])
            delta[buyer].update(food=e["food"], timber=-e["timber"])
        elif kind == "public_contribution":
            delta[s].update(food=e["private_food_delta"], public_food=e["public_food_delta"])
            check(e["private_food_delta"] == -e["public_food_delta"], "public contribution imbalanced")
        elif kind == "reserve_served":
            delta[s]["public_food"] += e["public_food_delta"]
            check(e["public_food_delta"] == -e["food_access"], "public withdrawal imbalanced")
        elif kind in ("road_queued", "road_maintained"):
            delta[s]["timber"] -= e["timber_paid"]
        elif kind in ("cargo_dispatched", "cargo_failed", "cargo_delivered"):
            x = t["after"]["civic"]["cargo"][e["cargo"]]
            seller, buyer = x["seller"], x["buyer"]
            if kind == "cargo_dispatched":
                delta[seller]["food"] -= e["food_reserved"]
                delta[buyer]["timber"] -= e["timber_reserved"]
            elif kind == "cargo_failed":
                delta[seller]["food"] += e["food_returned"]
                delta[buyer]["timber"] += e["timber_returned"]
            else:
                delta[buyer]["food"] += e["food_delivered"]
                delta[seller]["timber"] += e["timber_delivered"]
        elif kind == "goods_crafted":
            delta[s]["timber"] += e["outputs"].get("timber", 0) - e["inputs"].get("timber", 0)
        elif kind == "customs_assessed":
            # The revenue treasury is not the civic meal reserve. Verify that
            # receipt in check_extension_transitions; reconcile private inventory here.
            asset=e["asset"]; paid=e["collected"]
            check(asset in ("food","timber") and type(paid) is int and paid>=0 and
                  e["deltas"]=={asset:-paid,"public_"+asset:paid},
                  "customs receipt used an invalid asset or mismatched treasury credit")
            delta[s][asset]-=paid
        elif kind == "arbitration_settled":
            for party,goods in e["transfers"].items():delta[party].update(goods)
        elif kind == "covenant_fulfilled":
            transfers = e["transfers"]
            check(set(transfers) == {s, e["target_seat"]} and sum(x["food"] for x in transfers.values()) == 0,
                  "covenant transfers were not conserved or addressed")
            for party, goods in transfers.items():
                delta[party].update(goods)
        else:
            changes = e.get("deltas", {})
            sign = {
                "field_planted": {"timber": -1}, "field_harvested": {"food": 1},
                "spoilage": {"food": -1}, "group_recruited": {"food": -1, "timber": -1, "workers": -1},
                "group_moved": {"food": -1},
                "group_disbanded": {"workers": 1},
            }
            if kind in sign:
                for key, direction in sign[kind].items():
                    check(type(changes.get(key)) is int and changes[key] * direction > 0,
                          f"turn {t['turn']}: {kind} must book {key} in the expected direction")
            if changes:
                check(s in seats and all(type(v) is int for v in changes.values()),
                      f"turn {t['turn']}: noninteger or unattributed inventory change")
                delta[s].update(changes)
    for seat, d in delta.items():
        before, after = (t[k]["seats"][seat] for k in ("before", "after"))
        check(0 <= after["food"] <= after["capacity"] and after["timber"] >= 0, f"turn {t['turn']}, {seat}: negative or excess inventory")
        for key in ("food", "timber", "capacity", "unfed_total", "workers") + (("population", "shelter") if "population" in after else ()):
            check(after[key] - before[key] == d[key], f"turn {t['turn']}, {seat}: unexplained {key} delta; actual {after[key]-before[key]}, booked {d[key]}")
        if "civic" in t["before"]:
            public_before, public_after = (t[k]["civic"]["reserves"][seat]["food"] for k in ("before", "after"))
            check(public_after >= 0 and public_after - public_before == d["public_food"],
                  f"turn {t['turn']}, {seat}: separate public stock does not reconcile")



def verify_rotations(paths, frozen=None):
    """Audit seat allocation and common conditions; report raw runs, never a winner."""
    rotations={}; occurrences=Counter(); model_pins={}; common=None; by_pair=Counter()
    frozen=frozen or {}
    for p in paths:
        p=Path(p);d=json.loads(p.read_text());rt=d["runtime"];n=rt["seat_rotation"]
        check(n not in rotations and 0<=n<=3,"rotation indices must be distinct and in 0–3")
        check(d["complete"] and d["mode"]=="local-models" and len(d["turns"])==30,
              "comparison includes an unfinished or non-neutral run")
        held={"scenario":d["scenario_sha256"],"initial":digest(d["initial"]),"calendar":[(t["season"],t["harvest"]) for t in d["turns"]],
              **{k:rt[k] for k in ("engine_sha256","runner_sha256","scenario_file_sha256","rules_source_pins","temperature","max_tokens","backend")}}
        if common is None: common=held
        check(held==common,"comparisons changed scenario, initial state, calendar, inference or rules")
        m={s:v["id"] for s,v in rt["assignments"].items()}; check(len(set(m.values()))==2,"run did not use exactly two model identities")
        for seat,v in rt["assignments"].items():
            pin=(v["name"],v["weights_sha256"])
            check(model_pins.setdefault(m[seat],pin)==pin,"model identity or weights changed between rotations")
            occurrences[(seat,m[seat])]+=1
        by_pair[tuple(sorted(s for s in m if m[s]==sorted(set(m.values()))[0]))]+=1
        end=d["turns"][-1]["after"]["seats"]
        grouped={}
        for name in sorted(set(m.values())):
            ss={s for s,v in m.items() if v==name}
            check(len(ss)==2,"rotation did not allocate two seats per identity")
            events=Counter(e["kind"] for t in d["turns"] for e in t["events"] if e["seat"] in ss)
            sources=Counter(x["source"] for t in d["turns"] for s,x in t["decisions"].items() if s in ss)
            grouped[name]={"seats":sorted(ss),"decisions_by_source":dict(sources),
                           "retries":sum(len(x["attempts"])-1 for t in d["turns"] for s,x in t["decisions"].items() if s in ss),
                           "food_remaining":sum(end[s]["food"] for s in ss),"unmet_meals":sum(end[s]["unfed_total"] for s in ss),
                           "residents":sum(end[s]["population"] for s in ss),
                           "event_counts":{k:events[k] for k in ("field_planted","field_tended","field_harvested","expanded",
                                "road_completed","project_completed","offer_posted","freight_delivered","order_deferred","municipal_election")}}
        with engine_at(frozen.get(p.resolve())) as verifier:
            result=replay(d,verifier)
        rotations[n]={"replay_sha256":result["replay_sha256"],"terminal":result["final_state_sha256"],
                      "decisions":sum(result["sources"].values()),"verified_interfaces":result["verified_inference_interfaces"],
                      "seats":m,"by_identity":grouped}
    if len(rotations)==4:
        check(set(rotations)=={0,1,2,3} and len(occurrences)==8 and set(occurrences.values())=={2} and len(by_pair)==4,
              "four runs are not two-identities seat-balanced")
    return {"condition":"same rules/calendar, descriptive outcomes only","scenario_sha256":common["scenario"],
            "distinct_snapshots":len(model_pins),"runs":len(rotations),"seat_balanced_complete":len(rotations)==4,
            "seat_counts":{seat+": "+model:n for (seat,model),n in sorted(occurrences.items())},
            "rotations":{k:v for k,v in sorted(rotations.items())}}


def verify_soak(report):
    data=json.loads(Path(report).read_text())
    rows=data["results"]; check(data["mode"]=="authored robustness testing; not a model comparison","unknown soak report scope")
    check(len({x["seed"] for x in rows})==len(rows),"duplicate robustness seed")
    events=Counter(); actions=Counter()
    for r in rows:
        check(r["turns"]>0 and sum(r["order_counts"].values())==4*r["turns"],
              "seeded report lacks four choices each turn")
        for h in (r["hash"],r["last_state"]):
            check(len(h)==64 and all(c in "0123456789abcdef" for c in h),"invalid soak hash")
        events.update(r["event_counts"]);actions.update(r["order_counts"])
    return {"status":"reported checks counted independently; only separately retained replays re-resolve",
            "seeds":len(rows),"turns":sum(r["turns"] for r in rows),"seat_choices":sum(actions.values()),
            "distinct_authored_orders":len(actions),"distinct_events":len(events),
            "report_sha256":sha256(Path(report).read_bytes()).hexdigest()}


def verify_source_pins(replay_path, source_dir):
    data=json.loads(Path(replay_path).read_text()); pins=data["runtime"]
    source_dir=Path(source_dir)
    expected={"engine.py":pins["engine_sha256"],"live.py":pins["runner_sha256"],**pins.get("rules_source_pins",{})}
    # Historical runtime label "transport_source" is HTTP/policy transport,
    # pinned in runner as BASE/match.py, not the fictional freight module.
    shared=source_dir.parent/"match.py"
    if "transport_source_sha256" in pins:
        check(shared.is_file() and sha256(shared.read_bytes()).hexdigest()==pins["transport_source_sha256"],
              "shared local model transport match.py changed")
    for name,h in expected.items():
        check(Path(name).name==name and (source_dir/name).is_file() and sha256((source_dir/name).read_bytes()).hexdigest()==h,
              f"{name}: frozen source is missing or changed from live runtime pin")
    cfg=[x.name for x in source_dir.glob("scenario*.json") if sha256(x.read_bytes()).hexdigest()==pins["scenario_file_sha256"]]
    check(cfg, "pinned scenario source bytes missing")
    return {"engine_sha256":pins["engine_sha256"],"matching_scenario":cfg,"source_files_verified":len(expected),
            "replay":data["replay_sha256"]}


def verify_earth(earth_replay):
    from earth_scenario import generate
    data=json.loads(Path(earth_replay).read_text())
    actual=generate()
    check(data["scenario"]==actual,
          "Earth package differs from pinned Natural Earth raster and the documented scenario generator")
    geo=actual["earthly_geography"]
    audit=replay(data,engine)
    sea=[e for t in data["turns"] for e in t["events"] if e["kind"]=="freight_moved" and e["mode"]=="sea"]
    check(sea, "Earth coast scenario has no committed sea travel")
    return {"source_sha256":geo["source_sha256"],"coast_sha256":geo["coast_sha256"],"domain":geo["domain"],
            "sea_legs":len(sea),"audit":audit}


def verify_branch(parent_path, child_path):
    p,c=(json.loads(Path(path).read_text()) for path in (parent_path,child_path))
    a=c["scenario"]["lineage"]; n=a["committed_turn"]
    check(0<n<len(p["turns"]) and n<len(c["turns"]), "fork lacks both a prefix and new decisions")
    check(a=={"parent_replay":p["replay_sha256"], "parent_scenario":p["scenario_sha256"],
              "committed_turn":n,"parent_checkpoint":p["turns"][n-1]["checkpoint_sha256"]},
          "fork lineage does not exactly reference the parent")
    check("branch_ancestor" not in c["runtime"] or a==c["runtime"]["branch_ancestor"], "runner and scenario lineage disagree")
    check(p["initial"]==c["initial"] and p["tiles"]==c["tiles"] and p["turns"][:n]==c["turns"][:n],
          "fork modified historical state, actions, visibility, evidence or short hashes")
    check({k:v for k,v in p["scenario"].items() if k not in ("drought_turns","lineage")}==
          {k:v for k,v in c["scenario"].items() if k not in ("drought_turns","lineage")}, "fork changed noncalendar inputs")
    old,new=(set(r["scenario"]["drought_turns"]) for r in (p,c))
    check(old!=new and min(old^new)>n, "fork failed to isolate the shock edit after the prefix")
    inherited=sum(len(x["decisions"]) for x in c["turns"][:n]); added=sum(len(x["decisions"]) for x in c["turns"][n:])
    return {"parent":p["replay_sha256"],"child":c["replay_sha256"],"unchanged_committed_turns":n,
            "inherited_decisions":inherited,"new_decisions":added,"changed_drought_turns":sorted(old^new)}


def _probe_result(trial, fixture, c, verifier, interpret):
    turn=fixture["turns"][trial["turn"]-1]
    seat=trial["seat"]; owner=trial.get("expected_event_owner",seat)
    o=turn["observations"][seat]
    check(o==trial["observation"] and digest(o)==trial["observation_sha256"],"probe did not use exact fixture observation")
    prefix=verifier.prompt(o)+"\nCONTROLLED INTERFACE TEST. "+trial["objective"]
    accepted=None
    for index,attempt in enumerate(trial["attempts"]):
        check(attempt["input"]==(prefix+"\nPrevious malformed or unavailable action: "+
              trial["attempts"][index-1]["error"] if index else prefix),"probe retry asked a different action")
        try:
            accepted=interpret(verifier.validate(json.loads(attempt["output"]),o),o)
        except (ValueError,TypeError,KeyError):
            check(attempt.get("error"),"probe falsely marked invalid inference as valid")
        else:
            check(not attempt.get("error") and index==len(trial["attempts"])-1,
                  "probe retried a valid strategy instead of scoring its own choice")
    check(accepted==trial["accepted"],"trace accepted unsupported order")
    observed=trial["resolved"]; events=[]
    if accepted is not None:
        actions={s:d["action"] for s,d in turn["decisions"].items()}; actions[seat]=accepted
        after,events=verifier.resolve(c,turn["before"],actions,turn["turn"]-1)
        events=[x for x in events if x["seat"] in (owner,seat)]
        check(observed=={"observed_delta":{"before":turn["before"]["seats"][seat],"after":after["seats"][seat]},
                        "events":events,"checkpoint_sha256":digest(after)},"probe outcome did not re-resolve")
    else:
        check(observed is None,"invalid order claimed an outcome")
    passed=bool(accepted and accepted["order"]==trial["expected_order"] and
                any(e["kind"]==trial["expected_event"] and e["seat"]==owner for e in events))
    check(passed==trial["pass"],"probe success claim inconsistent with outcome")
    return passed


def verify_probes(report_path, fixture_path, engine_path):
    report,fixture=(json.loads(Path(path).read_text()) for path in (report_path,fixture_path))
    h=report["audit_sha256"]
    check(h==digest({k:v for k,v in report.items() if k!="audit_sha256"}),"probe audit hash mismatch")
    check(report["fixture"]==fixture["replay_sha256"],"probe fixture mismatch")
    results=Counter(); models=set()
    with engine_at(engine_path) as verifier:
        verifier.verify(fixture); c=verifier.prepare(fixture["scenario"])
        from orders import interpret
        for trial in report["trials"]:
            model=trial["model"]; models.add(model)
            results[(model,_probe_result(trial,fixture,c,verifier,interpret))]+=1
    return {"audit_sha256":h,"fixture_sha256":fixture["replay_sha256"],
            "results":{m:{"passed":results[m,True],"not_demonstrated":results[m,False]} for m in sorted(models)}}


def verify_coverage_probes(report_path, fixture_dir, engine_path):
    report=json.loads(Path(report_path).read_text()); h=report["report_sha256"]
    check(h==digest({k:v for k,v in report.items() if k!="report_sha256"}),"capability report hash mismatch")
    pin=report["pin"]; sd=Path(engine_path).parent
    files={"engine.py":pin["engine_sha256"],"live.py":pin["runner_sha256"],**pin.get("rules_source_pins",{})}
    for n,file_hash in files.items():
        check(Path(n).name==n and sha256((sd/n).read_bytes()).hexdigest()==file_hash,
              f"capability frozen source hash changed: {n}")
    cfg=[p.name for p in sd.glob("scenario*.json") if sha256(p.read_bytes()).hexdigest()==pin["scenario_file_sha256"]]
    check(cfg, "capability runner's scenario pin not restored")
    shared=sd.parent/"match.py"
    check(sha256(shared.read_bytes()).hexdigest()==pin["transport_source_sha256"],
          "shared capability runner match.py changed")
    fixtures={};seen={}; totals={}; control_cases=set()
    with engine_at(engine_path) as verifier:
        from orders import interpret, model_grammar, choices
        for name,hsh in report["fixtures"]:
            f=json.loads((Path(fixture_dir)/("scripted-"+name+".json")).read_text())
            check(f["replay_sha256"]==hsh and verifier.verify(f),"capability source fixture mismatch")
            fixtures[name]=(f,verifier.prepare(f["scenario"]))
        for trial in report["records"]:
            f,c=fixtures[trial["fixture"]]
            check(trial["fixture_sha256"]==f["replay_sha256"],"trial fixture hash mismatch")
            ok=_probe_result(trial,f,c,verifier,interpret)
            o=trial["observation"]; accepted=trial["accepted"]; allowed=verifier.allowed_orders(o)
            check(o.get("order_targets_version") and model_grammar(o,allowed).startswith("root ::="),
                  "versioned grammar cannot be reconstructed on this displayed observation")
            if accepted:
                order=accepted["order"]
                required=o["rules"]["cost_effort_timber"].get(order,[0,0])[0]
                check(order in allowed and accepted["target"] in choices(order,o) and accepted["effort"]>=required,
                      "accepted capability command violates reconstructed visible targets or required effort")
            control_cases.add(digest({"grammar":model_grammar(o,allowed)}))
            key=tuple(trial[k] for k in ("fixture","turn","seat","expected_order","expected_event","expected_event_owner",
                                         "observation_sha256","objective"))
            men=seen.setdefault(trial["model"],set())
            check(key not in men,"duplicate capability trial")
            men.add(key)
            totals.setdefault(trial["model"],Counter())["demonstrated" if ok else "not_demonstrated"]+=1
    check(len(seen)==2 and len({frozenset(v) for v in seen.values()})==1,
          "model capability comparisons were not given identical cases and observations")
    check(totals==report["summary"],"capability report summary differs from reproduced outcomes")
    return {"reported_sha256":h,"models":{k:dict(v) for k,v in totals.items()},
            "case_count":len(next(iter(seen.values()))),"fixture_count":len(fixtures),"source_files_verified":len(files),
            "matching_scenario":cfg, "unique_controls_reconstructed":len(control_cases),
            "controls_note":"Grammar reproduced from frozen source and observation; this probe report does not store outbound grammar hashes."}


class ViewerPayload(HTMLParser):
    def __init__(self):
        super().__init__()
        self.payload = []
        self.capturing = False
        self.remote = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script" and attrs.get("type") == "application/json":
            if attrs.get("id") == "replay-data":
                check(not self.payload, "duplicate embedded replay payload")
                self.capturing = True
        for field in ("src", "href"):
            if tag not in {"a"} and attrs.get(field, "").startswith(("https://", "http://", "//")):
                self.remote.add(attrs[field])

    def handle_data(self, data):
        if self.capturing:
            self.payload.append(data)

    def handle_endtag(self, tag):
        if tag == "script":
            self.capturing = False


def viewer(path):
    with ZipFile(path) as z:
        check(z.testzip() is None, "bad ZIP CRC")
        names = z.namelist()
        check(len(set(names)) == len(names), "duplicate ZIP entries")
        for name in names:
            p = PurePosixPath(name)
            check(not p.is_absolute() and ".." not in p.parts and "\\" not in name, "invalid ZIP member path")
        if "SHA256SUMS.txt" in names:
            entries = {}
            for line in z.read("SHA256SUMS.txt").decode().splitlines():
                expected, name = line.split("  ", 1)
                check(name not in entries and name in names and name != "SHA256SUMS.txt", "unlisted or repeated manifest entry")
                check(sha256(z.read(name)).hexdigest() == expected, f"manifest hash differs: {name}")
                entries[name] = expected
            check(set(entries) == set(names) - {"SHA256SUMS.txt"}, "manifest does not cover the complete ZIP")
        pages = [name for name in names if name.endswith(".html")]
        check(len(pages) == 1, "expected exactly one browser entry")
        p = ViewerPayload()
        p.feed(z.read(pages[0]).decode("utf-8"))
        check(not p.remote, f"HTML has remote assets: {sorted(p.remote)}")
        embedded = json.loads("".join(p.payload))
        matching = set()
        for name in names:
            if name.startswith("replays/") and name.endswith(".json"):
                data = json.loads(z.read(name))
                check(data in embedded, f"viewer does not embed the bundled replay {name}")
                matching.add(canonical(data))
        check(matching == set(map(canonical, embedded)), "viewer contains a replay not delivered as JSON")
        imports={}
        for name in names:
            if name.startswith("imports/") and name.endswith(".json"):
                data=json.loads(z.read(name)); key=data["replay_sha256"]
                check(digest({k:v for k,v in data.items() if k!="replay_sha256"})==key and canonical(data) not in matching,
                      f"import-only replay is invalid or unexpectedly embedded: {name}")
                imports[name]={"replay_sha256":key,"mode":data["mode"],"turns":len(data["turns"])}
        return {"entry": pages[0], "embedded_matching": len(embedded), "import_only": imports,
                "zip_sha256": sha256(Path(path).read_bytes()).hexdigest()}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("replays", nargs="*")
    p.add_argument("--viewer", type=Path)
    p.add_argument("--v1-engine", type=Path)
    p.add_argument("--require-kind", action="append", default=[])
    p.add_argument("--feature-fixture", type=Path)
    p.add_argument("--rotations", nargs="+", metavar="LINKED_REPLAY")
    p.add_argument("--soak-report", metavar="REPORT")
    p.add_argument("--source-pins", nargs=2, action="append", metavar=("REPLAY","SOURCE_DIR"), default=[])
    p.add_argument("--earth", metavar="EARTH_REPLAY")
    p.add_argument("--branch", nargs=2, metavar=("PARENT_REPLAY","FORK_REPLAY"))
    p.add_argument("--paired-watershed", nargs=2, metavar=("PRIORITY_REPLAY", "SHARED_REPLAY"))
    p.add_argument("--coverage-probes", nargs=3, metavar=("REPORT","FIXTURE_DIR","ENGINE_PATH"))
    p.add_argument("--probes", nargs=3, metavar=("REPORT", "FIXTURE", "ENGINE_PATH"),
                   help="recheck directed interface probes against their frozen fixture and engine")
    p.add_argument("--frozen-engine", nargs=2, action="append", metavar=("REPLAY", "ENGINE_PATH"),
                   default=[], help="verify this replay with its recorded engine snapshot instead of the checkout")
    a = p.parse_args()
    frozen = {Path(path).resolve(): ep for path, ep in a.frozen_engine}
    report = {"replays": []}
    events = set()
    for path in a.replays:
        data = json.loads(Path(path).read_text())
        source_engine = frozen.get(Path(path).resolve()) or (a.v1_engine if data["schema_version"] == 2 else None)
        with engine_at(source_engine) as verifier:
            result = replay(data, verifier)
        report["replays"].append({"path": str(path), **result})
        events.update(result["events"])
    check(set(a.require_kind) <= events, f"missing required events: {sorted(set(a.require_kind)-events)}")
    if a.feature_fixture:
        fixture_data = json.loads(a.feature_fixture.read_text())
        with engine_at(frozen.get(a.feature_fixture.resolve())) as verifier:
            fixture = replay(fixture_data, verifier)
        report["feature_fixture"] = {**fixture, **verify_feature_fixture(fixture_data)}
    if a.rotations:
        report["rotations"] = verify_rotations(a.rotations,frozen)
    if a.soak_report:
        report["soak"] = verify_soak(a.soak_report)
    if a.source_pins:
        report["source_pins"] = [verify_source_pins(*pair) for pair in a.source_pins]
    if a.earth:
        report["earth"] = verify_earth(a.earth)
    if a.branch:
        report["branch"] = verify_branch(*a.branch)
    if a.paired_watershed:
        report["paired_watershed"] = paired_watershed(a.paired_watershed)
    if a.coverage_probes:
        report["coverage_probes"] = verify_coverage_probes(*a.coverage_probes)
    if a.probes:
        report["probes"] = verify_probes(*a.probes)
    if a.viewer:
        report["viewer"] = viewer(a.viewer)
    check(report["replays"] or a.viewer or a.feature_fixture or a.probes or a.paired_watershed or a.branch or a.earth or a.source_pins or a.coverage_probes or a.rotations or a.soak_report, "supply at least one replay or a viewer ZIP")
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
