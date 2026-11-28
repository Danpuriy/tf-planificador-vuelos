"""
itinerarios.py -- Convierte un camino de aeropuertos en boletos concretos.

===========================================================================
MAPA DE ESTE ARCHIVO
===========================================================================
Dijkstra y BFS devuelven un CAMINO: "LIM -> GRU -> BSB". Eso no es un boleto.
Un boleto dice: sale a las 09:15, llega a las 17:21, esperas 1h 40m en GRU,
cuesta USD 470.

La diferencia importa porque un mismo camino tiene varias combinaciones de
horarios. Si cada tramo tiene 1 a 3 salidas diarias, un camino de 2 tramos
genera hasta 9 itinerarios distintos, cada uno con su duracion y su precio.
De ahi salen los "muchos boletos" de una aerolinea real.

QUE HACE ESTE ARCHIVO:
    1. Toma el detalle de tramos que ya calculo el grafo (aerolinea, km).
    2. Le pide a horarios.py las salidas de cada tramo.
    3. Combina las salidas respetando la conexion minima.
    4. Descarta los que no cierran y devuelve los itinerarios ordenados.

COMPLEJIDAD: si un camino tiene L tramos y cada uno F salidas, hay O(F^L)
combinaciones. Con F <= 3 y L <= 3 son 27 como maximo: barato.

Curso : 1ACC0184 - Complejidad Algoritmica (UPC, 2026-20)
===========================================================================
"""

from __future__ import annotations

from dataclasses import dataclass, field

from horarios import (
    CONEXION_MAXIMA_MIN,
    CONEXION_MINIMA_MIN,
    ESPERA_INICIAL_MAXIMA_MIN,
    minutos_a_hora,
    vuelos_de_ruta,
)


# ===========================================================================
# UN TRAMO DEL BOLETO
# ===========================================================================
@dataclass
class Tramo:
    """Un vuelo concreto dentro de un itinerario."""

    de: str
    a: str
    aerolinea: str
    avion: str
    salida_min: float
    llegada_min: float
    espera_min: float        # espera ANTES de este vuelo (0 en el primero)
    precio_usd: float
    km: float

    def a_diccionario(self) -> dict:
        return {
            "de": self.de,
            "a": self.a,
            "aerolinea": self.aerolinea,
            "avion": self.avion,
            "salida_min": round(self.salida_min, 0),
            "llegada_min": round(self.llegada_min, 0),
            "salida": minutos_a_hora(self.salida_min),
            "llegada": minutos_a_hora(self.llegada_min),
            "espera_min": round(self.espera_min, 0),
            "tiempo_min": round(self.llegada_min - self.salida_min, 1),
            "precio_usd": round(self.precio_usd, 2),
            "costo_usd": round(self.precio_usd, 2),
            "km": round(self.km, 2),
        }


# ===========================================================================
# UN ITINERARIO COMPLETO
# ===========================================================================
@dataclass
class Itinerario:
    """Un boleto completo, listo para mostrar."""

    camino: list[str]
    algoritmo: str = ""
    visitados: int = 0
    tramos: list[Tramo] = field(default_factory=list)
    salida_min: float = 0.0
    llegada_min: float = 0.0
    espera_total_min: float = 0.0
    tiempo_total_min: float = 0.0
    costo_total_usd: float = 0.0
    distancia_total_km: float = 0.0

    @property
    def escalas(self) -> int:
        return max(len(self.tramos) - 1, 0)

    @property
    def cantidad_tramos(self) -> int:
        return len(self.tramos)

    def a_diccionario(self) -> dict:
        """Forma que viaja a la web. Mantiene los nombres que ya usa el front."""
        return {
            "camino": self.camino,
            "algoritmo": self.algoritmo,
            "visitados": self.visitados,
            "tramos": self.cantidad_tramos,
            "escalas": self.escalas,
            "salida_min": round(self.salida_min, 0),
            "llegada_min": round(self.llegada_min, 0),
            "salida": minutos_a_hora(self.salida_min),
            "llegada": minutos_a_hora(self.llegada_min),
            "espera_total_min": round(self.espera_total_min, 0),
            "tiempo_total_min": round(self.tiempo_total_min, 0),
            "costo_total_usd": round(self.costo_total_usd, 2),
            "distancia_total_km": round(self.distancia_total_km, 2),
            "detalle_tramos": [t.a_diccionario() for t in self.tramos],
        }


# ===========================================================================
# ENUMERACION
# ===========================================================================
def itinerarios_de_camino(
    detalle_tramos: list[dict],
    hora_salida_min: int,
    maximo: int = 60,
) -> list[Itinerario]:
    """Todas las combinaciones de horarios de UN camino.

    PSEUDOCODIGO:
        1. Por cada tramo, pedir sus salidas del dia.
        2. Recorrer las combinaciones en profundidad (DFS).
        3. El primer vuelo tiene que salir despues de la hora pedida.
        4. Cada conexion tiene que esperar entre 45 min y 24 h.
        5. Armar el itinerario y acumular tiempo, espera, costo y km.

    COMPLEJIDAD: O(F^L), con F salidas por tramo y L tramos.
    """
    if not detalle_tramos:
        return []

    # Paso 1.
    opciones: list[list] = []
    for tramo in detalle_tramos:
        vuelos = vuelos_de_ruta(
            tramo["aerolinea"], tramo["de"], tramo["a"], tramo["km"]
        )
        if not vuelos:
            return []
        opciones.append(vuelos)

    camino = [detalle_tramos[0]["de"]] + [t["a"] for t in detalle_tramos]
    resultados: list[Itinerario] = []

    # Pasos 2-5.
    def expandir(indice: int, llegada_previa: float, tramos: list[Tramo]) -> None:
        if len(resultados) >= maximo:
            return

        if indice == len(detalle_tramos):
            primero = tramos[0]
            ultimo = tramos[-1]
            espera = sum(t.espera_min for t in tramos[1:])
            resultados.append(
                Itinerario(
                    camino=camino,
                    tramos=list(tramos),
                    salida_min=primero.salida_min,
                    llegada_min=ultimo.llegada_min,
                    espera_total_min=espera,
                    tiempo_total_min=ultimo.llegada_min - primero.salida_min,
                    costo_total_usd=sum(t.precio_usd for t in tramos),
                    distancia_total_km=sum(t.km for t in tramos),
                )
            )
            return

        tramo = detalle_tramos[indice]

        for vuelo in opciones[indice]:
            for dia in (0, 24 * 60):
                salida = vuelo.salida_min + dia
                espera = salida - llegada_previa

                if indice == 0:
                    # El primer vuelo no puede haber salido antes de la hora pedida.
                    # Si ya no quedan salidas hoy, se ofrece la primera de mañana.
                    if salida < hora_salida_min:
                        continue
                    if salida - hora_salida_min > ESPERA_INICIAL_MAXIMA_MIN:
                        continue
                    espera = 0.0
                else:
                    if espera < CONEXION_MINIMA_MIN or espera > CONEXION_MAXIMA_MIN:
                        continue

                expandir(
                    indice + 1,
                    vuelo.llegada_min + dia,
                    tramos
                    + [
                        Tramo(
                            de=tramo["de"],
                            a=tramo["a"],
                            aerolinea=tramo["aerolinea"],
                            avion=tramo["avion"],
                            salida_min=salida,
                            llegada_min=vuelo.llegada_min + dia,
                            espera_min=espera,
                            precio_usd=vuelo.precio_usd,
                            km=tramo["km"],
                        )
                    ],
                )

    expandir(0, 0.0, [])
    return resultados


def recolectar(
    resultados: list,
    hora_salida_min: int,
    maximo_por_camino: int = 60,
) -> list[Itinerario]:
    """Junta los itinerarios de varios caminos y saca los repetidos.

    Recibe los ResultadoRuta de los algoritmos (Dijkstra tiempo, Dijkstra costo,
    BFS, referencia de distancia). Un mismo boleto puede aparecer en dos caminos
    distintos, asi que se deduplica por (camino, salida, llegada) y se queda con
    el mas barato.

    COMPLEJIDAD: O(C * F^L), con C caminos candidatos.
    """
    unicos: dict[tuple, Itinerario] = {}

    for resultado in resultados:
        if not resultado or not resultado.encontrada:
            continue

        for itinerario in itinerarios_de_camino(
            resultado.detalle_tramos, hora_salida_min, maximo_por_camino
        ):
            clave = (
                ">".join(itinerario.camino),
                int(itinerario.salida_min),
                int(itinerario.llegada_min),
            )
            anterior = unicos.get(clave)
            if anterior is None or itinerario.costo_total_usd < anterior.costo_total_usd:
                itinerario.algoritmo = getattr(resultado, "algoritmo", "")
                itinerario.visitados = getattr(resultado, "visitados", 0)
                unicos[clave] = itinerario

    return sorted(
        unicos.values(),
        key=lambda i: (i.tiempo_total_min, i.costo_total_usd),
    )


# ===========================================================================
# ELECCION DE LOS TRES DESTACADOS
# ===========================================================================
def mejor_por(itinerarios: list[Itinerario], criterio: str) -> Itinerario | None:
    """Devuelve el mejor itinerario segun un criterio.

    criterio:
        "tiempo"  -> el de menor duracion total
        "costo"   -> el mas barato
        "escalas" -> el de menos escalas (y entre esos, el mas rapido)

    COMPLEJIDAD: O(n).
    """
    if not itinerarios:
        return None

    if criterio == "costo":
        return min(itinerarios, key=lambda i: (i.costo_total_usd, i.tiempo_total_min))
    if criterio == "escalas":
        return min(itinerarios, key=lambda i: (i.escalas, i.tiempo_total_min))
    return min(itinerarios, key=lambda i: (i.tiempo_total_min, i.costo_total_usd))


def destacados(itinerarios: list[Itinerario]) -> dict[str, Itinerario | None]:
    """Los tres boletos que se muestran arriba, uno por criterio."""
    return {
        "rapida": mejor_por(itinerarios, "tiempo"),
        "barata": mejor_por(itinerarios, "costo"),
        "menos_escalas": mejor_por(itinerarios, "escalas"),
    }
