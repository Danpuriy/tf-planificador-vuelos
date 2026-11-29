"""
servidor.py -- La web del proyecto (backend con FastAPI).

===========================================================================
MAPA DE ESTE ARCHIVO
===========================================================================
Este archivo es el "puente" entre los algoritmos y el navegador.

  1) CARGA DE DATOS: al arrancar, carga el grafo UNA sola vez (tarda ~0.3 s).
  2) ENDPOINTS (las "URLs" que usa la web):
        GET /                     -> devuelve la página (index.html)
        GET /health               -> chequeo de salud (lo usa Render)
        GET /api/estadisticas     -> números del grafo
        GET /api/aeropuertos?q=   -> autocompletado de aeropuertos
        GET /api/ruta?origen=&destino= -> tres opciones: tiempo, costo y escalas
  3) ARRANQUE LOCAL: al final del archivo.

¿QUÉ ES UN ENDPOINT?
    Es una URL que el navegador puede llamar y que devuelve datos (normalmente
    JSON). Por ejemplo, la web pedirá /api/ruta?origen=LIM&destino=SCL y el
    servidor responderá con la ruta y sus números.

Curso : 1ACC0184 - Complejidad Algorítmica (UPC, 2026-20)
===========================================================================
"""

from __future__ import annotations

import time
from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from algoritmos import ResultadoRuta
from cargador_datos import cargar_grafo
from horarios import hora_a_minutos
from itinerarios import destacados, recolectar


# ===========================================================================
# RUTAS DE ARCHIVOS
# ===========================================================================
DIR_APP = Path(__file__).resolve().parent
DIR_ESTATICOS = DIR_APP / "static"

# Cuántos boletos se mandan a la web en la lista completa.
MAX_ITINERARIOS = 20


# ===========================================================================
# 1) CARGA DE DATOS (una sola vez, al arrancar)
# ===========================================================================
# Esto se ejecuta cuando el servidor inicia. Dejamos el grafo y la info
# de aeropuertos en dos variables globales para reutilizarlos en cada consulta.
# Así NO volvemos a leer los .dat en cada búsqueda.
print("[servidor] Cargando dataset de OpenFlights...")
GRAFO, INFO = cargar_grafo()
print("[servidor] Dataset listo. Servidor preparado.")


# ===========================================================================
# 2) APLICACIÓN FastAPI
# ===========================================================================
app = FastAPI(
    title="Planificador de Vuelos",
    description="Rutas óptimas con BFS, Dijkstra y Bellman-Ford sobre la red aérea mundial.",
    version="1.0.0",
)

# CORS: permite que la página haga peticiones al servidor sin bloqueos
# (útil si algún día el frontend se sirve desde otro dominio).
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Servir los archivos del frontend (HTML, CSS, JS) desde /static
app.mount("/static", StaticFiles(directory=DIR_ESTATICOS), name="static")


# ===========================================================================
# ENDPOINT: página principal
# ===========================================================================
@app.get("/")
def pagina_principal() -> FileResponse:
    """Devuelve la página principal (index.html) cuando alguien entra a la raíz."""
    return FileResponse(DIR_ESTATICOS / "index.html")


# ===========================================================================
# ENDPOINT: salud (para Render y para saber que está vivo)
# ===========================================================================
@app.get("/health")
def salud() -> dict:
    """Respuesta rápida de que el servidor está funcionando."""
    return {
        "estado": "ok",
        "aeropuertos": GRAFO.num_nodos,
        "rutas": GRAFO.num_aristas,
    }


# ===========================================================================
# ENDPOINT: estadísticas del grafo
# ===========================================================================
@app.get("/api/estadisticas")
def estadisticas() -> dict:
    """Números generales del grafo, para mostrar o citar en el informe."""
    con_salidas = sum(1 for iata in INFO if GRAFO.grado_salida(iata) > 0)
    return {
        "aeropuertos": GRAFO.num_nodos,
        "rutas": GRAFO.num_aristas,
        "aeropuertos_con_salidas": con_salidas,
    }


# ===========================================================================
# Utilidades internas
# ===========================================================================
def _info_publica(iata: str) -> dict:
    """Devuelve la información de un aeropuerto lista para JSON."""
    aeropuerto = INFO.get(iata)
    if aeropuerto is None:
        return {"iata": iata}
    return {
        "iata": aeropuerto.iata,
        "nombre": aeropuerto.nombre,
        "ciudad": aeropuerto.ciudad,
        "pais": aeropuerto.pais,
        "lat": aeropuerto.lat,
        "lon": aeropuerto.lon,
    }


def _resultado_publico(resultado: ResultadoRuta, tiempo_ms: float) -> dict:
    """Convierte un ResultadoRuta a JSON, agregando tiempo y coordenadas.

    Las coordenadas (lat/lon) de cada aeropuerto del camino son lo que usa
    el mapa para dibujar la ruta. Por eso las incluimos acá.

    `detalle_tramos` ya viene armado desde algoritmos.py: un dict por vuelo
    con aerolínea, equipo, kilómetros, minutos y costo.
    """
    datos = resultado.a_diccionario()
    datos["tiempo_ms"] = round(tiempo_ms, 3)
    # Puntos con coordenadas, para dibujar la línea en el mapa.
    datos["puntos"] = [_info_publica(iata) for iata in resultado.camino]
    return datos


def _opcion_publica(
    itinerario,
    tiempo_ms: float | None = None,
    criterio: str | None = None,
) -> dict:
    """Convierte un Itinerario a JSON con lo que necesita la web.

    Agrega las coordenadas de cada aeropuerto (para el mapa), el algoritmo que
    propuso ese camino y, si corresponde, el criterio con el que se destacó.
    """
    if itinerario is None:
        return {
            "encontrada": False,
            "camino": [],
            "tramos": 0,
            "escalas": 0,
            "detalle_tramos": [],
            "puntos": [],
        }

    datos = itinerario.a_diccionario()
    datos["encontrada"] = True
    datos["algoritmo"] = itinerario.algoritmo
    datos["puntos"] = [_info_publica(iata) for iata in itinerario.camino]

    if tiempo_ms is not None:
        datos["tiempo_ms"] = round(tiempo_ms, 3)
    if criterio is not None:
        datos["criterio"] = criterio

    return datos


def _entrada_comparacion(
    resultado: ResultadoRuta, tiempo_ms: float, criterio: str
) -> dict:
    """Versión liviana de un resultado, solo para la tabla de comparación.

    La comparación no necesita coordenadas ni el detalle de cada tramo:
    alcanza con qué algoritmo, qué ruta, cuánto midió y cuánto tardó.

    `criterio` dice qué minimiza esa corrida ("tramos", "tiempo", "costo").
    """
    return {
        "algoritmo": resultado.algoritmo,
        "criterio": criterio,
        "encontrada": resultado.encontrada,
        "camino": resultado.camino,
        "distancia_total_km": round(resultado.distancia_total_km, 2),
        "tiempo_total_min": round(resultado.tiempo_total_min, 0),
        "costo_total_usd": round(resultado.costo_total_usd, 2),
        "visitados": resultado.visitados,
        "pasadas": resultado.pasadas,
        "tiempo_ms": round(tiempo_ms, 3),
    }


# ===========================================================================
# ENDPOINT: autocompletado de aeropuertos
# ===========================================================================
@app.get("/api/aeropuertos")
def buscar_aeropuertos(
    q: str = "",
    limite: int = Query(12, ge=1, le=50, description="Máximo de sugerencias (1-50)."),
) -> list[dict]:
    """Busca aeropuertos por código IATA, ciudad, nombre o país.

    PSEUDOCÓDIGO:
        1. Si la consulta está vacía -> devolver lista vacía.
        2. Normalizar a mayúsculas.
        3. Recorrer todos los aeropuertos y quedarse con los que contienen el texto.
        4. Ordenar: primero coincidencia exacta de IATA, luego las demás.
        5. Devolver como máximo 'limite' resultados.

    COMPLEJIDAD: O(A) donde A = cantidad de aeropuertos (una pasada).
    """
    texto = q.strip().upper()
    if not texto:
        return []

    encontrados: list[tuple[int, dict]] = []
    for iata, aeropuerto in INFO.items():
        if (
            texto in iata
            or texto in aeropuerto.ciudad.upper()
            or texto in aeropuerto.nombre.upper()
            or texto in aeropuerto.pais.upper()
        ):
            # Prioridad: 0 = IATA exacto, 1 = IATA que empieza con el texto, 2 = resto.
            if iata == texto:
                prioridad = 0
            elif iata.startswith(texto):
                prioridad = 1
            else:
                prioridad = 2

            encontrados.append(
                (
                    prioridad,
                    {
                        "iata": iata,
                        "nombre": aeropuerto.nombre,
                        "ciudad": aeropuerto.ciudad,
                        "pais": aeropuerto.pais,
                    },
                )
            )

    # Ordenar por prioridad y, dentro de cada prioridad, por código IATA.
    encontrados.sort(key=lambda par: (par[0], par[1]["iata"]))
    return [datos for _, datos in encontrados[:limite]]


# ===========================================================================
# ENDPOINT: calcular las tres opciones de una ruta
# ===========================================================================
@app.get("/api/ruta")
def calcular_ruta(
    origen: str,
    destino: str,
    validar: bool = False,
    hora: str = "08:00",
):
    """Calcula las tres opciones que ofrece la app, como una aerolínea real.

    OPCIONES:
        rapida         -> Dijkstra con peso = tiempo (escalas incluidas).
        barata         -> Dijkstra con peso = costo.
        menos_escalas  -> BFS (menor cantidad de tramos).

    PARÁMETRO `validar`:
        False (por defecto) -> las tres opciones. Camino rápido.
        True                -> agrega Bellman-Ford-tiempo (que debe coincidir
                               con Dijkstra-tiempo), la tabla de comparación y
                               la ruta de menor distancia como referencia.

    PARÁMETRO `hora`:
        Hora de salida pedida, en formato "HH:MM". Los boletos se arman con esa
        hora como piso: nada despega antes. Por defecto 08:00.

    ¿POR QUÉ BELLMAN-FORD ES OPCIONAL?
        Es O(V·E): medido, el endpoint tarda unos pocos ms sin validar y
        ~10 veces más con validar. Solo corre cuando el panel lo pide.

    COMPLEJIDAD:
        BFS O(V+E) · Dijkstra O((V+E) log V) dos veces · Bellman-Ford O(V·E)
        solo si `validar` es True.
    """
    o = origen.strip().upper()
    d = destino.strip().upper()

    # Validar que existan.
    if not GRAFO.tiene_nodo(o):
        return JSONResponse(
            status_code=404,
            content={"error": f"El aeropuerto de origen '{o}' no existe."},
        )
    if not GRAFO.tiene_nodo(d):
        return JSONResponse(
            status_code=404,
            content={"error": f"El aeropuerto de destino '{d}' no existe."},
        )

    hora_min = hora_a_minutos(hora)

    # Los cuatro caminos candidatos. Todavía no tienen horarios: son la
    # estructura que eligen los algoritmos sobre el grafo de aeropuertos.
    inicio = time.perf_counter()
    resultado_rapida = GRAFO.dijkstra_min_tiempo(o, d)
    tiempo_rapida = (time.perf_counter() - inicio) * 1000

    inicio = time.perf_counter()
    resultado_barata = GRAFO.dijkstra_min_costo(o, d)
    tiempo_barata = (time.perf_counter() - inicio) * 1000

    inicio = time.perf_counter()
    resultado_escalas = GRAFO.bfs_min_escalas(o, d)
    tiempo_escalas = (time.perf_counter() - inicio) * 1000

    # La ruta de menor distancia no es una opción para el pasajero, pero sí un
    # cuarto camino candidato: a veces un camino más largo en km gana porque
    # tiene mejores horarios de conexión.
    inicio = time.perf_counter()
    resultado_distancia = GRAFO.dijkstra_min_distancia(o, d)
    tiempo_distancia = (time.perf_counter() - inicio) * 1000

    # Convertir esos caminos en boletos concretos (con hora y precio).
    inicio = time.perf_counter()
    itinerarios = recolectar(
        [resultado_rapida, resultado_barata, resultado_escalas, resultado_distancia],
        hora_min,
    )
    tiempo_itinerarios = (time.perf_counter() - inicio) * 1000

    elegidos = destacados(itinerarios)

    # La lista publica va por hora de salida: es lo que espera quien lee
    # "todos los vuelos del dia". `recolectar` los ordena por duracion, que es
    # lo util para elegir los destacados, no para mostrarlos.
    por_hora = sorted(itinerarios, key=lambda i: (i.salida_min, i.tiempo_total_min))

    respuesta = {
        "origen": _info_publica(o),
        "destino": _info_publica(d),
        "hora_salida": hora,
        "tiempo_itinerarios_ms": round(tiempo_itinerarios, 3),
        "opciones": {
            "rapida": _opcion_publica(elegidos["rapida"], tiempo_rapida, "tiempo"),
            "barata": _opcion_publica(elegidos["barata"], tiempo_barata, "costo"),
            "menos_escalas": _opcion_publica(
                elegidos["menos_escalas"], tiempo_escalas, "escalas"
            ),
        },
        "itinerarios": [_opcion_publica(i) for i in por_hora[:MAX_ITINERARIOS]],
    }

    # Validación opcional: Bellman-Ford-tiempo debe coincidir con Dijkstra-tiempo.
    if validar:
        inicio = time.perf_counter()
        resultado_bellman = GRAFO.bellman_ford_min_tiempo(o, d)
        tiempo_bellman = (time.perf_counter() - inicio) * 1000

        respuesta["bellman_ford"] = _resultado_publico(
            resultado_bellman, tiempo_bellman
        )
        respuesta["referencia_distancia"] = _resultado_publico(
            resultado_distancia, tiempo_distancia
        )
        respuesta["comparacion"] = [
            _entrada_comparacion(resultado_escalas, tiempo_escalas, "tramos"),
            _entrada_comparacion(resultado_rapida, tiempo_rapida, "tiempo"),
            _entrada_comparacion(resultado_bellman, tiempo_bellman, "tiempo"),
        ]

    return respuesta


# ===========================================================================
# 3) ARRANQUE LOCAL
# ===========================================================================
# Se ejecuta con:  python servidor.py
# o con:           uvicorn servidor:app --reload
if __name__ == "__main__":
    import uvicorn

    # host 127.0.0.1 = solo tu máquina. En Render se usa 0.0.0.0 (ver Dockerfile).
    uvicorn.run("servidor:app", host="127.0.0.1", port=8000, reload=True)
