import csv
import json
import os
import random
from datetime import datetime, timedelta, timezone
from bson.objectid import ObjectId
from faker import Faker
import pydgraph
from connect import get_mongo_connection, get_dgraph_connection, close_connections
from mongo.generar_datos_mongo import generar_datos_mongo
from dgraph.data_generator import generate_dgraph_csvs
from dgraph.schema import drop_all_data, apply_schema


def populate_cassandra():
    import importlib.util
    from cassandra.query import BatchStatement, BatchType
    from connect import get_cassandra_session

    # Fija semillas para reproducibilidad y genera los CSV base desde Mongo y Dgraph.
    # Cassandra usa los catálogos de eventos de Mongo y Dgraph, y los usuarios
    # definidos por Dgraph.
    Faker.seed(42)
    random.seed(42)
    generar_datos_mongo()
    generate_dgraph_csvs()

    # Importa el módulo generar_tablas.py desde su ruta física, abre sesión
    # en Cassandra, recrea las tablas y selecciona el keyspace 'gestion_eventos'.
    schema_path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "cassandra",
        "generar_tablas.py",
    )
    spec = importlib.util.spec_from_file_location(
        "gestion_eventos_cassandra_schema", schema_path
    )
    if spec is None or spec.loader is None:
        raise ImportError(f"No se pudo cargar el esquema: {schema_path}")

    schema = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(schema)

    session = get_cassandra_session()
    schema.generar_tablas(session, recrear_tablas_de_eventos=True)
    session.set_keyspace("gestion_eventos")

    # Vacía las 6 tablas destino antes de insertar los nuevos registros.
    table_names = (
        "user_interactions",
        "user_attendances",
        "changes_on_event",
        "events_by_venue",
        "events_by_category",
        "events_by_availability",
    )
    for table_name in table_names:
        session.execute(f"TRUNCATE {table_name}")

    # Carga sedes, eventos y usuarios en memoria, creando diccionarios de
    # búsqueda rápida por ID y por (nombre, ciudad).
    def leer_csv(path):
        with open(path, mode="r", encoding="utf-8", newline="") as file:
            return list(csv.DictReader(file))

    venues = leer_csv(os.path.join("data", "Mongo", "venues.csv"))
    mongo_events = leer_csv(os.path.join("data", "Mongo", "events.csv"))
    dgraph_events = leer_csv(os.path.join("data", "Dgraph", "events.csv"))
    usernames = [
        user["username"]
        for user in leer_csv(os.path.join("data", "Dgraph", "users.csv"))
    ]
    venues_by_id = {venue["_id"]: venue for venue in venues}
    venues_by_name_city = {
        (venue["venue_name"], venue["city"]): venue for venue in venues
    }

    # Consolida los eventos de Mongo y Dgraph en un catálogo único sin duplicados,
    # normalizando las fechas ISO a UTC sin zona horaria.
    rng = random.Random(42)
    fecha_referencia = datetime(2026, 11, 30, 12, 0, 0)
    events_by_key = {}

    def normalizar_fecha(value):
        event_date = datetime.fromisoformat(value)
        if event_date.tzinfo is not None:
            event_date = event_date.astimezone(timezone.utc).replace(tzinfo=None)
        return event_date

    for event in mongo_events:
        venue = venues_by_id.get(event["venue_id"])
        if venue is None:
            raise ValueError(
                f"No se encontró la sede {event['venue_id']} "
                f"del evento {event['_id']}"
            )
        event_date = normalizar_fecha(event["date"])
        key = (
            event["name"],
            event["category"],
            event_date,
            event["venue_name"],
            event["city"],
        )
        events_by_key[key] = {
            "name": event["name"],
            "category": event["category"],
            "date": event_date,
            "venue_name": event["venue_name"],
            "city": event["city"],
            "status": event["status"].strip().lower(),
            "max_capacity": int(venue["max_capacity"]),
        }

    for event in dgraph_events:
        event_date = normalizar_fecha(event["date"])
        key = (
            event["event_name"],
            event["category"],
            event_date,
            event["venue"],
            event["city"],
        )
        venue = venues_by_name_city.get((event["venue"], event["city"]))
        if venue is None:
            raise ValueError(
                f"No se encontró la sede {event['venue']} en {event['city']}"
            )
        events_by_key.setdefault(
            key,
            {
                "name": event["event_name"],
                "category": event["category"],
                "date": event_date,
                "venue_name": event["venue"],
                "city": event["city"],
                "status": (
                    "finalizado"
                    if event_date <= fecha_referencia
                    else "activo"
                ),
                "max_capacity": int(venue["max_capacity"]),
            },
        )

    # Calcula el aforo disponible/ocupado por evento y genera dos entradas de
    # auditoría por cada uno (creación y actualización de estado).
    event_records = []
    interaction_rows = []
    attendance_rows = []
    change_rows = []
    interaction_counts = {}
    attendance_counts = {}

    used_interaction_keys = set()
    used_attendance_keys = set()

    for event in events_by_key.values():
        event_date = event["date"]
        status = event["status"]
        capacity = event["max_capacity"]

        if status == "cancelado":
            available_spots = 0
            registered_attendees = 0
        else:
            available_spots = rng.randint(0, capacity)
            registered_attendees = capacity - available_spots

        record = {
            "event_name": event["name"],
            "event_date": event_date,
            "category": event["category"],
            "venue_name": event["venue_name"],
            "status": status,
            "city": event["city"],
            "registered_attendees": registered_attendees,
            "available_spots": available_spots,
        }
        event_records.append(record)
        interaction_counts[event["name"], event_date] = 0
        attendance_counts[event["name"], event_date] = 0

        created_time = min(event_date - timedelta(days=30), fecha_referencia)
        status_change_time = min(event_date - timedelta(days=1), fecha_referencia)
        if status_change_time <= created_time:
            status_change_time = created_time + timedelta(minutes=1)

        change_rows.append(
            (
                event["name"],
                created_time,
                "evento_creado",
                "",
                "creado",
                "admin",
                "Registro inicial del evento",
            )
        )
        change_rows.append(
            (
                event["name"],
                status_change_time,
                "cancelacion" if status == "cancelado" else "estado_actualizado",
                "programado",
                status,
                "admin",
                "Actualización del estado del evento",
            )
        )

    # Asigna entre 5 y 12 interacciones aleatorias por usuario, evita colisiones
    # en la clave primaria sumando segundos y acumula el total por evento.
    interaction_types = (
        "vista",
        "interes",
        "comentario",
        "incidente",
        "agresion",
    )

    for username in usernames:
        selected_events = rng.sample(
            event_records,
            k=min(len(event_records), rng.randint(5, 12)),
        )

        for index, event in enumerate(selected_events):
            base_time = min(event["event_date"], fecha_referencia)
            interaction_time = base_time - timedelta(
                days=rng.randint(0, 30),
                hours=rng.randint(0, 23),
                seconds=index,
            )
            interaction_type = rng.choice(interaction_types)

            # interaction_type forma parte de la clave primaria de la tabla.
            key = (username, interaction_time, interaction_type)
            while key in used_interaction_keys:
                interaction_time += timedelta(seconds=1)
                key = (username, interaction_time, interaction_type)
            used_interaction_keys.add(key)

            interaction_rows.append(
                (
                    username,
                    interaction_time,
                    interaction_type,
                    event["event_name"],
                    event["category"],
                    f"Interacción de prueba: {interaction_type}",
                )
            )
            interaction_counts[
                event["event_name"], event["event_date"]
            ] += 1

    # Genera registros de asistencia (máximo 20 por evento) solo para eventos
    # pasados y no cancelados, asignando tipo de acceso y duración de estancia.
    for event in event_records:
        if event["status"] == "cancelado" or event["event_date"] > fecha_referencia:
            continue

        key_event = (event["event_name"], event["event_date"])
        attendee_count = min(
            len(usernames),
            event["registered_attendees"],
            20,
        )
        if attendee_count == 0:
            continue

        for username in rng.sample(usernames, k=attendee_count):
            attendance_time = event["event_date"] + timedelta(
                hours=rng.randint(1, 5)
            )
            key = (username, attendance_time, event["venue_name"])
            while key in used_attendance_keys:
                attendance_time += timedelta(seconds=1)
                key = (username, attendance_time, event["venue_name"])
            used_attendance_keys.add(key)

            attendance_status = rng.choice(("asistio", "visito"))
            access_type = rng.choice(("general", "preferente", "vip"))
            stay_duration = (
                float(rng.randint(60, 240))
                if attendance_status == "asistio"
                else float(rng.randint(10, 50))
            )

            attendance_rows.append(
                (
                    username,
                    attendance_time,
                    event["venue_name"],
                    event["event_name"],
                    attendance_status,
                    access_type,
                    stay_duration,
                )
            )
            attendance_counts[key_event] += 1

    # Prepara las filas para events_by_venue, events_by_category y
    # events_by_availability combinando datos del evento con los conteos calculados.
    venue_rows = []
    category_rows = []
    availability_rows = []

    for event in event_records:
        event_key = (event["event_name"], event["event_date"])
        venue_rows.append(
            (
                event["venue_name"],
                event["event_date"],
                event["event_name"],
                event["category"],
                event["status"],
                attendance_counts[event_key],
            )
        )
        category_rows.append(
            (
                event["category"],
                event["event_date"],
                event["event_name"],
                event["venue_name"],
                event["registered_attendees"],
                event["available_spots"],
                interaction_counts[event_key],
            )
        )

        if event["status"] != "cancelado":
            availability = (
                "disponible" if event["available_spots"] > 0 else "lleno"
            )
            availability_rows.append(
                (
                    availability,
                    event["registered_attendees"],
                    event["event_name"],
                    event["event_date"],
                    event["venue_name"],
                    event["available_spots"],
                )
            )

    # Prepara las sentencias INSERT, ejecuta escrituras en lotes UNLOGGED de 50
    # registros por eficiencia e imprime el conteo final por tabla.
    inserts = {
        "user_interactions": (
            """
            INSERT INTO user_interactions (
                username, interaction_time, interaction_type,
                event_name, category, details
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            interaction_rows,
        ),
        "user_attendances": (
            """
            INSERT INTO user_attendances (
                username, attendance_time, venue_name, event_name,
                attendance_status, access_type, stay_duration
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            attendance_rows,
        ),
        "changes_on_event": (
            """
            INSERT INTO changes_on_event (
                event_name, change_time, change_type, previous_status,
                new_status, changed_by, description
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            change_rows,
        ),
        "events_by_venue": (
            """
            INSERT INTO events_by_venue (
                venue_name, event_date, event_name, category,
                status, attendees_count
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            venue_rows,
        ),
        "events_by_category": (
            """
            INSERT INTO events_by_category (
                category, event_date, event_name, venue_name,
                registered_attendees, available_spots, interactions_count
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            category_rows,
        ),
        "events_by_availability": (
            """
            INSERT INTO events_by_availability (
                availability, registered_attendees, event_name,
                event_date, venue_name, available_spots
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            availability_rows,
        ),
    }

    batch_size = 50
    for table_name, (insert_cql, rows) in inserts.items():
        prepared = session.prepare(insert_cql)

        for start in range(0, len(rows), batch_size):
            batch = BatchStatement(batch_type=BatchType.UNLOGGED)
            for row in rows[start:start + batch_size]:
                batch.add(prepared, row)
            session.execute(batch)

    for table_name in table_names:
        result = session.execute(
            f"SELECT COUNT(*) AS total FROM {table_name}"
        ).one()
        print(f"[Cassandra] {table_name}: {result.total} filas insertadas.")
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

    # Mantener los usuarios y eventos sincronizados con los usados por Cassandra.
    Faker.seed(42)
    random.seed(42)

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