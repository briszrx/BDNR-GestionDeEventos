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
                friends_2: FRIENDS_WITH @filter(not uid(me) and not uid(f1)) {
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
            if f2["username"] == u["username"] or f2["username"] in first_degree_names:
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
                username
            }
            my_attended: ATTENDED @filter(lt(date, $now)) {
                ev_a as uid
                event_id
                event_name
                category
                date
                venue
                organizer: ~ORGANIZES { organizer_name }
                co_att: ~ATTENDED @filter(not uid(me) and not uid(friends_uids)) {
                    username
                }
                co_int: ~INTERESTED_IN @filter(not uid(me) and not uid(friends_uids)) {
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
                co_att: ~ATTENDED @filter(not uid(me) and not uid(friends_uids)) {
                    username
                }
                co_int: ~INTERESTED_IN @filter(not uid(me) and not uid(friends_uids)) {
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
    my_friend_names = {f["username"] for f in u.get("my_friends", [])}
    all_my_events = u.get("my_attended", []) + u.get("my_interested", [])
    candidates = {}

    for ev in all_my_events:
        eid = ev["event_id"]
        org_list = ev.get("organizer", [])
        org_name = org_list[0]["organizer_name"] if org_list else "Desconocido"
        ev_summary = {**ev, "organizer_name": org_name}

        for p in ev.get("co_att", []):
            uname = p["username"]
            if uname == u["username"] or uname in my_friend_names:
                continue
            candidates.setdefault(uname, {})
            candidates[uname].setdefault(eid, {"event": ev_summary, "relations": set()})
            candidates[uname][eid]["relations"].add("ATTENDED")

        for p in ev.get("co_int", []):
            uname = p["username"]
            if uname == u["username"] or uname in my_friend_names:
                continue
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
        var(func: eq(username, $uname)) @filter(type(User)) {
            HAS_INTEREST {
                user_topics as uid
            }
        }
        user(func: eq(username, $uname)) @filter(type(User)) {
            username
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


# ==============================================================================
# BLOQUE 2: Requerimientos 4, 5 y 6
# ==============================================================================

def query_4_organizer_loyalty(client: pydgraph.DgraphClient):
    """Req 4: Fidelización de un organizador (asistentes a 3+ eventos y sus amigos vinculados)."""
    org_name = input("Ingresa el nombre del organizador (ej. Ocesa): ").strip()

    query = """
    query req4($org: string) {
        organizers(func: eq(organizer_name, $org)) @filter(type(Organizer)) {
            organizer_id
            organizer_name
            events: ORGANIZES {
                org_events as uid
                event_id
                event_name
                date
                category
                venue
                attendees: ~ATTENDED {
                    username
                    friends: FRIENDS_WITH {
                        friend_username: username
                        friend_att: ATTENDED @filter(uid(org_events)) { event_name }
                        friend_int: INTERESTED_IN @filter(uid(org_events)) { event_name }
                    }
                }
            }
        }
    }
    """
    data = run_dql(client, query, {"$org": org_name})
    orgs = data.get("organizers", [])
    if not orgs:
        print("Organizador no encontrado.")
        return

    if len(orgs) > 1:
        print("Se encontraron varios organizadores con ese nombre:")
        for i, o in enumerate(orgs, 1):
            ev_names = [e["event_name"] for e in o.get("events", [])]
            print(f"  {i}. {o['organizer_name']} ({o['organizer_id']}) -> Eventos: {', '.join(ev_names)}")
        idx = int(input("Selecciona el organizador: ")) - 1
        org = orgs[idx]
    else:
        org = orgs[0]

    user_events = {}
    user_friends_map = {}

    for ev in org.get("events", []):
        ev_label = f"{ev['event_name']} ({ev['date'][:10]})"
        for att in ev.get("attendees", []):
            uname = att["username"]
            user_events.setdefault(uname, {})[ev["event_id"]] = ev_label
            user_friends_map.setdefault(uname, set())
            for fr in att.get("friends", []):
                if fr.get("friend_att") or fr.get("friend_int"):
                    user_friends_map[uname].add(fr["friend_username"])

    print(f"\n--- Fidelización del organizador: {org['organizer_name']} ---")
    print("Eventos organizados:")
    for ev in org.get("events", []):
        print(f"  - {ev['event_name']} | {ev['date']} | {ev['category']} | {ev['venue']}")

    recurrent = {u: list(evs.values()) for u, evs in user_events.items() if len(evs) >= 3}
    print("\nUsuarios recurrentes (3+ eventos distintos):")
    if not recurrent:
        print("  Ningún usuario alcanzó 2 asistencias con este organizador.")
        return

    for uname, evs in recurrent.items():
        friends = ", ".join(user_friends_map[uname]) or "Ninguno"
        print(f"  * {uname} ({len(evs)} eventos: {', '.join(evs)}) -> Amigos vinculados: {friends}")


def query_5_similar_users_by_topics_and_category(client: pydgraph.DgraphClient):
    """Req 5: Usuarios afines que comparten al menos 1 Topic y asistencia en >= 1 categoría común."""
    username = input("Ingresa el username del usuario (ej. ana_gomez): ").strip()

    query = """
    query req5($uname: string) {
        var(func: eq(username, $uname)) @filter(type(User)) {
            me as uid
        }
        user(func: eq(username, $uname)) @filter(type(User)) {
            username
            my_events: ATTENDED {
                event_name
                category
            }
            my_topics: HAS_INTEREST {
                topic_name
                similar_users: ~HAS_INTEREST @filter(not uid(me)) {
                    username
                    their_events: ATTENDED {
                        event_name
                        category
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
    my_cat_events = {}
    for ev in u.get("my_events", []):
        my_cat_events.setdefault(ev["category"], set()).add(ev["event_name"])

    matches = {}
    for topic in u.get("my_topics", []):
        tname = topic["topic_name"]
        for su in topic.get("similar_users", []):
            suname = su["username"]
            if suname == u["username"]:
                continue
            matches.setdefault(suname, {"topics": set(), "categories": set(), "events": set()})
            matches[suname]["topics"].add(tname)
            for tev in su.get("their_events", []):
                cat = tev["category"]
                if cat in my_cat_events:
                    matches[suname]["categories"].add(cat)
                    matches[suname]["events"].update(my_cat_events[cat])
                    matches[suname]["events"].add(tev["event_name"])

    print(f"\n--- Usuarios afines a {u['username']} ---")
    found = False
    for suname, info in matches.items():
        if info["topics"] and info["categories"]:
            found = True
            print(f"* {suname}")
            print(f"   Temas compartidos: {', '.join(info['topics'])}")
            print(f"   Categorías en común: {', '.join(info['categories'])}")
            print(f"   Eventos explicativos: {', '.join(info['events'])}")
    if not found:
        print("No se encontraron usuarios que compartan tanto tema como categoría asistida.")

def query_6_inactive_friends_reactivation(client: pydgraph.DgraphClient):
    """Req 6: Amigos directos inactivos en una categoría (últimos 3 meses) y propuestas futuras."""
    username = input("Ingresa el username del usuario (ej. ana_gomez): ").strip()
    category = input("Ingresa la categoría a analizar (ej. Festival): ").strip()

    now = datetime.now(timezone.utc)
    three_months_ago = (now - timedelta(days=90)).isoformat()
    now_iso = now.isoformat()

    query = """
    query req6($uname: string, $cat: string, $now: string) {
        user(func: eq(username, $uname)) @filter(type(User)) {
            username
            my_past: ATTENDED @filter(eq(category, $cat)) {
                event_id
                event_name
            }
            friends: FRIENDS_WITH {
                username
                past_attended: ATTENDED @facets(interaction_date) @filter(eq(category, $cat)) {
                    event_id
                    event_name
                    date
                }
                past_interested: INTERESTED_IN @facets(interaction_date) @filter(eq(category, $cat)) {
                    event_id
                    event_name
                }
                friends_of_friend: FRIENDS_WITH {
                    fof_name: username
                    future_proposals: INTERESTED_IN @facets(interaction_date) @filter(eq(category, $cat) and gt(date, $now)) {
                        event_id
                        event_name
                        date
                        venue
                    }
                }
            }
        }
    }
    """
    data = run_dql(client, query, {"$uname": username, "$cat": category, "$now": now_iso})
    users = data.get("user", [])
    if not users:
        print("Usuario no encontrado.")
        return

    u = users[0]
    my_past_ids = {e["event_id"] for e in u.get("my_past", [])}

    print(f"\n--- Amigos inactivos en '{category}' (últimos 3 meses) de {u['username']} ---")
    found = False
    for fr in u.get("friends", []):
        attended = fr.get("past_attended", [])
        if not attended:
            continue

        recent_att = any(e.get("ATTENDED|interaction_date", "") >= three_months_ago for e in attended)
        recent_int = any(e.get("INTERESTED_IN|interaction_date", "") >= three_months_ago for e in fr.get("past_interested", []))

        if not recent_att and not recent_int:
            found = True
            shared_past = [e["event_name"] for e in attended if e["event_id"] in my_past_ids]
            print(f"\n* Amigo inactivo: {fr['username']}")
            print(f"   Eventos pasados compartidos: {', '.join(shared_past) if shared_past else 'Ninguno'}")

            proposals = []
            for fof in fr.get("friends_of_friend", []):
                for prop in fof.get("future_proposals", []):
                    proposals.append(f"{prop['event_name']} ({prop['date']}, {prop['venue']}) [interés de {fof['fof_name']}]")
            print(f"   Propuestas futuras para reactivar: {', '.join(proposals) if proposals else 'Sin propuestas futuras'}")

    if not found:
        print("No se detectaron amigos inactivos en esa categoría.")



# ==============================================================================
# BLOQUE 3: Requerimientos 7 y 8
# ==============================================================================

def query_7_key_opinion_leaders(client: pydgraph.DgraphClient):
    """Req 7: Usuarios que recomendaron un evento y lograron >= 2 amigos influenciados después."""
    ev_search = input("Ingresa el nombre (o parte) del evento (ej. Corona Capital): ").strip()
    event_id = select_event_edition(client, ev_search)
    if not event_id:
        return

    query = """
    query req7($eid: string) {
        event(func: eq(event_id, $eid)) @filter(type(Event)) {
            event_id
            event_name
            category
            date
            recommenders: ~RECOMMENDS @facets(interaction_date) {
                user_id
                username
                friends: FRIENDS_WITH {
                    friend_username: username
                    att: ATTENDED @facets(interaction_date) @filter(eq(event_id, $eid)) {
                        event_id
                    }
                    inte: INTERESTED_IN @facets(interaction_date) @filter(eq(event_id, $eid)) {
                        event_id
                    }
                }
            }
        }
    }
    """
    data = run_dql(client, query, {"$eid": event_id})
    events = data.get("event", [])
    if not events:
        return

    ev = events[0]
    print(f"\n--- Líderes de opinión para '{ev['event_name']}' ({ev['category']} | {ev['date']}) ---")
    found = False

    for rec in ev.get("recommenders", []):
        rec_date = (
            rec.get("recommenders|interaction_date")
            or rec.get("~RECOMMENDS|interaction_date")
            or rec.get("RECOMMENDS|interaction_date", "")
        )
        influenced = {}

        for fr in rec.get("friends", []):
            fname = fr["friend_username"]
            dates = []
            for a in fr.get("att", []):
                d = (
                    a.get("att|interaction_date")
                    or a.get("ATTENDED|interaction_date")
                    or a.get("~ATTENDED|interaction_date", "")
                )
                if rec_date and d > rec_date:
                    dates.append(f"ATTENDED ({d})")
            for i in fr.get("inte", []):
                d = (
                    i.get("inte|interaction_date")
                    or i.get("INTERESTED_IN|interaction_date")
                    or i.get("~INTERESTED_IN|interaction_date", "")
                )
                if rec_date and d > rec_date:
                    dates.append(f"INTERESTED_IN ({d})")
            if dates:
                influenced[fname] = ", ".join(dates)

        if len(influenced) >= 2:
            found = True
            print(f"* Nodo clave: {rec['username']} (ID: {rec['user_id']}) | Recomendó el: {rec_date}")
            for fname, actions in influenced.items():
                print(f"   -> Amigo influenciado: {fname} | {actions}")

    if not found:
        print("Ningún recomendador alcanzó al menos 2 amigos influenciados posteriormente.")


def query_8_user_event_interactions(client: pydgraph.DgraphClient):
    """Req 8: Vínculos directos e indirectos (amigos directos) entre un usuario y un evento."""
    username = input("Ingresa el username del usuario (ej. ana_gomez): ").strip()
    ev_search = input("Ingresa el nombre (o parte) del evento (ej. Corona Capital): ").strip()
    event_id = select_event_edition(client, ev_search)
    if not event_id:
        return

    query = """
    query req8($uname: string, $eid: string) {
        target_event(func: eq(event_id, $eid)) @filter(type(Event)) {
            ev_uid as uid
            event_name
            date
        }
        user(func: eq(username, $uname)) @filter(type(User)) {
            username
            direct_att: ATTENDED @filter(uid(ev_uid)) { uid }
            direct_int: INTERESTED_IN @filter(uid(ev_uid)) { uid }
            direct_rec: RECOMMENDS @filter(uid(ev_uid)) { uid }
            friends: FRIENDS_WITH {
                username
                f_att: ATTENDED @filter(uid(ev_uid)) { uid }
                f_int: INTERESTED_IN @filter(uid(ev_uid)) { uid }
                f_rec: RECOMMENDS @filter(uid(ev_uid)) { uid }
            }
        }
    }
    """
    data = run_dql(client, query, {"$uname": username, "$eid": event_id})
    users = data.get("user", [])
    evs = data.get("target_event", [])
    if not users or not evs:
        print("Usuario o evento no encontrado.")
        return

    u = users[0]
    ev = evs[0]

    def summarize_rels(node, prefix):
        rels = []
        if node.get(f"{prefix}_att"):
            rels.append("Asistió (ATTENDED)")
        if node.get(f"{prefix}_int"):
            rels.append("Interesado (INTERESTED_IN)")
        if node.get(f"{prefix}_rec"):
            rels.append("Recomendó (RECOMMENDS)")
        return rels

    print(f"\n--- Matriz de interacción: {u['username']} <-> '{ev['event_name']}' ({ev['date']}) ---")
    direct = summarize_rels(u, "direct")
    print(f"Vínculos directos de {u['username']}: {', '.join(direct) if direct else 'Ninguno'}")

    print("Vínculos a través de amigos directos:")
    any_friend = False
    for fr in u.get("friends", []):
        f_rels = summarize_rels(fr, "f")
        if f_rels:
            any_friend = True
            print(f"  -> {fr['username']}: {', '.join(f_rels)}")
    if not any_friend:
        print("  Ningún amigo directo tiene interacción con este evento.")