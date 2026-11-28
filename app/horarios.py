"""
horarios.py -- Malla horaria determinista para cada ruta.

===========================================================================
MAPA DE ESTE ARCHIVO
===========================================================================
routes.dat dice QUE aerolinea vuela de A a B, pero no dice a que hora sale ni
cuanto cuesta. Sin hora de salida no existe la espera de conexion, y sin espera
todos los itinerarios de una misma ruta duran exactamente lo mismo: la app solo
podria mostrar una opcion por ruta.

Este archivo inventa esa dimension que falta: para cada ruta genera entre 1 y 3
salidas diarias, cada una con su duracion y su tarifa. La generacion es
DETERMINISTA (hash SHA-256 de aerolinea + origen + destino), asi que:

  - la misma ruta siempre devuelve las mismas salidas;
  - dos consultas iguales dan el mismo resultado;
  - no hace falta guardar nada en disco ni sembrar un random.

Es una simulacion, y el informe lo dice sin maquillaje: la topologia de la red
es real (OpenFlights), los horarios son sinteticos.

POR QUE NO SE GENERA TODO AL ARRANCAR
    routes.dat tiene 67.663 rutas. Generar 3 vuelos por ruta serian ~200.000
    objetos en memoria antes de la primera consulta. Como la formula es pura,
    se calcula al vuelo para el aeropuerto que la busqueda necesita, y se
    guarda en un cache por aeropuerto.

Curso : 1ACC0184 - Complejidad Algoritmica (UPC, 2026-20)
===========================================================================
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from algoritmos import costo_tramo_usd, tiempo_tramo_min


# ===========================================================================
# CONSTANTES DE LA MALLA
# ===========================================================================
# Ventana en la que pueden salir los vuelos del dia (minutos desde las 00:00).
# Cubre las 24 horas: una aerolinea real tambien tiene vuelos nocturnos, y sin
# ellos casi toda conexion terminaria esperando hasta el dia siguiente.
PRIMERA_SALIDA_MIN = 0
ULTIMA_SALIDA_MIN = 23 * 60 + 45

# Cuantas salidas diarias como maximo tiene una ruta.
MAX_SALIDAS_POR_RUTA = 4

# Cuanto puede variar la tarifa de un vuelo respecto del costo base de la ruta.
VARIACION_POR_VUELO = 0.08

# Tiempo minimo para bajar de un avion y subir al siguiente.
CONEXION_MINIMA_MIN = 45

# Tiempo maximo de espera entre dos vuelos. Mas que esto no es una conexion:
# es quedarse un dia entero en el aeropuerto, y ninguna aerolinea lo ofrece.
CONEXION_MAXIMA_MIN = 8 * 60

# Cuanto puede esperar el primer vuelo respecto de la hora pedida. Si ya no
# quedan salidas hoy, se muestran las primeras de manana.
ESPERA_INICIAL_MAXIMA_MIN = 24 * 60


# ===========================================================================
# UTILIDADES DE HORA
# ===========================================================================
def hora_a_minutos(texto: str) -> int:
    """Convierte "08:30" en 510. Si el texto no sirve, devuelve 8:00."""
    try:
        partes = texto.strip().split(":")
        horas = int(partes[0])
        minutos = int(partes[1]) if len(partes) > 1 else 0
    except (ValueError, IndexError, AttributeError):
        return 8 * 60

    if not (0 <= horas <= 23 and 0 <= minutos <= 59):
        return 8 * 60
    return horas * 60 + minutos


def minutos_a_hora(minutos: float) -> str:
    """Convierte 510 en "08:30". Los minutos del dia siguiente se muestran igual."""
    total = int(round(minutos)) % (24 * 60)
    return f"{total // 60:02d}:{total % 60:02d}"


# ===========================================================================
# UN VUELO CONCRETO (una salida de una ruta)
# ===========================================================================
@dataclass(frozen=True)
class Vuelo:
    """Una salida concreta de una ruta, con hora y precio propios."""

    salida_min: int        # minuto del dia en que despega (0..1439)
    duracion_min: float    # tiempo en el aire, mas rodaje
    precio_usd: float      # tarifa de ese vuelo

    @property
    def llegada_min(self) -> float:
        """Minuto del dia en que aterriza (puede pasar de 1440)."""
        return self.salida_min + self.duracion_min


# ===========================================================================
# GENERACION DETERMINISTA
# ===========================================================================
def _semilla(aerolinea: str, origen: str, destino: str) -> int:
    """Hash estable de la ruta. La misma ruta siempre da el mismo numero."""
    texto = f"{aerolinea}|{origen}|{destino}"
    return int(hashlib.sha256(texto.encode("utf-8")).hexdigest()[:12], 16)


def vuelos_de_ruta(
    aerolinea: str,
    origen: str,
    destino: str,
    km: float,
) -> list[Vuelo]:
    """Devuelve las salidas diarias de una ruta, ordenadas por hora.

    PSEUDOCODIGO:
        1. Sacar la semilla de la ruta.
        2. Decidir cuantas salidas tiene (2 a 4).
        3. Repartirlas dentro de la ventana 00:00-23:45, con un desfase propio.
        4. Calcular duracion y tarifa de cada una, con una variacion por vuelo.
        5. Devolver la lista ordenada.

    COMPLEJIDAD: O(1). Como maximo genera 4 vuelos.
    """
    # Paso 1.
    semilla = _semilla(aerolinea, origen, destino)

    # Paso 2: toda ruta tiene al menos 2 salidas diarias, como una aerolinea real.
    cantidad = 2 + semilla % (MAX_SALIDAS_POR_RUTA - 1)

    # Paso 3.
    ventana = ULTIMA_SALIDA_MIN - PRIMERA_SALIDA_MIN
    paso = ventana // cantidad
    desfase = (semilla >> 16) % max(paso, 1)

    # Paso 4.
    duracion = tiempo_tramo_min(km)
    base = costo_tramo_usd(origen, destino, km)

    vuelos: list[Vuelo] = []
    for i in range(cantidad):
        salida = PRIMERA_SALIDA_MIN + desfase + i * paso
        salida = min(salida, ULTIMA_SALIDA_MIN)

        # Variacion de -8% a +8%, distinta para cada salida.
        escalon = ((semilla >> (i * 5 + 3)) % 17) - 8      # -8..8
        variacion = VARIACION_POR_VUELO * (escalon / 8)    # -0.08..0.08
        precio = base * (1 + variacion)

        vuelos.append(
            Vuelo(
                salida_min=salida,
                duracion_min=duracion,
                precio_usd=round(precio, 2),
            )
        )

    # Paso 5: ordenar y sacar duplicados de hora.
    unicos: dict[int, Vuelo] = {}
    for vuelo in vuelos:
        unicos.setdefault(vuelo.salida_min, vuelo)
    return sorted(unicos.values(), key=lambda v: v.salida_min)


# ===========================================================================
# CACHE POR AEROPUERTO
# ===========================================================================
_cache: dict[str, list[tuple[str, float, str, str, list[Vuelo]]]] = {}


def vuelos_desde(grafo, iata: str) -> list[tuple[str, float, str, str, list[Vuelo]]]:
    """Todas las salidas desde un aeropuerto, ya con su malla horaria.

    Devuelve una lista de tuplas (destino, km, aerolinea, avion, vuelos).
    Se cachea por aeropuerto porque una misma busqueda puede pasar por el mismo
    hub varias veces.

    COMPLEJIDAD: O(grado de salida del aeropuerto) la primera vez, O(1) despues.
    """
    if iata in _cache:
        return _cache[iata]

    salidas: list[tuple[str, float, str, str, list[Vuelo]]] = []
    for arista, destino in grafo.aristas_de(iata):
        vuelos = vuelos_de_ruta(arista.aerolinea, iata, destino, arista.km)
        salidas.append((destino, arista.km, arista.aerolinea, arista.avion, vuelos))

    salidas.sort(key=lambda s: s[0])
    _cache[iata] = salidas
    return salidas


def limpiar_cache() -> None:
    """Vacia el cache. Lo usan las pruebas para arrancar limpias."""
    _cache.clear()
