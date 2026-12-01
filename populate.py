
import csv
import random
from datetime import datetime, timedelta
from bson.objectid import ObjectId
from faker import Faker
from connect import get_mongo_connection, get_dgraph_connection, close_connections
from dgraph.data_generator import generate_dgraph_csvs
from dgraph.loader import load_all_dgraph
from mongo.generar_datos_mongo import generar_datos_mongo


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

            # 3b. Arreglo ticket_tiers + 4. Consistencia entre cupos disponibles, asistentes registrados y capacidad de la sede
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

    # Limpiar colecciones previas para evitar duplicados al re-ejecutar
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
    generate_dgraph_csvs()
    client = get_dgraph_connection()
    load_all_dgraph(client, ask_confirmation=True)


if __name__ == "__main__":
    populate_cassandra()
    populate_mongodb()
    populate_dgraph()
    close_connections()