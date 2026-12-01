import pydgraph  # pyright: ignore[reportMissingImports]

DGRAPH_SCHEMA = """

user_id: string @index(hash) .
username: string @index(hash) .
full_name: string .
created_at: datetime .

event_id: string @index(hash) .
event_name: string @index(trigram) .
category: string @index(hash) .
date: datetime @index(day) .
venue: string .
city: string .

topic_id: string @index(hash) .
topic_name: string @index(hash) .

organizer_id: string @index(hash) .
organizer_name: string @index(hash) .

# --- Predicados de Relaciones (Aristas) ---
FRIENDS_WITH: [uid] .
ATTENDED: [uid] @reverse .
INTERESTED_IN: [uid] @reverse .
RECOMMENDS: [uid] @reverse .
HAS_INTEREST: [uid] @reverse .
ORGANIZES: [uid] @reverse .
HAS_TOPIC: [uid] .

# --- Definición de Tipos de Nodo ---
type User {
    user_id
    username
    full_name
    created_at
    FRIENDS_WITH
    ATTENDED
    INTERESTED_IN
    RECOMMENDS
    HAS_INTEREST
}

type Event {
    event_id
    event_name
    category
    date
    venue
    city
    HAS_TOPIC
}

type Topic {
    topic_id
    topic_name
}

type Organizer {
    organizer_id
    organizer_name
    ORGANIZES
}
"""


def drop_all_data(client: pydgraph.DgraphClient):
    """Limpia toda la base de datos Dgraph (esquema y datos) antes de repoblar."""
    print("[Dgraph] Ejecutando drop_all...")
    client.alter(pydgraph.Operation(drop_all=True))
    print("[Dgraph] Base de datos limpiada correctamente.")


def apply_schema(client: pydgraph.DgraphClient):
    """Aplica el esquema, tipos e índices definidos en Dgraph."""
    print("[Dgraph] Aplicando esquema e índices...")
    client.alter(pydgraph.Operation(schema=DGRAPH_SCHEMA))
    print("[Dgraph] Esquema aplicado correctamente.")