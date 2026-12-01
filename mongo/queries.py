from datetime import datetime
from bson.objectid import ObjectId


def crear_indices_mongo(db):
    """Crea los 6 índices definidos en el documento Avance Intermedio sobre 'events'."""
    events = db["events"]

    # Índice 1: Búsqueda por nombre (Req 1, 7, 8)
    events.create_index([("name", 1)])

    # Índice 2: Compuesto categoría + fecha (Req 2)
    events.create_index([("category", 1), ("date", 1)])

    # Índice 3: Compuesto organizador + estado (Req 3)
    events.create_index([("organizer_name", 1), ("status", 1)])

    # Índice 4: Compuesto sede + fecha (Req 4)
    events.create_index([("venue_name", 1), ("date", 1)])

    # Índice 5: Compuesto ciudad + fecha (Req 5)
    events.create_index([("city", 1), ("date", 1)])

    # Índice 6: Índice de texto para búsqueda libre (Req 6)
    events.create_index([
        ("name", "text"),
        ("description", "text"),
        ("category", "text")
    ])


# REQUERIMIENTO 1: Detalles generales de un evento por nombre exacto o parcial

def req1_detalle_evento(db, nombre_evento):
    pipeline = [
        {
            "$match": {
                "name": {"$regex": f"^{nombre_evento}", "$options": "i"}
            }
        },
        {
            "$project": {
                "_id": 0,
                "name": 1,
                "description": 1,
                "date": 1,
                "category": 1,
                "organizer_name": 1,
                "venue_name": 1,
                "price": 1,
                "available_spots": 1,
                "status": 1
            }
        }
    ]
    return list(db["events"].aggregate(pipeline))



# REQUERIMIENTO 2: Eventos por categoría con rango de fechas opcional

def req2_eventos_por_categoria(db, categoria, fecha_inicio=None, fecha_fin=None):
    filtro_match = {"category": categoria}

    if fecha_inicio is not None or fecha_fin is not None:
        filtro_match["date"] = {}
        if fecha_inicio is not None:
            filtro_match["date"]["$gte"] = fecha_inicio
        if fecha_fin is not None:
            filtro_match["date"]["$lte"] = fecha_fin

    pipeline = [
        {
            "$match": filtro_match
        },
        {
            "$project": {
                "_id": 0,
                "name": 1,
                "category": 1,
                "date": 1,
                "venue_name": 1,
                "organizer_name": 1,
                "price": 1
            }
        }
    ]
    return list(db["events"].aggregate(pipeline))



# REQUERIMIENTO 3: Eventos por organizador con filtro opcional de estado

def req3_eventos_por_organizador(db, organizador, estado=None):
    filtro_match = {"organizer_name": organizador}

    if estado:
        filtro_match["status"] = estado

    pipeline = [
        {
            "$match": filtro_match
        },
        {
            "$project": {
                "_id": 0,
                "name": 1,
                "date": 1,
                "category": 1,
                "venue_name": 1,
                "status": 1,
                "registered_attendees": 1
            }
        }
    ]
    return list(db["events"].aggregate(pipeline))



# REQUERIMIENTO 4: Cartelera de próximos eventos en una sede específica

def req4_buscar_sedes(db, nombre_sede):
    """Paso 1: Busca en la colección 'venue' para obtener _id y desambiguar sedes."""
    cursor = db["venue"].find(
        {"venue_name": nombre_sede},
        {"_id": 1, "venue_name": 1, "city": 1, "address": 1}
    )
    return list(cursor)


def req4_cartelera_por_sede(db, nombre_sede, venue_id, fecha_actual=None):
    """Paso 2: Ejecuta la agregación en 'events' con venue_name, venue_id y date >= fecha_actual."""
    if fecha_actual is None:
        fecha_actual = datetime.now()

    if isinstance(venue_id, str):
        venue_id = ObjectId(venue_id)

    pipeline = [
        {
            "$match": {
                "venue_name": nombre_sede,
                "venue_id": venue_id,
                "date": {"$gte": fecha_actual}
            }
        },
        {
            "$sort": {"date": 1}
        },
        {
            "$project": {
                "_id": 0,
                "name": 1,
                "date": 1,
                "category": 1,
                "organizer_name": 1,
                "status": 1,
                "available_spots": 1
            }
        }
    ]
    return list(db["events"].aggregate(pipeline))



# REQUERIMIENTO 5: Próximos eventos en una ciudad dentro de un periodo futuro

def req5_eventos_por_ciudad(db, ciudad, fecha_inicio, fecha_fin):
    ahora = datetime.now()
    if fecha_inicio < ahora:
        fecha_inicio = ahora

    pipeline = [
        {
            "$match": {
                "city": ciudad,
                "date": {
                    "$gte": fecha_inicio,
                    "$lt": fecha_fin
                }
            }
        },
        {
            "$sort": {"date": 1}
        },
        {
            "$project": {
                "_id": 0,
                "name": 1,
                "date": 1,
                "category": 1,
                "venue_name": 1,
                "city": 1,
                "price": 1,
                "status": 1
            }
        }
    ]
    return list(db["events"].aggregate(pipeline))



# REQUERIMIENTO 6: Búsqueda libre por palabras clave con índice de texto

def req6_busqueda_libre(db, palabras_clave):
    pipeline = [
        {
            "$match": {
                "$text": {"$search": palabras_clave}
            }
        },
        {
            "$addFields": {
                "score": {"$meta": "textScore"}
            }
        },
        {
            "$sort": {
                "score": -1
            }
        },
        {
            "$project": {
                "_id": 0,
                "name": 1,
                "description_snippet": {
                    "$substrCP": [{"$ifNull": ["$description", ""]}, 0, 120]
                },
                "category": 1,
                "date": 1,
                "venue_name": 1
            }
        }
    ]
    return list(db["events"].aggregate(pipeline))



# REQUERIMIENTO 7: Itinerario o agenda detallada (schedule) de un evento

def req7_itinerario_evento(db, nombre_evento):
    pipeline = [
        {
            "$match": {
                "name": nombre_evento
            }
        },
        {
            "$project": {
                "_id": 0,
                "name": 1,
                "schedule": {
                    "start_time": 1,
                    "end_time": 1,
                    "activity_name": 1,
                    "performer_or_speaker": 1
                }
            }
        }
    ]
    return list(db["events"].aggregate(pipeline))



# REQUERIMIENTO 8: Opciones de boletaje (ticket_tiers) de un evento

def req8_boletaje_evento(db, nombre_evento):
    pipeline = [
        {
            "$match": {
                "name": nombre_evento
            }
        },
        {
            "$project": {
                "_id": 0,
                "name": 1,
                "ticket_tiers": {
                    "tier_name": 1,
                    "price": 1,
                    "capacity": 1,
                    "available_spots": 1
                }
            }
        }
    ]
    return list(db["events"].aggregate(pipeline))

def obtener_execution_stats(db, pipeline):
    """Obtiene métricas de ejecución (IXSCAN, documentos y llaves examinadas) para un pipeline."""
    explain_res = db.command(
        "explain",
        {"aggregate": "events", "pipeline": pipeline, "cursor": {}},
        verbosity="executionStats"
    )

    stats = explain_res.get("executionStats")
    if not stats and "stages" in explain_res:
        cursor_stage = explain_res["stages"][0].get("$cursor", {})
        stats = cursor_stage.get("executionStats", {})

    def buscar_etapas(plan):
        etapas = []
        if not isinstance(plan, dict):
            return etapas
        if "stage" in plan:
            etapas.append(plan["stage"])
        if "inputStage" in plan:
            etapas.extend(buscar_etapas(plan["inputStage"]))
        for sub in plan.get("inputStages", []):
            etapas.extend(buscar_etapas(sub))
        return etapas

    etapas = buscar_etapas(stats.get("executionStages", {}))
    return {
        "etapas_plan": " -> ".join(etapas) if etapas else "N/A",
        "tiempo_ms": stats.get("executionTimeMillis", 0),
        "llaves_examinadas": stats.get("totalKeysExamined", 0),
        "documentos_examinados": stats.get("totalDocsExamined", 0),
        "documentos_devueltos": stats.get("nReturned", 0),
    }