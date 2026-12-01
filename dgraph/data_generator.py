import csv
import os
import random
from datetime import datetime, timedelta, timezone
from faker import Faker

fake = Faker("es_MX")
Faker.seed(42)
random.seed(42)

DATA_DIR = os.path.join("data", "Dgraph")


def ensure_dir():
    os.makedirs(DATA_DIR, exist_ok=True)


def write_csv(filename, fieldnames, rows):
    filepath = os.path.join(DATA_DIR, filename)
    with open(filepath, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    print(f"[Generator] Generado {filepath} ({len(rows)} registros)")


def generate_dgraph_csvs():
    ensure_dir()
    now = datetime(2026, 11, 30, 12, 0, 0, tzinfo=timezone.utc)

    # 1. TOPICS (Temas)
    topic_names = [
        "Rock Alternativo", "Inteligencia Artificial", "Ciberseguridad",
        "Música Electrónica", "Emprendimiento", "Diseño UX/UI",
        "Cine Independiente", "Jazz y Blues", "Desarrollo Web", "Gastronomía"
    ]
    topics = [
        {"topic_id": f"TOP-{i+1:03d}", "topic_name": name}  
        for i, name in enumerate(topic_names)
    ]
    write_csv("topics.csv", ["topic_id", "topic_name"], topics)

    # 2. ORGANIZERS (Organizadores)
    org_names = ["Ocesa", "Live Nation México", "Campus Party", "Talent Land", "Indie Rocks"]
    organizers = [
        {"organizer_id": f"ORG-{i+1:03d}", "organizer_name": name}
        for i, name in enumerate(org_names)
    ]
    write_csv("organizers.csv", ["organizer_id", "organizer_name"], organizers)

    # 3. USERS (30 usuarios, incluyendo usuarios clave para pruebas)
    fixed_users = [
        ("USR-001", "ana_gomez", "Ana Gómez"),
        ("USR-002", "carlos_m", "Carlos Maldonado"),
        ("USR-003", "allison_a", "Allison Ávila"),
        ("USR-004", "isaac_g", "Isaac García"),
        ("USR-005", "sofia_ruiz", "Sofía Ruiz"),
        ("USR-006", "diego_lopez", "Diego López"),
        ("USR-007", "valeria_t", "Valeria Torres"),
        ("USR-008", "mateo_s", "Mateo Sánchez"),
    ]
    users = []
    for uid, uname, fname in fixed_users:
        users.append({
            "user_id": uid,
            "username": uname,
            "full_name": fname,
            "created_at": (now - timedelta(days=random.randint(180, 700))).isoformat()
        })

    for i in range(len(fixed_users) + 1, 31):
        profile = fake.simple_profile()
        users.append({
            "user_id": f"USR-{i:03d}",
            "username": f"{profile['username']}_{i}",
            "full_name": profile["name"],
            "created_at": (now - timedelta(days=random.randint(60, 700))).isoformat()
        })
    write_csv("users.csv", ["user_id", "username", "full_name", "created_at"], users)

    # 4. EVENTS (20 eventos: pasados y futuros, con ediciones repetidas)
    categories = ["Concierto", "Conferencia", "Taller", "Festival"]
    venues_cities = [
        ("Auditorio Telmex", "Guadalajara"),
        ("Foro Sol", "Ciudad de México"),
        ("Expo Guadalajara", "Guadalajara"),
        ("Pabellón M", "Monterrey"),
        ("Teatro Diana", "Guadalajara"),
    ]

    events = [
        {"event_id": "EVT-001", "event_name": "Corona Capital", "category": "Festival",
         "date": (now - timedelta(days=200)).isoformat(), "venue": "Foro Sol", "city": "Ciudad de México"},
        {"event_id": "EVT-002", "event_name": "Corona Capital", "category": "Festival",
         "date": (now - timedelta(days=150)).isoformat(), "venue": "Auditorio Telmex", "city": "Guadalajara"},
        {"event_id": "EVT-003", "event_name": "Noche de Rock Indie", "category": "Concierto",
         "date": (now - timedelta(days=140)).isoformat(), "venue": "Teatro Diana", "city": "Guadalajara"},
        {"event_id": "EVT-004", "event_name": "Cumbre de IA 2026", "category": "Conferencia",
         "date": (now - timedelta(days=120)).isoformat(), "venue": "Expo Guadalajara", "city": "Guadalajara"},
        {"event_id": "EVT-005", "event_name": "Festival Tecate Pal Norte", "category": "Festival",
         "date": (now - timedelta(days=110)).isoformat(), "venue": "Pabellón M", "city": "Monterrey"},
        {"event_id": "EVT-006", "event_name": "Rock en tu Idioma Sinfónico", "category": "Concierto",
         "date": (now + timedelta(days=20)).isoformat(), "venue": "Auditorio Telmex", "city": "Guadalajara"},
        {"event_id": "EVT-007", "event_name": "Hackathon Cloud & IA", "category": "Taller",
         "date": (now + timedelta(days=35)).isoformat(), "venue": "Expo Guadalajara", "city": "Guadalajara"},
        {"event_id": "EVT-008", "event_name": "Festival Pulso GNP", "category": "Festival",
         "date": (now + timedelta(days=50)).isoformat(), "venue": "Foro Sol", "city": "Ciudad de México"},
    ]

    for i in range(9, 21):
        v, c = random.choice(venues_cities)
        offset_days = random.choice([-180, -130, -95, -40, 15, 30, 60])
        events.append({
            "event_id": f"EVT-{i:03d}",
            "event_name": f"{fake.catch_phrase().title()} {2026 if offset_days < 0 else 2027}",
            "category": random.choice(categories),
            "date": (now + timedelta(days=offset_days)).isoformat(),
            "venue": v,
            "city": c
        })
    write_csv("events.csv", ["event_id", "event_name", "category", "date", "venue", "city"], events)

    # 5. ORGANIZES (Organizer -> Event)
    organizes = []
    for idx, ev in enumerate(events):
        org_id = "ORG-001" if idx < 4 else organizers[idx % len(organizers)]["organizer_id"]
        organizes.append({"organizer_id": org_id, "event_id": ev["event_id"]})
    write_csv("organizes.csv", ["organizer_id", "event_id"], organizes)

    # 6. HAS_TOPIC (Event -> Topic)
    has_topic = [
        {"event_id": "EVT-001", "topic_id": "TOP-001"},
        {"event_id": "EVT-002", "topic_id": "TOP-001"},
        {"event_id": "EVT-003", "topic_id": "TOP-001"},
        {"event_id": "EVT-004", "topic_id": "TOP-002"},
        {"event_id": "EVT-006", "topic_id": "TOP-001"},
        {"event_id": "EVT-007", "topic_id": "TOP-002"},
    ]
    for ev in events[8:]:
        has_topic.append({"event_id": ev["event_id"], "topic_id": random.choice(topics)["topic_id"]})
    write_csv("has_topic.csv", ["event_id", "topic_id"], has_topic)

    # 7. HAS_INTEREST (User -> Topic)
    has_interest = [
        {"user_id": "USR-001", "topic_id": "TOP-001"},
        {"user_id": "USR-001", "topic_id": "TOP-002"},
        {"user_id": "USR-002", "topic_id": "TOP-001"},
        {"user_id": "USR-003", "topic_id": "TOP-001"},
        {"user_id": "USR-005", "topic_id": "TOP-001"},
    ]
    for u in users[5:]:
        for t in random.sample(topics, 2):
            has_interest.append({"user_id": u["user_id"], "topic_id": t["topic_id"]})
    write_csv("has_interest.csv", ["user_id", "topic_id"], has_interest)

    # 8. FRIENDS_WITH (Pares de amistad)
    friendships = [
        ("USR-001", "USR-002"),
        ("USR-001", "USR-003"),
        ("USR-002", "USR-004"),
        ("USR-003", "USR-006"),
        ("USR-001", "USR-007"),
        ("USR-001", "USR-008"),
    ]
    for i in range(9, 25):
        friendships.append((f"USR-{i:03d}", f"USR-{i+1:03d}"))
    friendships.extend([
        ("USR-026", "USR-027"),
        ("USR-027", "USR-028"),
        ("USR-028", "USR-029"),
    ])
    write_csv("friends_with.csv", ["user_id_1", "user_id_2"],
              [{"user_id_1": a, "user_id_2": b} for a, b in friendships])

    # 9. ATTENDED (Con interaction_date)
    attended = [
        {"user_id": "USR-001", "event_id": "EVT-001", "interaction_date": (now - timedelta(days=200)).isoformat()},
        {"user_id": "USR-001", "event_id": "EVT-003", "interaction_date": (now - timedelta(days=140)).isoformat()},
        {"user_id": "USR-005", "event_id": "EVT-001", "interaction_date": (now - timedelta(days=200)).isoformat()},
        {"user_id": "USR-005", "event_id": "EVT-003", "interaction_date": (now - timedelta(days=140)).isoformat()},
        {"user_id": "USR-002", "event_id": "EVT-001", "interaction_date": (now - timedelta(days=200)).isoformat()},
        {"user_id": "USR-002", "event_id": "EVT-002", "interaction_date": (now - timedelta(days=150)).isoformat()},
        {"user_id": "USR-002", "event_id": "EVT-003", "interaction_date": (now - timedelta(days=140)).isoformat()},
        {"user_id": "USR-004", "event_id": "EVT-005", "interaction_date": (now - timedelta(days=110)).isoformat()},
        {"user_id": "USR-003", "event_id": "EVT-002", "interaction_date": (now - timedelta(days=150)).isoformat()},
        {"user_id": "USR-007", "event_id": "EVT-002", "interaction_date": (now - timedelta(days=151)).isoformat()},
        {"user_id": "USR-008", "event_id": "EVT-002", "interaction_date": (now - timedelta(days=150)).isoformat()},
    ]
    opinion_leaders = (
        ["USR-001", "USR-002", "USR-003"]
        + [f"USR-{i:03d}" for i in range(10, 25)]
        + ["USR-027", "USR-028"]
    )
    friends_by_user = {}
    for user_id_1, user_id_2 in friendships:
        friends_by_user.setdefault(user_id_1, []).append(user_id_2)
        friends_by_user.setdefault(user_id_2, []).append(user_id_1)

    attended_keys = {(row["user_id"], row["event_id"]) for row in attended}
    for event, leader_id in zip(events, opinion_leaders):
        for friend_id in friends_by_user[leader_id][:2]:
            key = (friend_id, event["event_id"])
            if key not in attended_keys:
                attended.append({
                    "user_id": friend_id,
                    "event_id": event["event_id"],
                    "interaction_date": event["date"],
                })
                attended_keys.add(key)
    write_csv("attended.csv", ["user_id", "event_id", "interaction_date"], attended)

    # 10. INTERESTED_IN (Con interaction_date)
    interested_in = [
        {"user_id": "USR-006", "event_id": "EVT-008", "interaction_date": (now - timedelta(days=10)).isoformat()},
        {"user_id": "USR-004", "event_id": "EVT-002", "interaction_date": (now - timedelta(days=155)).isoformat()},
        {"user_id": "USR-003", "event_id": "EVT-006", "interaction_date": (now - timedelta(days=5)).isoformat()},
    ]
    write_csv("interested_in.csv", ["user_id", "event_id", "interaction_date"], interested_in)

    # 11. RECOMMENDS (Con interaction_date)
    recommendation_date = datetime(2026, 1, 10, 12, 0, 0, tzinfo=timezone.utc).isoformat()
    recommends = [
        {
            "user_id": leader_id,
            "event_id": event["event_id"],
            "interaction_date": recommendation_date,
        }
        for event, leader_id in zip(events, opinion_leaders)
    ]
    write_csv("recommends.csv", ["user_id", "event_id", "interaction_date"], recommends)


if __name__ == "__main__":
    generate_dgraph_csvs()