from connect import get_dgraph_connection, close_connections
from dgraph.data_generator import generate_dgraph_csvs
from dgraph.loader import load_all_dgraph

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
    # 1. Se abre el CSV/JSON de data/Mongo/ (csv.DictReader o json.load).
    # 2. Se convierten los tipos (precio a float, cupos a int, fechas a datetime) y se arma un documento por evento.
    # 3. Los arreglos anidados de agenda y de boletaje se generan con Faker dentro de cada documento.
    # 4. Se mantiene consistencia entre cupos disponibles, asistentes registrados y capacidad de la sede.
    # 5. Se insertan las colecciones con insert_many(), como en el laboratorio de PyMongo.
    # 6. Se crean los índices pensados para las consultas del proyecto.
    # 7. Se valida con count_documents().
    pass
 
 
def populate_dgraph():
    generate_dgraph_csvs()
    client = get_dgraph_connection()
    load_all_dgraph(client, ask_confirmation=True)
 
 
if __name__ == "__main__":
    populate_cassandra()
 
    populate_mongodb()
 
    populate_dgraph()
 