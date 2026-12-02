KEYSPACE = "gestion_eventos"


def _validar_rango(fecha_inicio, fecha_fin):
    if fecha_inicio > fecha_fin:
        raise ValueError("fecha_inicio no puede ser posterior a fecha_fin")


def req1_ultimas_interacciones(session, username, limit=15):
    """Últimas interacciones de un usuario."""
    if limit <= 0:
        raise ValueError("limit debe ser mayor que cero")

    query = f"""
        SELECT username, interaction_time, interaction_type,
               event_name, category, details
        FROM {KEYSPACE}.user_interactions
        WHERE username = %s
        LIMIT {int(limit)}
    """
    return list(session.execute(query, (username,)))


def req2_eventos_por_sede(session, venue_name, fecha_inicio, fecha_fin):
    """Eventos de una sede en un rango de fechas."""
    _validar_rango(fecha_inicio, fecha_fin)

    query = f"""
        SELECT venue_name, event_date, event_name, category,
               status, attendees_count
        FROM {KEYSPACE}.events_by_venue
        WHERE venue_name = %s
          AND event_date >= %s
          AND event_date <= %s
    """
    return list(session.execute(query, (venue_name, fecha_inicio, fecha_fin)))


def req3_cambios_de_evento(session, event_name, change_type=None):
    """Historial de cambios de un evento, con filtro opcional por tipo."""
    query = f"""
        SELECT event_name, change_time, change_type, previous_status,
               new_status, changed_by, description
        FROM {KEYSPACE}.changes_on_event
        WHERE event_name = %s
    """
    rows = list(session.execute(query, (event_name,)))

    if change_type:
        rows = [row for row in rows if row.change_type == change_type]

    return rows


def req4_interacciones_por_rango(
    session,
    username,
    fecha_inicio,
    fecha_fin,
    interaction_type=None,
):
    """Interacciones de un usuario en un rango, filtradas opcionalmente por tipo."""
    _validar_rango(fecha_inicio, fecha_fin)

    query = f"""
        SELECT username, interaction_time, interaction_type,
               event_name, category, details
        FROM {KEYSPACE}.user_interactions
        WHERE username = %s
          AND interaction_time >= %s
          AND interaction_time <= %s
    """
    rows = list(
        session.execute(query, (username, fecha_inicio, fecha_fin))
    )

    if interaction_type:
        rows = [
            row for row in rows
            if row.interaction_type == interaction_type
        ]

    return rows


def req5_visitas_usuario_en_sede(
    session,
    username,
    venue_name,
    fecha_inicio,
    fecha_fin,
):
    """Visitas y asistencias de un usuario en una sede y rango de fechas."""
    _validar_rango(fecha_inicio, fecha_fin)

    query = f"""
        SELECT username, attendance_time, venue_name, event_name,
               attendance_status, access_type, stay_duration
        FROM {KEYSPACE}.user_attendances
        WHERE username = %s
          AND attendance_time >= %s
          AND attendance_time <= %s
    """
    rows = list(
        session.execute(query, (username, fecha_inicio, fecha_fin))
    )

    return [row for row in rows if row.venue_name == venue_name]


def req6_historial_asistencias_usuario(session, username):
    """Historial de visitas y asistencias de un usuario."""
    query = f"""
        SELECT username, attendance_time, venue_name, event_name,
               attendance_status, access_type, stay_duration
        FROM {KEYSPACE}.user_attendances
        WHERE username = %s
    """
    return list(session.execute(query, (username,)))


def req7_actividad_por_categoria(
    session,
    category,
    fecha_inicio,
    fecha_fin,
):
    """Actividad de una categoría en un rango de fechas."""
    _validar_rango(fecha_inicio, fecha_fin)

    query = f"""
        SELECT category, event_date, event_name, venue_name,
               registered_attendees, available_spots, interactions_count
        FROM {KEYSPACE}.events_by_category
        WHERE category = %s
          AND event_date >= %s
          AND event_date <= %s
    """
    return list(session.execute(query, (category, fecha_inicio, fecha_fin)))


def req8_eventos_por_disponibilidad(session, availability, limit=None):
    """Eventos disponibles o llenos, ordenados por asistentes registrados."""
    availability = availability.strip().lower()
    if availability not in ("disponible", "lleno"):
        raise ValueError("availability debe ser 'disponible' o 'lleno'")

    query = f"""
        SELECT availability, registered_attendees, event_name, event_date,
               venue_name, available_spots
        FROM {KEYSPACE}.events_by_availability
        WHERE availability = %s
    """
    params = [availability]

    if limit is not None:
        if limit <= 0:
            raise ValueError("limit debe ser mayor que cero")
        query += f" LIMIT {int(limit)}"

    return list(session.execute(query, params))