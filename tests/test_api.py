"""Pruebas de la API HTTP con FastAPI TestClient.

Cubren: salud, estadísticas, autocompletado, cálculo de rutas, errores
(404 / 422) y que la página y los estáticos se sirvan bien.
"""

import pytest
from fastapi.testclient import TestClient

from servidor import app


@pytest.fixture(scope="module")
def cliente():
    with TestClient(app) as c:
        yield c


# ---------------------------------------------------------------------------
# Salud y estadísticas
# ---------------------------------------------------------------------------
def test_health(cliente):
    r = cliente.get("/health")
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["estado"] == "ok"
    assert cuerpo["aeropuertos"] == 6072
    assert cuerpo["rutas"] == 36707


def test_estadisticas(cliente):
    r = cliente.get("/api/estadisticas")
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["aeropuertos"] == 6072
    assert cuerpo["rutas"] == 36707
    assert cuerpo["aeropuertos_con_salidas"] == 3178


# ---------------------------------------------------------------------------
# Autocompletado
# ---------------------------------------------------------------------------
def test_busqueda_vacia_devuelve_lista_vacia(cliente):
    r = cliente.get("/api/aeropuertos")
    assert r.status_code == 200
    assert r.json() == []


def test_busqueda_prioriza_coincidencia_exacta(cliente):
    r = cliente.get("/api/aeropuertos", params={"q": "LIM", "limite": 5})
    assert r.status_code == 200
    assert r.json()[0]["iata"] == "LIM"


def test_busqueda_respeta_el_limite(cliente):
    r = cliente.get("/api/aeropuertos", params={"q": "a", "limite": 4})
    assert r.status_code == 200
    assert len(r.json()) <= 4


def test_busqueda_por_ciudad(cliente):
    r = cliente.get("/api/aeropuertos", params={"q": "lima", "limite": 10})
    assert r.status_code == 200
    assert any(a["ciudad"].lower() == "lima" for a in r.json())


def test_busqueda_rechaza_limite_cero(cliente):
    """Sin cota, limite=0 devolvería una lista vacía y limite=-5 un slicing raro."""
    r = cliente.get("/api/aeropuertos", params={"q": "a", "limite": 0})
    assert r.status_code == 422


def test_busqueda_rechaza_limite_negativo(cliente):
    r = cliente.get("/api/aeropuertos", params={"q": "a", "limite": -5})
    assert r.status_code == 422


def test_busqueda_rechaza_limite_desmedido(cliente):
    """Mas de 50 sugerencias no aportan nada y alientan pedidos abusivos."""
    r = cliente.get("/api/aeropuertos", params={"q": "a", "limite": 99999})
    assert r.status_code == 422


def test_busqueda_acepta_el_maximo_permitido(cliente):
    r = cliente.get("/api/aeropuertos", params={"q": "a", "limite": 50})
    assert r.status_code == 200
    assert len(r.json()) <= 50


# ---------------------------------------------------------------------------
# Cálculo de rutas
# ---------------------------------------------------------------------------
def test_ruta_lim_scl_normaliza_minusculas(cliente):
    r = cliente.get("/api/ruta", params={"origen": "lim", "destino": "scl"})
    assert r.status_code == 200
    datos = r.json()
    assert datos["origen"]["iata"] == "LIM"
    assert datos["destino"]["iata"] == "SCL"

    for res in datos["opciones"].values():
        assert res["encontrada"] is True
        assert res["camino"][0] == "LIM"
        assert res["camino"][-1] == "SCL"
        assert len(res["puntos"]) == len(res["camino"])
        assert res["tiempo_ms"] >= 0
        assert res["escalas"] == res["tramos"] - 1


def test_ruta_lim_bsb_devuelve_tres_opciones(cliente):
    r = cliente.get("/api/ruta", params={"origen": "LIM", "destino": "BSB"})
    assert r.status_code == 200
    opciones = r.json()["opciones"]

    assert set(opciones) == {"rapida", "barata", "menos_escalas"}
    assert [opciones[k]["criterio"] for k in ("rapida", "barata", "menos_escalas")] == [
        "tiempo",
        "costo",
        "escalas",
    ]


def test_opcion_rapida_es_la_de_menor_tiempo(cliente):
    opciones = cliente.get(
        "/api/ruta", params={"origen": "LIM", "destino": "BSB"}
    ).json()["opciones"]

    rapida = opciones["rapida"]["tiempo_total_min"]
    for otra in opciones.values():
        assert rapida <= otra["tiempo_total_min"] + 1e-6


def test_opcion_barata_es_la_de_menor_costo(cliente):
    opciones = cliente.get(
        "/api/ruta", params={"origen": "LIM", "destino": "BSB"}
    ).json()["opciones"]

    barata = opciones["barata"]["costo_total_usd"]
    for otra in opciones.values():
        assert barata <= otra["costo_total_usd"] + 1e-6


def test_opcion_menos_escalas_tiene_menos_tramos(cliente):
    opciones = cliente.get(
        "/api/ruta", params={"origen": "LIM", "destino": "BSB"}
    ).json()["opciones"]

    tramos = opciones["menos_escalas"]["tramos"]
    for otra in opciones.values():
        assert tramos <= otra["tramos"]


def test_itinerarios_salen_ordenados_por_hora_de_salida(cliente):
    """La lista se muestra como "todos los vuelos del día": va por hora.

    `recolectar` los ordena por duración, que sirve para elegir los destacados
    pero no para leerlos. Este test fija el orden de la respuesta pública.
    """
    itinerarios = cliente.get(
        "/api/ruta", params={"origen": "LIM", "destino": "BSB", "hora": "00:00"}
    ).json()["itinerarios"]

    assert len(itinerarios) > 1
    salidas = [i["salida_min"] for i in itinerarios]
    assert salidas == sorted(salidas)


def test_hora_filtra_las_salidas_anteriores(cliente):
    """Pedir una hora más tarde no puede devolver boletos que ya salieron."""
    temprano = cliente.get(
        "/api/ruta", params={"origen": "LIM", "destino": "BSB", "hora": "00:00"}
    ).json()["itinerarios"]
    tarde = cliente.get(
        "/api/ruta", params={"origen": "LIM", "destino": "BSB", "hora": "20:00"}
    ).json()["itinerarios"]

    assert all(i["salida_min"] >= 20 * 60 for i in tarde)
    assert len(tarde) <= len(temprano)


def test_ruta_origen_inexistente_da_404(cliente):
    r = cliente.get("/api/ruta", params={"origen": "ZZZ", "destino": "SCL"})
    assert r.status_code == 404
    assert "no existe" in r.json()["error"].lower()


def test_ruta_destino_inexistente_da_404(cliente):
    r = cliente.get("/api/ruta", params={"origen": "LIM", "destino": "ZZZ"})
    assert r.status_code == 404


def test_ruta_sin_parametros_da_422(cliente):
    assert cliente.get("/api/ruta").status_code == 422
    assert cliente.get("/api/ruta", params={"origen": "LIM"}).status_code == 422


# ---------------------------------------------------------------------------
# Página y estáticos
# ---------------------------------------------------------------------------
def test_pagina_principal_sirve_html(cliente):
    r = cliente.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert "Planificador de Vuelos" in r.text


def test_estaticos_se_sirven(cliente):
    for archivo in ("app.js", "styles.css"):
        assert cliente.get(f"/static/{archivo}").status_code == 200
    assert "renderizarComparacion" in cliente.get("/static/app.js").text


# ===========================================================================
# TIEMPO, COSTO Y VALIDACIÓN CON BELLMAN-FORD
# ===========================================================================
def test_ruta_devuelve_tiempo_y_costo(cliente):
    """Cada resultado debe traer duración y precio, no solo kilómetros."""
    r = cliente.get(
        "/api/ruta", params={"origen": "LIM", "destino": "BSB", "validar": True}
    )
    assert r.status_code == 200

    datos = r.json()
    for res in list(datos["opciones"].values()) + [datos["bellman_ford"]]:
        assert res["tiempo_total_min"] > 0
        assert res["costo_total_usd"] > 0


def test_ruta_devuelve_detalle_por_tramo(cliente):
    """Cada tramo debe traer aerolínea, equipo, tiempo y costo."""
    r = cliente.get("/api/ruta", params={"origen": "LIM", "destino": "BSB"})
    datos = r.json()

    tramos = datos["opciones"]["rapida"]["detalle_tramos"]
    assert len(tramos) == datos["opciones"]["rapida"]["tramos"]

    for tramo in tramos:
        assert tramo["aerolinea"]
        assert tramo["avion"]
        assert tramo["km"] > 0
        assert tramo["tiempo_min"] > 0
        assert tramo["costo_usd"] > 0


def test_ruta_incluye_comparacion_de_tres_algoritmos(cliente):
    """La respuesta debe traer la tabla comparativa completa."""
    r = cliente.get(
        "/api/ruta", params={"origen": "LIM", "destino": "BSB", "validar": True}
    )
    datos = r.json()

    comparacion = datos["comparacion"]
    assert len(comparacion) == 3
    assert [c["algoritmo"] for c in comparacion] == ["BFS", "Dijkstra", "Bellman-Ford"]
    assert [c["criterio"] for c in comparacion] == ["tramos", "tiempo", "tiempo"]

    for entrada in comparacion:
        assert "visitados" in entrada
        assert "tiempo_ms" in entrada
        assert entrada["tiempo_ms"] >= 0


def test_dijkstra_y_bellman_ford_coinciden_en_la_api(cliente):
    """Validación de punta a punta: la web también debe ver la coincidencia."""
    r = cliente.get(
        "/api/ruta", params={"origen": "LIM", "destino": "BSB", "validar": True}
    )
    datos = r.json()

    bf = datos["bellman_ford"]
    dijkstra_tiempo = next(
        fila for fila in datos["comparacion"] if fila["algoritmo"] == "Dijkstra"
    )

    assert bf["encontrada"] is True
    assert bf["camino"] == dijkstra_tiempo["camino"]
    assert bf["tiempo_total_min"] == pytest.approx(
        dijkstra_tiempo["tiempo_total_min"], abs=0.01
    )


def test_validar_agrega_referencia_de_distancia(cliente):
    """La ruta de menor distancia no es una opción: es referencia del panel."""
    datos = cliente.get(
        "/api/ruta", params={"origen": "LIM", "destino": "BSB", "validar": True}
    ).json()

    assert "referencia_distancia" in datos
    assert datos["referencia_distancia"]["distancia_total_km"] <= (
        datos["opciones"]["rapida"]["distancia_total_km"] + 1e-6
    )


def test_bellman_ford_reporta_pasadas(cliente):
    """Bellman-Ford debe informar cuántas pasadas necesitó."""
    r = cliente.get(
        "/api/ruta", params={"origen": "LIM", "destino": "BSB", "validar": True}
    )
    datos = r.json()

    assert datos["bellman_ford"]["pasadas"] >= 1


def test_ruta_por_defecto_no_corre_bellman_ford(cliente):
    """Sin ?validar, la respuesta NO debe incluir Bellman-Ford ni la comparación.

    Protege el camino rápido: Bellman-Ford es O(V·E) y no puede colarse en
    cada búsqueda del usuario.
    """
    r = cliente.get("/api/ruta", params={"origen": "LIM", "destino": "BSB"})
    assert r.status_code == 200

    datos = r.json()
    assert set(datos["opciones"]) == {"rapida", "barata", "menos_escalas"}
    assert "bellman_ford" not in datos
    assert "comparacion" not in datos
    assert "referencia_distancia" not in datos
