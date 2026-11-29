"""
Pruebas de la malla horaria y de la conversion camino -> boletos.

Lo que se comprueba:
  - La malla es determinista: la misma ruta siempre da las mismas salidas.
  - Las salidas caen dentro de la ventana del dia y estan ordenadas.
  - La duracion de un vuelo es la misma que la del tramo en algoritmos.py.
  - Las conexiones respetan el minimo y el maximo.
  - Los totales de un itinerario cierran (tiempo, costo, km).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

from algoritmos import tiempo_tramo_min  # noqa: E402
from horarios import (  # noqa: E402
    CONEXION_MINIMA_MIN,
    MAX_SALIDAS_POR_RUTA,
    PRIMERA_SALIDA_MIN,
    ULTIMA_SALIDA_MIN,
    hora_a_minutos,
    minutos_a_hora,
    vuelos_de_ruta,
)
from itinerarios import (  # noqa: E402
    destacados,
    itinerarios_de_camino,
    mejor_por,
    recolectar,
)


# ---------------------------------------------------------------------------
# horarios.py
# ---------------------------------------------------------------------------
def test_malla_es_determinista():
    primera = vuelos_de_ruta("LATAM", "LIM", "GRU", 3500.0)
    segunda = vuelos_de_ruta("LATAM", "LIM", "GRU", 3500.0)

    assert primera == segunda


def test_malla_respeta_ventana_y_orden():
    for origen, destino in [("LIM", "GRU"), ("GRU", "BSB"), ("MAD", "LHR")]:
        vuelos = vuelos_de_ruta("Aerolinea", origen, destino, 1200.0)

        assert 1 <= len(vuelos) <= MAX_SALIDAS_POR_RUTA
        assert vuelos == sorted(vuelos, key=lambda v: v.salida_min)
        assert all(PRIMERA_SALIDA_MIN <= v.salida_min <= ULTIMA_SALIDA_MIN for v in vuelos)


def test_duracion_coincide_con_el_tramo():
    km = 2800.0
    vuelos = vuelos_de_ruta("Aerolinea", "LIM", "BOG", km)

    assert all(abs(v.duracion_min - tiempo_tramo_min(km)) < 1e-9 for v in vuelos)


def test_rutas_distintas_no_comparten_siempre_la_malla():
    a = vuelos_de_ruta("Aerolinea", "LIM", "GRU", 3500.0)
    b = vuelos_de_ruta("Aerolinea", "LIM", "BOG", 1900.0)

    assert [v.salida_min for v in a] != [v.salida_min for v in b]


def test_conversion_de_horas():
    assert hora_a_minutos("08:30") == 510
    assert hora_a_minutos("00:00") == 0
    assert hora_a_minutos("basura") == 480
    assert hora_a_minutos("99:99") == 480
    assert minutos_a_hora(510) == "08:30"
    assert minutos_a_hora(510 + 24 * 60) == "08:30"


# ---------------------------------------------------------------------------
# itinerarios.py
# ---------------------------------------------------------------------------
TRAMO_LIM_GRU = {"de": "LIM", "a": "GRU", "km": 3500.0, "aerolinea": "LATAM", "avion": "320"}
TRAMO_GRU_BSB = {"de": "GRU", "a": "BSB", "km": 870.0, "aerolinea": "GOL", "avion": "738"}


def test_un_tramo_genera_al_menos_un_boleto():
    itinerarios = itinerarios_de_camino([TRAMO_LIM_GRU], 0)

    assert itinerarios
    assert all(i.cantidad_tramos == 1 for i in itinerarios)
    assert all(i.escalas == 0 for i in itinerarios)


def test_dos_tramos_respetan_la_conexion_minima():
    itinerarios = itinerarios_de_camino([TRAMO_LIM_GRU, TRAMO_GRU_BSB], 0)

    assert itinerarios
    for itinerario in itinerarios:
        assert itinerario.cantidad_tramos == 2
        assert itinerario.escalas == 1
        assert itinerario.tramos[1].espera_min >= CONEXION_MINIMA_MIN


def test_los_totales_del_itinerario_cierran():
    for itinerario in itinerarios_de_camino([TRAMO_LIM_GRU, TRAMO_GRU_BSB], 0):
        assert abs(
            itinerario.tiempo_total_min
            - (itinerario.llegada_min - itinerario.salida_min)
        ) < 1e-9
        assert abs(
            itinerario.costo_total_usd - sum(t.precio_usd for t in itinerario.tramos)
        ) < 1e-9
        assert abs(
            itinerario.distancia_total_km - sum(t.km for t in itinerario.tramos)
        ) < 1e-9


def test_el_primer_vuelo_no_sale_antes_de_la_hora_pedida():
    hora = 18 * 60
    for itinerario in itinerarios_de_camino([TRAMO_LIM_GRU], hora):
        assert itinerario.salida_min >= hora


def test_hay_varios_boletos_para_el_mismo_camino():
    itinerarios = itinerarios_de_camino([TRAMO_LIM_GRU, TRAMO_GRU_BSB], 0)

    assert len(itinerarios) >= 2
    assert len({i.salida_min for i in itinerarios}) >= 2


def test_recolectar_deduplica_por_camino_y_horario():
    class FalsoResultado:
        encontrada = True
        detalle_tramos = [TRAMO_LIM_GRU]

    uno = recolectar([FalsoResultado()], 0)
    dos = recolectar([FalsoResultado(), FalsoResultado()], 0)

    assert len(uno) == len(dos)


def test_destacados_elige_el_mejor_por_criterio():
    itinerarios = itinerarios_de_camino([TRAMO_LIM_GRU, TRAMO_GRU_BSB], 0)
    elegidos = destacados(itinerarios)

    assert elegidos["rapida"].tiempo_total_min == min(i.tiempo_total_min for i in itinerarios)
    assert elegidos["barata"].costo_total_usd == min(i.costo_total_usd for i in itinerarios)
    assert elegidos["menos_escalas"].escalas == min(i.escalas for i in itinerarios)


def test_mejor_por_sin_itinerarios_devuelve_none():
    assert mejor_por([], "tiempo") is None
