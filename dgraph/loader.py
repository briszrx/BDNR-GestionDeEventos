import csv
import json
import os
import pydgraph
from dgraph.schema import drop_all_data, apply_schema

DATA_DIR = os.path.join("data", "Dgraph")


def read_csv(filename):
    filepath = os.path.join(DATA_DIR, filename)
    with open(filepath, mode="r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def mutate_in_batches(client: pydgraph.DgraphClient, mutations: list, batch_size: int = 200):
    """Ejecuta mutaciones en lotes y retorna el diccionario acumulado de blank-node -> UID real."""
    uid_map = {}
    for i in range(0, len(mutations), batch_size):
        batch = mutations[i:i + batch_size]
        txn = client.txn()
        try:
            res = txn.mutate(set_obj=batch)
            txn.commit()
            if res.uids:
                uid_map.update(res.uids)
        finally:
            txn.discard()
    return uid_map


def load_all_dgraph(client: pydgraph.DgraphClient, ask_confirmation: bool = True):
    # 1. Confirmación y limpieza con drop_all
    if ask_confirmation:
        resp = input("¿Deseas limpiar Dgraph con drop_all antes de poblar? (s/n): ").strip().lower()
        if resp == "s":
            drop_all_data(client)
    else:
        drop_all_data(client)

    # 2. Aplicar esquema e índices
    apply_schema(client)

    uid_map = {}

    # 3. Cargar Nodos: Users, Events, Topics, Organizers
    print("[Dgraph] Cargando nodos...")
    user_nodes = [
        {
            "uid": f"_:{r['user_id']}",
            "dgraph.type": "User",
            "user_id": r["user_id"],
            "username": r["username"],
            "full_name": r["full_name"],
            "created_at": r["created_at"],
        }
        for r in read_csv("users.csv")
    ]
    uid_map.update(mutate_in_batches(client, user_nodes))

    event_nodes = [
        {
            "uid": f"_:{r['event_id']}",
            "dgraph.type": "Event",
            "event_id": r["event_id"],
            "event_name": r["event_name"],
            "category": r["category"],
            "date": r["date"],
            "venue": r["venue"],
            "city": r["city"],
        }
        for r in read_csv("events.csv")
    ]
    uid_map.update(mutate_in_batches(client, event_nodes))

    topic_nodes = [
        {
            "uid": f"_:{r['topic_id']}",
            "dgraph.type": "Topic",
            "topic_id": r["topic_id"],
            "topic_name": r["topic_name"],
        }
        for r in read_csv("topics.csv")
    ]
    uid_map.update(mutate_in_batches(client, topic_nodes))

    org_nodes = [
        {
            "uid": f"_:{r['organizer_id']}",
            "dgraph.type": "Organizer",
            "organizer_id": r["organizer_id"],
            "organizer_name": r["organizer_name"],
        }
        for r in read_csv("organizers.csv")
    ]
    uid_map.update(mutate_in_batches(client, org_nodes))
    print(f"[Dgraph] Total de nodos creados: {len(uid_map)}")

    # 4. Cargar Relaciones sin Facets (FRIENDS_WITH, ORGANIZES, HAS_TOPIC, HAS_INTEREST)
    print("[Dgraph] Cargando relaciones...")

    friends_edges = []
    for r in read_csv("friends_with.csv"):
        u1, u2 = uid_map.get(r["user_id_1"]), uid_map.get(r["user_id_2"])
        if u1 and u2:
            friends_edges.append({"uid": u1, "FRIENDS_WITH": [{"uid": u2}]})
            friends_edges.append({"uid": u2, "FRIENDS_WITH": [{"uid": u1}]})
    mutate_in_batches(client, friends_edges)

    org_edges = [
        {"uid": uid_map[r["organizer_id"]], "ORGANIZES": [{"uid": uid_map[r["event_id"]]}]}
        for r in read_csv("organizes.csv")
        if r["organizer_id"] in uid_map and r["event_id"] in uid_map
    ]
    mutate_in_batches(client, org_edges)

    topic_edges = [
        {"uid": uid_map[r["event_id"]], "HAS_TOPIC": [{"uid": uid_map[r["topic_id"]]}]}
        for r in read_csv("has_topic.csv")
        if r["event_id"] in uid_map and r["topic_id"] in uid_map
    ]
    mutate_in_batches(client, topic_edges)

    interest_edges = [
        {"uid": uid_map[r["user_id"]], "HAS_INTEREST": [{"uid": uid_map[r["topic_id"]]}]}
        for r in read_csv("has_interest.csv")
        if r["user_id"] in uid_map and r["topic_id"] in uid_map
    ]
    mutate_in_batches(client, interest_edges)

    # 5. Cargar Relaciones con Facet interaction_date
    def load_faceted_edges(csv_file, predicate):
        edges = []
        for r in read_csv(csv_file):
            u_uid = uid_map.get(r["user_id"])
            e_uid = uid_map.get(r["event_id"])
            if u_uid and e_uid:
                edges.append({
                    "uid": u_uid,
                    predicate: [
                        {
                            "uid": e_uid,
                            f"{predicate}|interaction_date": r["interaction_date"]
                        }
                    ]
                })
        mutate_in_batches(client, edges)

    load_faceted_edges("attended.csv", "ATTENDED")
    load_faceted_edges("interested_in.csv", "INTERESTED_IN")
    load_faceted_edges("recommends.csv", "RECOMMENDS")

    # 6. Verificación de conteo de nodos por tipo
    verify_query = """
    {
        users(func: type(User)) { total: count(uid) }
        events(func: type(Event)) { total: count(uid) }
        topics(func: type(Topic)) { total: count(uid) }
        organizers(func: type(Organizer)) { total: count(uid) }
    }
    """
    txn = client.txn(read_only=True)
    try:
        res = txn.query(verify_query)
        counts = json.loads(res.json)
        print("[Dgraph] Verificación de carga:", counts)
    finally:
        txn.discard()