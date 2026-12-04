KEYSPACE = "gestion_eventos"

TABLES = (
    "user_interactions",
    "user_attendances",
    "changes_on_event",
    "events_by_venue",
    "activity_by_category",
    "events_by_availability",
)


def generar_tablas(session, recrear_tablas_de_eventos=False):
    session.execute(
        f"""
        CREATE KEYSPACE IF NOT EXISTS {KEYSPACE}
        WITH replication = {{
            'class': 'SimpleStrategy',
            'replication_factor': 1
        }}
        """
    )
    session.set_keyspace(KEYSPACE)

    if recrear_tablas_de_eventos:
        for table_name in (
            "events_by_venue",
            "events_by_category",
            "events_by_availability",
        ):
            session.execute(f"DROP TABLE IF EXISTS {table_name}")

    statements = [
        """
        CREATE TABLE IF NOT EXISTS user_interactions (
            username text,
            interaction_time timestamp,
            interaction_type text,
            event_name text,
            category text,
            details text,
            PRIMARY KEY ((username), interaction_time, interaction_type)
        ) WITH CLUSTERING ORDER BY (
            interaction_time DESC,
            interaction_type ASC
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS user_attendances (
            username text,
            attendance_time timestamp,
            venue_name text,
            event_name text,
            attendance_status text,
            access_type text,
            stay_duration float,
            PRIMARY KEY ((username), attendance_time, venue_name)
        ) WITH CLUSTERING ORDER BY (
            attendance_time DESC,
            venue_name ASC
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS changes_on_event (
            event_name text,
            change_time timestamp,
            change_type text,
            previous_status text,
            new_status text,
            changed_by text,
            description text,
            PRIMARY KEY ((event_name), change_time, change_type)
        ) WITH CLUSTERING ORDER BY (
            change_time DESC,
            change_type ASC
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS events_by_venue (
            venue_name text,
            event_date timestamp,
            event_name text,
            category text,
            status text,
            attendees_count int,
            PRIMARY KEY ((venue_name), event_date, event_name)
        ) WITH CLUSTERING ORDER BY (
            event_date ASC,
            event_name ASC
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS events_by_category (
            category text,
            event_date timestamp,
            event_name text,
            venue_name text,
            registered_attendees int,
            available_spots int,
            interactions_count int,
            PRIMARY KEY ((category), event_date, event_name)
        ) WITH CLUSTERING ORDER BY (
            event_date ASC,
            event_name ASC
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS events_by_availability (
            availability text,
            registered_attendees int,
            event_name text,
            event_date timestamp,
            venue_name text,
            available_spots int,
            PRIMARY KEY (
                (availability),
                registered_attendees,
                event_name,
                event_date
            )
        ) WITH CLUSTERING ORDER BY (
            registered_attendees DESC,
            event_name ASC,
            event_date ASC
        )
        """,
    ]

    for statement in statements:
        session.execute(statement)

    print(f"[Cassandra] Keyspace '{KEYSPACE}' y tablas listos.")


if __name__ == "__main__":
    from connect import close_connections, get_cassandra_session

    try:
        cassandra_session = get_cassandra_session()
        generar_tablas(cassandra_session)
    finally:
        close_connections()