import json
from datetime import datetime, timedelta, timezone
import pydgraph


def run_dql(client: pydgraph.DgraphClient, query: str, variables: dict = None) -> dict:
    txn = client.txn(read_only=True)
    try:
        res = txn.query(query, variables=variables)
        return json.loads(res.json)
    finally:
        txn.discard()


def select_event_edition(client: pydgraph.DgraphClient, event_name_partial: str) -> str | None:
    """Helper para Requerimientos 7 y 8: busca evento por nombre y permite elegir edición si hay varias."""
    query = """
    query searchEvent($pattern: string) {
        events(func: type(Event)) @filter(regexp(event_name, $pattern)) {
            uid
            event_id
            event_name
            category
            date
            venue
            city
        }
    }
    """
    data = run_dql(client, query, {"$pattern": f"/{event_name_partial}/i"})
    events = data.get("events", [])
    if not events:
        print(f"No se encontraron eventos que coincidan con '{event_name_partial}'.")
        return None
    if len(events) == 1:
        return events[0]["event_id"]

    print("\nSe encontraron varias ediciones del evento:")
    for idx, ev in enumerate(events, 1):
        print(f"  {idx}. {ev['event_name']} | Fecha: {ev['date']} | Sede: {ev['venue']} ({ev['city']})")
    choice = int(input("Selecciona el número de edición: ")) - 1
    if 0 <= choice < len(events):
        return events[choice]["event_id"]
    print("Selección inválida.")
    return None


# ==============================================================================
# BLOQUE 1 Requerimientos 1, 2 y 3
# ==============================================================================

def query_1_recommend_by_friends(client: pydgraph.DgraphClient):
    """Req 1: Recomendar eventos de una categoría por amigos de 1er y 2do grado (priorizando 1er grado)."""
    username = input("Ingresa el username del usuario (ej. ana_gomez): ").strip()
    category = input("Ingresa la categoría de evento (ej. Festival, Concierto): ").strip()

    query = """
    query req1($uname: string, $cat: string) {
        user(func: eq(username, $uname)) @filter(type(User)) {
            me as uid
            username
            friends_1: FRIENDS_WITH {
                f1 as uid
                username
                events_1: ATTENDED @filter(eq(category, $cat)) {
                    event_id
                    event_name
                    category
                    date
                    venue
                    city
                }
                friends_2: FRIENDS_WITH @filter(not uid(me, f1)) {
                    username
                    events_2: ATTENDED @filter(eq(category, $cat)) {
                        event_id
                        event_name
                        category
                        date
                        venue
                        city
                    }
                }
            }
        }
    }
    """
    data = run_dql(client, query, {"$uname": username, "$cat": category})
    users = data.get("user", [])
    if not users:
        print("Usuario no encontrado.")
        return

    u = users[0]
    first_degree_names = {f["username"] for f in u.get("friends_1", [])}
    recommended = {}

    for f1 in u.get("friends_1", []):
        for ev in f1.get("events_1", []):
            eid = ev["event_id"]
            recommended.setdefault(eid, {"event": ev, "f1": set(), "f2": set()})
            recommended[eid]["f1"].add(f1["username"])

        for f2 in f1.get("friends_2", []):
            if f2["username"] in first_degree_names:
                continue
            for ev in f2.get("events_2", []):
                eid = ev["event_id"]
                recommended.setdefault(eid, {"event": ev, "f1": set(), "f2": set()})
                recommended[eid]["f2"].add(f2["username"])

    print(f"\n--- Eventos recomendados en '{category}' para {u['username']} ---")
    if not recommended:
        print("Sin recomendaciones en la red de amigos para esa categoría.")
        return

    for info in recommended.values():
        ev = info["event"]
        print(f"* {ev['event_name']} ({ev['category']}) | {ev['date']} | {ev['venue']}, {ev['city']}")
        if info["f1"]:
            print(f"   -> Amigos 1er grado: {', '.join(info['f1'])}")
        if info["f2"]:
            print(f"   -> Amigos 2do grado: {', '.join(info['f2'])}")


def query_2_coattendance_potential_friends(client: pydgraph.DgraphClient):
    """Req 2: Posibles amigos sin amistad directa con >= 2 eventos pasados en común."""
    username = input("Ingresa el username del usuario (ej. ana_gomez): ").strip()
    now_iso = datetime.now(timezone.utc).isoformat()

    query = """
    query req2($uname: string, $now: string) {
        user(func: eq(username, $uname)) @filter(type(User)) {
            me as uid
            username
            my_friends: FRIENDS_WITH {
                friends_uids as uid
            }
            my_attended: ATTENDED @filter(lt(date, $now)) {
                ev_a as uid
                event_id
                event_name
                category
                date
                venue
                organizer: ~ORGANIZES { organizer_name }
                co_att: ~ATTENDED @filter(not uid(me, friends_uids)) {
                    username
                }
                co_int: ~INTERESTED_IN @filter(not uid(me, friends_uids)) {
                    username
                }
            }
            my_interested: INTERESTED_IN @filter(lt(date, $now) and not uid(ev_a)) {
                event_id
                event_name
                category
                date
                venue
                organizer: ~ORGANIZES { organizer_name }
                co_att: ~ATTENDED @filter(not uid(me, friends_uids)) {
                    username
                }
                co_int: ~INTERESTED_IN @filter(not uid(me, friends_uids)) {
                    username
                }
            }
        }
    }
    """
    data = run_dql(client, query, {"$uname": username, "$now": now_iso})
    users = data.get("user", [])
    if not users:
        print("Usuario no encontrado.")
        return

    u = users[0]
    all_my_events = u.get("my_attended", []) + u.get("my_interested", [])
    candidates = {}

    for ev in all_my_events:
        eid = ev["event_id"]
        org_list = ev.get("organizer", [])
        org_name = org_list[0]["organizer_name"] if org_list else "Desconocido"
        ev_summary = {**ev, "organizer_name": org_name}

        for p in ev.get("co_att", []):
            uname = p["username"]
            candidates.setdefault(uname, {})
            candidates[uname].setdefault(eid, {"event": ev_summary, "relations": set()})
            candidates[uname][eid]["relations"].add("ATTENDED")

        for p in ev.get("co_int", []):
            uname = p["username"]
            candidates.setdefault(uname, {})
            candidates[uname].setdefault(eid, {"event": ev_summary, "relations": set()})
            candidates[uname][eid]["relations"].add("INTERESTED_IN")

    print(f"\n--- Posibles amigos para {u['username']} (2+ eventos pasados en común) ---")
    found = False
    for cand_user, shared_events in candidates.items():
        if len(shared_events) >= 2:
            found = True
            print(f"\nPosible amigo: {cand_user} ({len(shared_events)} eventos en común)")
            for item in shared_events.values():
                ev = item["event"]
                rels = ", ".join(sorted(item["relations"]))
                print(f"  - {ev['event_name']} | {ev['category']} | {ev['date']} | {ev['venue']} | Org: {ev['organizer_name']} [{rels}]")
    if not found:
        print("No se encontraron usuarios con al menos 2 eventos pasados en común.")


def query_3_recommend_by_interests_and_friends(client: pydgraph.DgraphClient):
    """Req 3: Eventos que coinciden con Topics del usuario y fueron recomendados/asistidos por amigos."""
    username = input("Ingresa el username del usuario (ej. ana_gomez): ").strip()

    query = """
    query req3($uname: string) {
        user(func: eq(username, $uname)) @filter(type(User)) {
            username
            my_topics: HAS_INTEREST {
                user_topics as uid
                topic_name
            }
            FRIENDS_WITH {
                friend_name: username
                rec_events: RECOMMENDS {
                    event_id
                    event_name
                    category
                    date
                    venue
                    organizer: ~ORGANIZES { organizer_name }
                    matched_topics: HAS_TOPIC @filter(uid(user_topics)) {
                        topic_name
                    }
                }
                att_events: ATTENDED {
                    event_id
                    event_name
                    category
                    date
                    venue
                    organizer: ~ORGANIZES { organizer_name }
                    matched_topics: HAS_TOPIC @filter(uid(user_topics)) {
                        topic_name
                    }
                }
            }
        }
    }
    """
    data = run_dql(client, query, {"$uname": username})
    users = data.get("user", [])
    if not users:
        print("Usuario no encontrado.")
        return

    u = users[0]
    results = {}

    for friend in u.get("FRIENDS_WITH", []):
        fname = friend["friend_name"]
        for action, key in [("RECOMMENDS", "rec_events"), ("ATTENDED", "att_events")]:
            for ev in friend.get(key, []):
                topics = [t["topic_name"] for t in ev.get("matched_topics", [])]
                if not topics:
                    continue
                eid = ev["event_id"]
                org = ev["organizer"][0]["organizer_name"] if ev.get("organizer") else "N/A"
                results.setdefault(eid, {
                    "event": ev,
                    "organizer": org,
                    "topics": set(),
                    "justifications": set()
                })
                results[eid]["topics"].update(topics)
                results[eid]["justifications"].add(f"{fname} ({action})")

    print(f"\n--- Eventos afines por intereses y red de amigos para {u['username']} ---")
    if not results:
        print("No hay coincidencias entre tus temas y la actividad de tus amigos.")
        return

    for item in results.values():
        ev = item["event"]
        print(f"* {ev['event_name']} ({ev['category']}) | {ev['date']} | {ev['venue']} | Org: {item['organizer']}")
        print(f"   Temas en común: {', '.join(item['topics'])}")
        print(f"   Justificado por: {', '.join(item['justifications'])}")