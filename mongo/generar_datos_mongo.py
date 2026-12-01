import csv
import os
import random
from datetime import datetime, timedelta
from faker import Faker

fake = Faker("es_MX")
Faker.seed(42)
random.seed(42)


def hex_id(prefijo, numero):
    return f"{prefijo}{numero:018d}"


def generar_datos_mongo():
    os.makedirs("data/Mongo", exist_ok=True)
    now = datetime(2026, 11, 30, 12, 0, 0)

    # 1. Sedes compartidas con Dgraph + 2 'Auditorio Metropolitano' para desambiguar en Req 4
    venues = [
        {"_id": hex_id("646000", 1), "venue_name": "Auditorio Telmex", "city": "Guadalajara", "address": "Obreros de Cananea 747, Zapopan, Jal.", "max_capacity": 11500},
        {"_id": hex_id("646000", 2), "venue_name": "Foro Sol", "city": "Ciudad de México", "address": "Viaducto Río de la Piedad s/n, Iztacalco, CDMX", "max_capacity": 65000},
        {"_id": hex_id("646000", 3), "venue_name": "Expo Guadalajara", "city": "Guadalajara", "address": "Av. Mariano Otero 1499, Verde Valle, Jal.", "max_capacity": 12000},
        {"_id": hex_id("646000", 4), "venue_name": "Pabellón M", "city": "Monterrey", "address": "Av. Constitución s/n, Centro, Monterrey, N.L.", "max_capacity": 4500},
        {"_id": hex_id("646000", 5), "venue_name": "Teatro Diana", "city": "Guadalajara", "address": "Av. 16 de Septiembre 710, Centro, Guadalajara, Jal.", "max_capacity": 2345},
        {"_id": hex_id("646000", 6), "venue_name": "Auditorio Metropolitano", "city": "Guadalajara", "address": "Av. Patria 1201, Zapopan, Jal.", "max_capacity": 4200},
        {"_id": hex_id("646000", 7), "venue_name": "Auditorio Metropolitano", "city": "Puebla", "address": "Calle Sirio, Reserva Territorial Atlixcáyotl, Puebla", "max_capacity": 5000}
    ]

    with open("data/Mongo/venues.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["_id", "venue_name", "city", "address", "max_capacity"])
        writer.writeheader()
        writer.writerows(venues)

    # 2. Los 8 eventos fijos idénticos a Dgraph (mismos nombres, categorías, fechas, sedes y organizadores)
    eventos_fijos = [
        ("Corona Capital", "Festival", "Ocesa", venues[1], "finalizado", (now - timedelta(days=200)).strftime("%Y-%m-%dT%H:%M:%S"),
         "Festival de rock alternativo e indie en Ciudad de México con bandas internacionales."),
        ("Corona Capital", "Festival", "Ocesa", venues[0], "finalizado", (now - timedelta(days=150)).strftime("%Y-%m-%dT%H:%M:%S"),
         "Edición Guadalajara del festival de rock alternativo e indie."),
        ("Noche de Rock Indie", "Concierto", "Ocesa", venues[4], "finalizado", (now - timedelta(days=140)).strftime("%Y-%m-%dT%H:%M:%S"),
         "Concierto de rock alternativo y bandas independientes en Teatro Diana."),
        ("Cumbre de IA 2026", "Conferencia", "Ocesa", venues[2], "finalizado", (now - timedelta(days=120)).strftime("%Y-%m-%dT%H:%M:%S"),
         "Conferencia internacional de inteligencia artificial y bases de datos NoSQL."),
        ("Festival Tecate Pal Norte", "Festival", "Live Nation México", venues[3], "finalizado", (now - timedelta(days=110)).strftime("%Y-%m-%dT%H:%M:%S"),
         "Festival de música rock, pop y alternativo en Monterrey."),
        ("Rock en tu Idioma Sinfónico", "Concierto", "Campus Party", venues[0], "activo", (now + timedelta(days=20)).strftime("%Y-%m-%dT%H:%M:%S"),
         "Concierto sinfónico con clásicos del rock en español en Auditorio Telmex."),
        ("Hackathon Cloud & IA", "Taller", "Talent Land", venues[2], "activo", (now + timedelta(days=35)).strftime("%Y-%m-%dT%H:%M:%S"),
         "Taller práctico de inteligencia artificial, nube y sistemas distribuidos."),
        ("Festival Pulso GNP", "Festival", "Indie Rocks", venues[1], "activo", (now + timedelta(days=50)).strftime("%Y-%m-%dT%H:%M:%S"),
         "Festival de rock alternativo y música electrónica al aire libre.")
    ]

    # 3. 52 eventos adicionales para pruebas amplias en MongoDB
    categorias = ["Concierto", "Festival", "Conferencia", "Taller"]
    organizadores = ["Ocesa", "Live Nation México", "Campus Party", "Talent Land", "Indie Rocks"]
    temas_desc = [
        "festival de rock alternativo y música indie con escenarios simultáneos",
        "concierto sinfónico y música electrónica en vivo",
        "conferencia internacional de inteligencia artificial y desarrollo web",
        "taller práctico de ciberseguridad, arquitectura de software y bases de datos"
    ]

    events = []
    for i in range(1, 61):
        if i <= len(eventos_fijos):
            nombre, cat, org, sede, status, fecha_iso, desc = eventos_fijos[i - 1]
        else:
            if i == 9:
                sede = venues[5]  # Auditorio Metropolitano Guadalajara
                dias_offset = 15
            elif i == 10:
                sede = venues[6]  # Auditorio Metropolitano Puebla
                dias_offset = 25
            else:
                sede = random.choice(venues)
                dias_offset = random.randint(-180, 120)

            cat = random.choice(categorias)
            org = random.choice(organizadores)
            hora = random.choice([10, 14, 18, 20, 21])
            fecha_dt = (now + timedelta(days=dias_offset)).replace(hour=hora, minute=0, second=0)
            fecha_iso = fecha_dt.strftime("%Y-%m-%dT%H:%M:%S")
            status = random.choice(["finalizado", "cancelado"]) if fecha_dt < now else random.choice(["activo", "activo", "cancelado"])
            prefijo = random.choice(["Noche de", "Festival", "Gira", "Foro", "Encuentro", "Ciclo"])
            nombre = f"{prefijo} {fake.catch_phrase().split()[0].capitalize()} {cat} #{i}"
            desc = f"{fake.sentence(nb_words=8)} Enfocado en {random.choice(temas_desc)}."

        precio_base = float(random.choice([250, 450, 750, 1200, 1850, 2400]))

        events.append({
            "_id": hex_id("647000", i),
            "name": nombre,
            "description": desc,
            "date": fecha_iso,
            "category": cat,
            "status": status,
            "price": precio_base,
            "organizer_name": org,
            "venue_id": sede["_id"],
            "venue_name": sede["venue_name"],
            "city": sede["city"]
        })

    with open("data/Mongo/events.csv", "w", newline="", encoding="utf-8") as f:
        campos = ["_id", "name", "description", "date", "category", "status",
                  "price", "organizer_name", "venue_id", "venue_name", "city"]
        writer = csv.DictWriter(f, fieldnames=campos)
        writer.writeheader()
        writer.writerows(events)

    print("[Generator] Generados data/Mongo/venues.csv (7 sedes) y data/Mongo/events.csv (60 eventos).")


if __name__ == "__main__":
    generar_datos_mongo()