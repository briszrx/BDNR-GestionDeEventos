from datetime import datetime
from connect import (
    get_cassandra_session,
    get_mongo_connection,
    get_dgraph_connection,
    close_connections,
)
from dgraph.queries import (
    query_1_recommend_by_friends,
    query_2_coattendance_potential_friends,
    query_3_recommend_by_interests_and_friends,
    query_4_organizer_loyalty,
    query_5_similar_users_by_topics_and_category,
    query_6_inactive_friends_reactivation,
    query_7_key_opinion_leaders,
    query_8_user_event_interactions,
)

from mongo.queries import (
    crear_indices_mongo,
    obtener_execution_stats,
    req1_detalle_evento,
    req2_eventos_por_categoria,
    req3_eventos_por_organizador,
    req4_buscar_sedes,
    req4_cartelera_por_sede,
    req5_eventos_por_ciudad,
    req6_busqueda_libre,
    req7_itinerario_evento,
    req8_boletaje_evento,
)

import importlib.util
import os

_cassandra_queries_path = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "cassandra",
    "queries.py",
)
_cassandra_queries_spec = importlib.util.spec_from_file_location(
    "gestion_eventos_cassandra_queries",
    _cassandra_queries_path,
)
if _cassandra_queries_spec is None or _cassandra_queries_spec.loader is None:
    raise ImportError(
        f"No se pudieron cargar las consultas Cassandra: "
        f"{_cassandra_queries_path}"
    )

cassandra_queries = importlib.util.module_from_spec(_cassandra_queries_spec)
_cassandra_queries_spec.loader.exec_module(cassandra_queries)

def leer_opcion(mensaje):
    entrada = input(mensaje).strip()
    if not entrada:
        return None
    try:
        return int(entrada)
    except ValueError:
        return -1

def imprimir_resultados_mongo(resultados):
    if not resultados:
        print("\nNo se encontraron resultados.")
        return

    print(f"\nSe encontraron {len(resultados)} resultado(s):")
    for idx, doc in enumerate(resultados, start=1):
        print("=" * 50)
        print(f"Resultado #{idx}")
        for clave, valor in doc.items():
            if isinstance(valor, list):
                print(f"  {clave}:")
                for sub_item in valor:
                    print(f"    - {sub_item}")
            else:
                print(f"  {clave}: {valor}")
    print("=" * 50)


def imprimir_execution_stats(nombre_req, stats):
    print("\n" + "-" * 50)
    print(f"Execution Stats — {nombre_req}")
    print(f"  Etapas del plan:       {stats['etapas_plan']}")
    print(f"  Tiempo de ejecución:   {stats['tiempo_ms']} ms")
    print(f"  Llaves examinadas:     {stats['llaves_examinadas']}")
    print(f"  Documentos examinados: {stats['documentos_examinados']}")
    print(f"  Documentos devueltos:  {stats['documentos_devueltos']}")
    print("-" * 50)


def imprimir_resultados_cassandra(resultados):
    if not resultados:
        print("\nNo se encontraron resultados.")
        return

    print(f"\nSe encontraron {len(resultados)} resultado(s):")
    for indice, fila in enumerate(resultados, start=1):
        print(f"\nResultado #{indice}")
        for campo, valor in fila._asdict().items():
            print(f"  {campo}: {valor}")


def menu_cassandra(session):
    def leer_rango_fechas():
        fecha_inicio_texto = input("Fecha inicio (YYYY-MM-DD): ").strip()
        fecha_fin_texto = input("Fecha fin (YYYY-MM-DD): ").strip()

        fecha_inicio = datetime.strptime(fecha_inicio_texto, "%Y-%m-%d")
        fecha_fin = datetime.strptime(
            fecha_fin_texto + " 23:59:59",
            "%Y-%m-%d %H:%M:%S",
        )
        return fecha_inicio, fecha_fin

    while True:
        print("\n--- Bitácoras, historial y actividad temporal (Cassandra) ---")
        print("1. Últimas 15 interacciones de un usuario")
        print("2. Eventos de una sede en un rango de fechas")
        print("3. Historial de cambios de un evento (filtro opcional por tipo de cambio)")
        print("4. Interacciones de un usuario por rango de fechas y tipo de interacción")
        print("5. Visitas y asistencias de un usuario en una sede por rango de fechas")
        print("6. Historial de eventos a los que asistió un usuario")
        print("7. Actividad de una categoría de eventos en un rango de fechas")
        print("8. Eventos por disponibilidad (disponible / lleno)")
        print("9. Regresar al menú principal")

        option = leer_opcion("\nSelecciona una de las consultas: ")
        if option is None:
            continue

        try:
            if option == 1:
                username = input("Nombre de usuario: ").strip()
                resultados = cassandra_queries.req1_ultimas_interacciones(
                    session, username
                )
                imprimir_resultados_cassandra(resultados)

            elif option == 2:
                venue_name = input("Nombre de la sede: ").strip()
                fecha_inicio, fecha_fin = leer_rango_fechas()
                resultados = cassandra_queries.req2_eventos_por_sede(
                    session, venue_name, fecha_inicio, fecha_fin
                )
                imprimir_resultados_cassandra(resultados)

            elif option == 3:
                event_name = input("Nombre del evento: ").strip()
                change_type = input(
                    "Tipo de cambio (Enter para omitir): "
                ).strip()
                resultados = cassandra_queries.req3_cambios_de_evento(
                    session,
                    event_name,
                    change_type or None,
                )
                imprimir_resultados_cassandra(resultados)

            elif option == 4:
                username = input("Nombre de usuario: ").strip()
                fecha_inicio, fecha_fin = leer_rango_fechas()
                interaction_type = input(
                    "Tipo de interacción (Enter para omitir): "
                ).strip()
                resultados = cassandra_queries.req4_interacciones_por_rango(
                    session,
                    username,
                    fecha_inicio,
                    fecha_fin,
                    interaction_type or None,
                )
                imprimir_resultados_cassandra(resultados)

            elif option == 5:
                username = input("Nombre de usuario: ").strip()
                venue_name = input("Nombre de la sede: ").strip()
                fecha_inicio, fecha_fin = leer_rango_fechas()
                resultados = cassandra_queries.req5_visitas_usuario_en_sede(
                    session,
                    username,
                    venue_name,
                    fecha_inicio,
                    fecha_fin,
                )
                imprimir_resultados_cassandra(resultados)

            elif option == 6:
                username = input("Nombre de usuario: ").strip()
                resultados = (
                    cassandra_queries.req6_historial_asistencias_usuario(
                        session, username
                    )
                )
                imprimir_resultados_cassandra(resultados)

            elif option == 7:
                category = input("Categoría del evento: ").strip()
                fecha_inicio, fecha_fin = leer_rango_fechas()
                resultados = cassandra_queries.req7_actividad_por_categoria(
                    session,
                    category,
                    fecha_inicio,
                    fecha_fin,
                )
                imprimir_resultados_cassandra(resultados)

            elif option == 8:
                availability = input(
                    "Disponibilidad (disponible/lleno): "
                ).strip()
                resultados = (
                    cassandra_queries.req8_eventos_por_disponibilidad(
                        session, availability
                    )
                )
                imprimir_resultados_cassandra(resultados)

            elif option == 9:
                break

            else:
                print("Opción inválida. Elige un número del 1 al 9.")

        except ValueError as error:
            print(f"Entrada inválida: {error}")


def menu_mongo(db):
    crear_indices_mongo(db)

    while True:
        print("\n--- Catálogo de eventos, sedes y boletaje (MongoDB) ---")
        print("1. Detalles de un evento (nombre exacto o parcial)")
        print("2. Eventos por categoría (rango de fechas opcional)")
        print("3. Eventos de un organizador (filtro opcional por estado)")
        print("4. Cartelera de una sede (próximos eventos)")
        print("5. Próximos eventos en una ciudad")
        print("6. Búsqueda libre por palabras clave")
        print("7. Agenda de un evento")
        print("8. Opciones de boletaje de un evento")
        print("9. Ver diagnóstico de índices (executionStats)")
        print("10. Regresar al menú principal")

        try:
            option = leer_opcion("\nSelecciona una de las consultas: ")
            if option is None:
                continue
        except ValueError:
            print("Por favor, ingresa un número válido.")
            continue

        if option == 1:
            nombre = input("Nombre (o inicio del nombre) del evento (ej. Corona Capital, Rock en tu Idioma): ").strip()
            imprimir_resultados_mongo(req1_detalle_evento(db, nombre))

        elif option == 2:
            categoria = input("Categoría (ej. Concierto, Festival, Conferencia, Taller): ").strip()
            f_ini = input("Fecha inicio YYYY-MM-DD (ej. 2026-12-01, Enter para omitir): ").strip()
            f_fin = input("Fecha fin YYYY-MM-DD (ej. 2027-04-30, Enter para omitir): ").strip()
            dt_ini = datetime.strptime(f_ini, "%Y-%m-%d") if f_ini else None
            dt_fin = datetime.strptime(f_fin + " 23:59:59", "%Y-%m-%d %H:%M:%S") if f_fin else None
            imprimir_resultados_mongo(req2_eventos_por_categoria(db, categoria, dt_ini, dt_fin))

        elif option == 3:
            organizador = input("Nombre del organizador (ej. Ocesa, Live Nation México, Campus Party): ").strip()
            estado = input("Estado (ej. activo, finalizado, cancelado) [Enter para omitir]: ").strip()
            imprimir_resultados_mongo(req3_eventos_por_organizador(db, organizador, estado if estado else None))

        elif option == 4:
            nombre_sede = input("Nombre de la sede (ej. Auditorio Telmex, Auditorio Metropolitano): ").strip()
            sedes = req4_buscar_sedes(db, nombre_sede)
            if not sedes:
                print("No se encontró ninguna sede con ese nombre.")
            else:
                if len(sedes) > 1:
                    print("\nSe encontraron varias sedes con ese nombre:")
                    for i, s in enumerate(sedes):
                        print(f"  [{i}] {s['venue_name']} - {s['city']} ({s['address']})")
                    seleccion = int(input("Elige el número de la sede (ej. 0): ").strip())
                else:
                    seleccion = 0
                sede_elegida = sedes[seleccion]
                imprimir_resultados_mongo(
                    req4_cartelera_por_sede(db, sede_elegida["venue_name"], sede_elegida["_id"])
                )

        elif option == 5:
            ciudad = input("Ciudad (ej. Guadalajara, Ciudad de México, Monterrey): ").strip()
            f_ini = input("Fecha inicio YYYY-MM-DD (ej. 2026-12-01): ").strip()
            f_fin = input("Fecha fin YYYY-MM-DD (ej. 2027-03-30): ").strip()
            dt_ini = datetime.strptime(f_ini, "%Y-%m-%d")
            dt_fin = datetime.strptime(f_fin, "%Y-%m-%d")
            imprimir_resultados_mongo(req5_eventos_por_ciudad(db, ciudad, dt_ini, dt_fin))

        elif option == 6:
            palabras = input("Palabras clave (ej. rock alternativo festival): ").strip()
            imprimir_resultados_mongo(req6_busqueda_libre(db, palabras))

        elif option == 7:
            nombre = input("Nombre exacto del evento (ej. Rock en tu Idioma Sinfónico, Festival Tecate Pal Norte): ").strip()
            imprimir_resultados_mongo(req7_itinerario_evento(db, nombre))

        elif option == 8:
            nombre = input("Nombre exacto del evento (ej. Rock en tu Idioma Sinfónico, Festival Tecate Pal Norte): ").strip()
            imprimir_resultados_mongo(req8_boletaje_evento(db, nombre))

        elif option == 9:
            pipelines_demo = [
                ("Req 1 (Índice: name)", [{"$match": {"name": {"$regex": "^Corona", "$options": "i"}}}]),
                ("Req 2 (Índice: category + date)", [{"$match": {"category": "Festival", "date": {"$gte": datetime(2026, 1, 1)}}}]),
                ("Req 3 (Índice: organizer_name + status)", [{"$match": {"organizer_name": "Ocesa", "status": "finalizado"}}]),
                ("Req 4 (Índice: venue_name + date)", [{"$match": {"venue_name": "Auditorio Telmex", "date": {"$gte": datetime(2026, 1, 1)}}}]),
                ("Req 5 (Índice: city + date)", [{"$match": {"city": "Guadalajara", "date": {"$gte": datetime(2026, 1, 1)}}}]),
                ("Req 6 (Índice de texto: $text)", [{"$match": {"$text": {"$search": "rock alternativo festival"}}}]),
            ]
            for titulo, pipe in pipelines_demo:
                imprimir_execution_stats(titulo, obtener_execution_stats(db, pipe))

        elif option == 10:
            break
        else:
            print("No se puede eso. Intenta otra vez.")
            
def menu_dgraph(client):
    while True:
        print("\n--- Red social, intereses y recomendaciones (Dgraph) ---")
        print("1. Recomendar eventos de una categoría (según amigos de 1er y 2do grado)")
        print("2. Sugerir nuevos amigos (usuarios con 2+ eventos pasados en común)")
        print("3. Recomendar eventos por gustos propios (temas de interés + actividad de amigos)")
        print("4. Analizar fidelización de un organizador (asistentes recurrentes a 3+ eventos)")
        print("5. Encontrar usuarios con gustos similares (temas y categorías en común)")
        print("6. Reactivar amigos inactivos (sin actividad en 3 meses -> sugerir eventos futuros)")
        print("7. Identificar líderes de opinión (usuarios que influyen a 2+ amigos tras recomendar)")
        print("8. Ver relación usuario-evento (interacción directa y actividad de sus amigos)")
        print("9. Regresar al menú principal")

        try:
            option = leer_opcion("\nSelecciona una de las consultas: ")
            if option is None:
                continue
        except ValueError:
            print("Por favor, ingresa un número válido.")
            continue

        if option == 1:
            query_1_recommend_by_friends(client)
        elif option == 2:
            query_2_coattendance_potential_friends(client)
        elif option == 3:
            query_3_recommend_by_interests_and_friends(client)
        elif option == 4:
            query_4_organizer_loyalty(client)
        elif option == 5:
            query_5_similar_users_by_topics_and_category(client)
        elif option == 6:
            query_6_inactive_friends_reactivation(client)
        elif option == 7:
            query_7_key_opinion_leaders(client)
        elif option == 8:
            query_8_user_event_interactions(client)
        elif option == 9:
            break
        else:
            print("Opción inválida. Elige un número del 1 al 9.")


def main():
    print("Conectando\n")
    cassandra_session = get_cassandra_session()
    mongo_db = get_mongo_connection()
    dgraph_client = get_dgraph_connection()

    while True:
        print("\n--- Gestión de Eventos — Selecciona el tipo de búsqueda ---")
        print("1. Bitácoras, historial y actividad temporal (Cassandra)")
        print("2. Catálogo de eventos, sedes y boletos (MongoDB)")
        print("3. Red social, intereses y recomendaciones (Dgraph)")
        print("4. Salir")

        main_option = leer_opcion("\nSelecciona una base de datos: ")
        if main_option is None:
            continue

        if main_option == 1:
            menu_cassandra(cassandra_session)
        elif main_option == 2:
            menu_mongo(mongo_db)
        elif main_option == 3:
            menu_dgraph(dgraph_client)
        elif main_option == 4:
            print("Saliendo de Gestión de Eventos")
            close_connections()
            break
        else:
            print("No se puede eso. Intenta otra vez.")


if __name__ == "__main__":
    main()