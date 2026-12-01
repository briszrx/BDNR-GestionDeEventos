import csv
import json
import os
import random
from datetime import datetime, timedelta
from bson.objectid import ObjectId
from faker import Faker
import pydgraph
from connect import get_mongo_connection, get_dgraph_connection, close_connections
from mongo.generar_datos_mongo import generar_datos_mongo
from dgraph.data_generator import generate_dgraph_csvs
from dgraph.schema import drop_all_data, apply_schema


def populate_cassandra():
    # 1. Se abre cada CSV de data/Cassandra/ con csv.DictReader, que entrega cada fila como diccionario.
    # 2. Se convierten los tipos antes de insertar (int(), float(), fechas con datetime).
    # 3. Se prepara una sentencia INSERT por tabla con session.prepare(), como en el laboratorio.
    # 4. Cassandra modela una tabla por consulta: el mismo dato se inserta en todas las tablas que lo necesiten.
    # 5. Se recorren las filas y se insertan en lotes pequeños con BatchStatement (como execute_batch de la tarea de logística).
    # 6. Las tablas de resumen (actividad por categoría, eventos por disponibilidad) se calculan a partir de
    #    los eventos, asistencias, cancelaciones e interacciones ya generados.
    # 7. Se valida con un SELECT / conteo por tabla.
    pass


def populate_mongodb():
    generar_datos_mongo()
    fake = Faker("es_MX")
    Faker.seed(42)
    random.seed(42)

    db = get_mongo_connection()

    # 1. Se abre el CSV/JSON de data/Mongo/ (csv.DictReader o json.load).
    venues_docs = []
    capacidad_por_sede = {}

    with open("data/Mongo/venues.csv", "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            max_cap = int(row["max_capacity"])
            capacidad_por_sede[row["_id"]] = max_cap
            venues_docs.append({
                "_id": ObjectId(row["_id"]),
                "venue_name": row["venue_name"],
                "city": row["city"],
                "address": row["address"],
                "max_capacity": max_cap
            })

    events_docs = []
    with open("data/Mongo/events.csv", "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            # 2. Se convierten los tipos (precio a float, cupos a int, fechas a datetime) y se arma un documento por evento.
            fecha_evento = datetime.fromisoformat(row["date"])
            precio_base = float(row["price"])
            max_cap_sede = capacidad_por_sede.get(row["venue_id"], 5000)

            # 3. Los arreglos anidados de agenda y de boletaje se generan con Faker dentro de cada documento.
            schedule = []
            hora_cursor = fecha_evento
            for idx in range(1, random.randint(3, 5) + 1):
                duracion = random.choice([45, 60, 90])
                fin_actividad = hora_cursor + timedelta(minutes=duracion)
                schedule.append({
                    "start_time": hora_cursor,
                    "end_time": fin_actividad,
                    "activity_name": f"Bloque {idx}: {fake.bs().capitalize()}",
                    "performer_or_speaker": fake.name()
                })
                hora_cursor = fin_actividad + timedelta(minutes=15)

            # 4. Se mantiene consistencia entre cupos disponibles, asistentes registrados y capacidad de la sede.
            cap_general = int(max_cap_sede * 0.60)
            cap_preferente = int(max_cap_sede * 0.25)
            cap_vip = max_cap_sede - cap_general - cap_preferente

            disp_general = random.randint(0, cap_general)
            disp_preferente = random.randint(0, cap_preferente)
            disp_vip = random.randint(0, cap_vip)

            ticket_tiers = [
                {
                    "tier_name": "General",
                    "price": precio_base,
                    "capacity": cap_general,
                    "available_spots": disp_general
                },
                {
                    "tier_name": "Preferente",
                    "price": round(precio_base * 1.5, 2),
                    "capacity": cap_preferente,
                    "available_spots": disp_preferente
                },
                {
                    "tier_name": "VIP",
                    "price": round(precio_base * 2.2, 2),
                    "capacity": cap_vip,
                    "available_spots": disp_vip
                }
            ]

            available_spots = disp_general + disp_preferente + disp_vip
            registered_attendees = max_cap_sede - available_spots

            events_docs.append({
                "_id": ObjectId(row["_id"]),
                "name": row["name"],
                "description": row["description"],
                "date": fecha_evento,
                "category": row["category"],
                "status": row["status"],
                "price": precio_base,
                "available_spots": available_spots,
                "registered_attendees": registered_attendees,
                "organizer_name": row["organizer_name"],
                "venue_id": ObjectId(row["venue_id"]),
                "venue_name": row["venue_name"],
                "city": row["city"],
                "schedule": schedule,
                "ticket_tiers": ticket_tiers
            })

    db["venue"].delete_many({})
    db["events"].delete_many({})

    # 5. Se insertan las colecciones con insert_many(), como en el laboratorio de PyMongo.
    if venues_docs:
        db["venue"].insert_many(venues_docs)
    if events_docs:
        db["events"].insert_many(events_docs)

    # 6. Se crean los índices pensados para las consultas del proyecto.
    events_col = db["events"]
    events_col.create_index([("name", 1)])
    events_col.create_index([("category", 1), ("date", 1)])
    events_col.create_index([("organizer_name", 1), ("status", 1)])
    events_col.create_index([("venue_name", 1), ("date", 1)])
    events_col.create_index([("city", 1), ("date", 1)])
    events_col.create_index([("name", "text"), ("description", "text"), ("category", "text")])

    # 7. Se valida con count_documents().
    total_venues = db["venue"].count_documents({})
    total_events = db["events"].count_documents({})
    print(f"[MongoDB] Colección 'venue': {total_venues} documentos insertados.")
    print(f"[MongoDB] Colección 'events': {total_events} documentos insertados.")


def populate_dgraph():
    def _read_csv(filename):
        filepath = os.path.join("data", "Dgraph", filename)
        with open(filepath, mode="r", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def _mutate_in_batches(client: pydgraph.DgraphClient, mutations: list, batch_size: int = 200):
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

    # 7. Generar los CSV base de data/Dgraph/ (red de amigos, co-asistencias, inactivos y recurrentes)
    generate_dgraph_csvs()
    client = get_dgraph_connection()

    # 8. Para volver a poblar sin duplicar, se limpia antes con drop_all (pidiendo confirmación, como en la actividad).
    resp = input("¿Deseas limpiar Dgraph con drop_all antes de poblar? (s/n): ").strip().lower()
    if resp == "s":
        drop_all_data(client)

    # 1. Se aplica el schema (predicados, tipos e índices) con client.alter(pydgraph.Operation(schema=schema)).
    apply_schema(client)

    # 2 y 3. Se leen los CSV de data/Dgraph/ con csv.DictReader y se arman los nodos con "_:etiqueta" y "dgraph.type".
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
        for r in _read_csv("users.csv")
    ]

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
        for r in _read_csv("events.csv")
    ]

    topic_nodes = [
        {
            "uid": f"_:{r['topic_id']}",
            "dgraph.type": "Topic",
            "topic_id": r["topic_id"],
            "topic_name": r["topic_name"],
        }
        for r in _read_csv("topics.csv")
    ]

    org_nodes = [
        {
            "uid": f"_:{r['organizer_id']}",
            "dgraph.type": "Organizer",
            "organizer_id": r["organizer_id"],
            "organizer_name": r["organizer_name"],
        }
        for r in _read_csv("organizers.csv")
    ]

    # 4. Se insertan los nodos con txn.mutate(set_obj=lista), txn.commit() y txn.discard() en finally, guardando res.uids.
    uids = {}
    uids.update(_mutate_in_batches(client, user_nodes))
    uids.update(_mutate_in_batches(client, event_nodes))
    uids.update(_mutate_in_batches(client, topic_nodes))
    uids.update(_mutate_in_batches(client, org_nodes))
    print(f"[Dgraph] Total de nodos creados: {len(uids)}")

    # 5 y 6. Se leen los CSV de relaciones y se crean las aristas usando los UID reales asignados por Dgraph.
    print("[Dgraph] Cargando relaciones...")

    friends_edges = []
    for r in _read_csv("friends_with.csv"):
        u1, u2 = uids.get(r["user_id_1"]), uids.get(r["user_id_2"])
        if u1 and u2:
            friends_edges.append({"uid": u1, "FRIENDS_WITH": [{"uid": u2}]})
            friends_edges.append({"uid": u2, "FRIENDS_WITH": [{"uid": u1}]})
    _mutate_in_batches(client, friends_edges)

    org_edges = [
        {"uid": uids[r["organizer_id"]], "ORGANIZES": [{"uid": uids[r["event_id"]]}]}
        for r in _read_csv("organizes.csv")
        if r["organizer_id"] in uids and r["event_id"] in uids
    ]
    _mutate_in_batches(client, org_edges)

    topic_edges = [
        {"uid": uids[r["event_id"]], "HAS_TOPIC": [{"uid": uids[r["topic_id"]]}]}
        for r in _read_csv("has_topic.csv")
        if r["event_id"] in uids and r["topic_id"] in uids
    ]
    _mutate_in_batches(client, topic_edges)

    interest_edges = [
        {"uid": uids[r["user_id"]], "HAS_INTEREST": [{"uid": uids[r["topic_id"]]}]}
        for r in _read_csv("has_interest.csv")
        if r["user_id"] in uids and r["topic_id"] in uids
    ]
    _mutate_in_batches(client, interest_edges)

    # Relaciones con facet interaction_date (ATTENDED, INTERESTED_IN, RECOMMENDS)
    for csv_file, predicate in [
        ("attended.csv", "ATTENDED"),
        ("interested_in.csv", "INTERESTED_IN"),
        ("recommends.csv", "RECOMMENDS"),
    ]:
        faceted_edges = []
        for r in _read_csv(csv_file):
            u_uid = uids.get(r["user_id"])
            e_uid = uids.get(r["event_id"])
            if u_uid and e_uid:
                faceted_edges.append({
                    "uid": u_uid,
                    predicate: [
                        {
                            "uid": e_uid,
                            f"{predicate}|interaction_date": r["interaction_date"],
                        }
                    ],
                })
        _mutate_in_batches(client, faceted_edges)

    # 9. Se valida con una consulta type(...) usando client.txn(read_only=True).query().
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


if __name__ == "__main__":
    populate_cassandra()
    populate_mongodb()
    populate_dgraph()
    close_connections()