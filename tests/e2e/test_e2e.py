"""Pruebas end-to-end (E2E): navegador real contra servidor real.

Playwright abre Chromium, carga la página, completa los buscadores, hace
clic en "Buscar ruta" y verifica lo que ve el usuario: las tres tarjetas
destacadas, la lista completa de boletos del día, el panel de validación y
las líneas dibujadas en el mapa.

No modifican el código de la app: solo la usan como lo haría una persona.
"""

import json
import re

import pytest
from playwright.sync_api import expect

pytestmark = pytest.mark.e2e


def buscar(page, origen: str, destino: str):
    """Completa los campos y busca.

    Setea los valores con JS para NO disparar el autocompletado (así el
    desplegable no tapa el botón). El autocompletado tiene su propia prueba.
    """
    page.evaluate(
        """([origen, destino]) => {
            document.getElementById('origen').value = origen;
            document.getElementById('destino').value = destino;
        }""",
        [origen, destino],
    )
    page.click("#buscar")
    expect(page.locator(".tarjeta.rapida")).to_be_visible(timeout=15000)
    expect(page.locator(".tarjeta.barata")).to_be_visible(timeout=15000)


def precio_a_numero(texto: str) -> float:
    return float(texto.replace("$", "").replace(",", "").strip())


# ---------------------------------------------------------------------------
# Carga y autocompletado
# ---------------------------------------------------------------------------
def test_titulo_de_la_pagina(page):
    assert "Planificador de Vuelos" in page.title()


def test_autocompletado_de_lim(page):
    page.fill("#origen", "LIM")

    lista = page.locator("#lista-origen.visible")
    expect(lista).to_be_visible(timeout=5000)

    primer_item = lista.locator("li").first
    expect(primer_item).to_contain_text("LIM")
    primer_item.click()

    assert page.input_value("#origen") == "LIM"


# ---------------------------------------------------------------------------
# Las tres opciones destacadas
# ---------------------------------------------------------------------------
def test_busqueda_lim_bsb_muestra_tres_opciones(page):
    buscar(page, "LIM", "BSB")

    expect(page.locator(".tarjeta.rapida")).to_be_visible()
    expect(page.locator(".tarjeta.barata")).to_be_visible()
    expect(page.locator(".tarjeta.menos_escalas")).to_be_visible()

    expect(page.locator(".tarjeta.rapida .etiqueta-opcion")).to_have_text("Más rápida")
    expect(page.locator(".tarjeta.barata .etiqueta-opcion")).to_have_text("Más barata")
    expect(page.locator(".tarjeta.menos_escalas .etiqueta-opcion")).to_have_text("Menos escalas")


def test_las_tarjetas_muestran_horas_reales(page):
    buscar(page, "LIM", "BSB")

    tarjeta = page.locator(".tarjeta.rapida")

    # Hora de salida y de llegada en formato HH:MM.
    hora = tarjeta.locator(".extremo .hora").first
    expect(hora).to_have_text(re.compile(r"^\d{2}:\d{2}$"))

    # Duración y precio también tienen que estar.
    expect(tarjeta).to_contain_text("h")
    expect(tarjeta.locator(".precio .monto")).to_contain_text("$")


def test_las_tres_tarjetas_pueden_diferir_en_horario_y_precio(page):
    """El punto del cambio: ahora hay trade-off, no tres copias de la misma ruta."""
    buscar(page, "LIM", "MAD")

    rapidas = page.locator(".tarjeta.rapida .precio .monto").inner_text()
    baratas = page.locator(".tarjeta.barata .precio .monto").inner_text()

    assert precio_a_numero(baratas) <= precio_a_numero(rapidas)


# ---------------------------------------------------------------------------
# Lista completa de boletos
# ---------------------------------------------------------------------------
def test_lista_de_boletos_tiene_varios_vuelos(page):
    buscar(page, "LIM", "BSB")

    cabecera = page.locator(".boleto-cabecera")
    expect(cabecera).to_be_visible()
    expect(cabecera).to_contain_text("Todos los vuelos del día")

    assert page.locator(".boleto").count() >= 2

    primer_boleto = page.locator(".boleto").first
    expect(primer_boleto.locator(".boleto-horas")).to_contain_text(re.compile(r"\d{2}:\d{2}"))
    expect(primer_boleto.locator(".boleto-precio")).to_contain_text("$")


def test_boletos_salen_ordenados_por_hora(page):
    buscar(page, "LIM", "BSB")

    horas = page.locator("#lista-itinerarios .boleto .boleto-horas").all_inner_texts()
    assert len(horas) >= 2

    salidas = []
    for texto in horas:
        salida = texto.split("→")[0]
        hh, mm = salida.strip()[:5].split(":")
        # "+1" marca el día siguiente: sin el ajuste, 04:49 parecería anterior.
        dia = 1 if "+1" in salida else 0
        salidas.append(dia * 24 * 60 + int(hh) * 60 + int(mm))

    assert salidas == sorted(salidas)


def test_hora_de_salida_filtra_los_boletos(page):
    """Elegir "salida desde" no puede devolver vuelos que ya salieron."""
    buscar(page, "LIM", "BSB")

    page.click("#boton-modificar")
    page.select_option("#hora", "20:00")
    buscar(page, "LIM", "BSB")

    expect(page.locator("#res-hora")).to_have_text("Salida desde 20:00")

    horas = page.locator("#lista-itinerarios .boleto .boleto-horas").all_inner_texts()
    assert horas

    for texto in horas:
        salida = texto.split("→")[0]
        hh, mm = salida.strip()[:5].split(":")
        if "+1" not in salida:
            assert (int(hh), int(mm)) >= (20, 0), f"boleto antes de las 20:00: {salida}"


def test_boleto_de_la_lista_abre_el_boarding_pass(page):
    buscar(page, "LIM", "BSB")

    page.locator(".boleto").first.click()

    expect(page.locator("#velo.visible")).to_be_visible()
    expect(page.locator(".bp-codigo")).to_contain_text("LIM")
    expect(page.locator(".bp-precio-final")).to_contain_text("$")

    page.keyboard.press("Escape")
    expect(page.locator("#velo.visible")).to_have_count(0)


# ---------------------------------------------------------------------------
# Mapa y comparación
# ---------------------------------------------------------------------------
def test_mapa_dibuja_las_rutas(page):
    buscar(page, "LIM", "BSB")

    # Leaflet dibuja polilíneas y marcadores como <path> dentro del overlay.
    assert page.locator(".leaflet-overlay-pane path").count() >= 2
    expect(page.locator("#mapa.leaflet-container")).to_be_visible()


def test_comparacion_explica_el_trade_off(page):
    buscar(page, "LIM", "BSB")

    comparacion = page.locator(".comparacion")
    expect(comparacion).to_be_visible()
    expect(comparacion).to_contain_text(re.compile(r"misma ruta|tarda|barata", re.I))


# ---------------------------------------------------------------------------
# Validación con Bellman-Ford (bajo demanda)
# ---------------------------------------------------------------------------
def test_panel_validacion_ejecuta_bellman_ford(page):
    buscar(page, "LIM", "BSB")

    # Por defecto NO se ejecuta: hay un botón esperando.
    expect(page.locator("#boton-validar")).to_be_visible()
    expect(page.locator(".tabla-validacion")).to_have_count(0)

    page.click("#boton-validar")
    expect(page.locator(".tabla-validacion")).to_be_visible(timeout=25000)

    # Tres algoritmos más la referencia de distancia.
    assert page.locator(".tabla-validacion tbody tr").count() == 4
    expect(page.locator(".tabla-validacion")).to_contain_text("Bellman-Ford")
    expect(page.locator(".tabla-validacion")).to_contain_text("BFS")
    expect(page.locator(".marca-ok")).to_contain_text("Coinciden")


def test_validacion_avisa_cuando_los_algoritmos_no_coinciden(page):
    """Si Bellman-Ford y Dijkstra difieren, el panel NO puede decir "Coinciden"."""

    def falsear_bellman(route):
        datos = route.fetch().json()
        datos["bellman_ford"]["camino"] = ["LIM", "MIA", "BSB"]
        route.fulfill(status=200, content_type="application/json", body=json.dumps(datos))

    page.route("**/api/ruta*validar=true*", falsear_bellman)

    buscar(page, "LIM", "BSB")
    page.click("#boton-validar")

    expect(page.locator(".marca-no")).to_contain_text("No coinciden", timeout=25000)
    expect(page.locator(".marca-ok")).to_have_count(0)


# ---------------------------------------------------------------------------
# Validaciones y errores
# ---------------------------------------------------------------------------
def test_campos_vacios_muestran_mensaje(page):
    page.click("#buscar")
    expect(page.locator("#mensaje")).to_have_text("Escribe un origen y un destino.")


def test_aeropuerto_inexistente_muestra_error(page):
    page.evaluate(
        """() => {
            document.getElementById('origen').value = 'ZZZ';
            document.getElementById('destino').value = 'SCL';
        }"""
    )
    page.click("#buscar")
    expect(page.locator("#mensaje")).to_contain_text("no existe", timeout=10000)


# ---------------------------------------------------------------------------
# Interacciones del buscador y de los resultados
# ---------------------------------------------------------------------------
def test_intercambiar_origen_y_destino(page):
    page.fill("#origen", "LIM")
    page.wait_for_timeout(500)
    page.locator("#lista-origen li").first.click()
    page.fill("#destino", "BSB")
    page.wait_for_timeout(500)
    page.locator("#lista-destino li").first.click()

    page.click("#intercambiar")

    assert page.input_value("#origen") == "BSB"
    assert page.input_value("#destino") == "LIM"


def test_contador_de_pasajeros_duplica_el_precio(page):
    buscar(page, "LIM", "BSB")

    un_pasajero = precio_a_numero(
        page.locator(".tarjeta.rapida .precio .monto").inner_text()
    )

    # Volver a la portada, sumar un adulto y buscar de nuevo.
    page.click("#boton-modificar")
    page.click("#resumen-pasajeros")
    page.click('[data-paso="adultos"][data-delta="1"]')
    page.click("#cerrar-popover")

    buscar(page, "LIM", "BSB")

    dos_pasajeros = precio_a_numero(
        page.locator(".tarjeta.rapida .precio .monto").inner_text()
    )

    assert dos_pasajeros == pytest.approx(un_pasajero * 2, rel=1e-3)


def test_solo_ida_hace_una_sola_busqueda(page):
    page.click('[data-tipo="solo-ida"]')
    buscar(page, "LIM", "BSB")

    expect(page.locator("#selector-tramos")).to_be_hidden()
    expect(page.locator("#res-total")).to_be_hidden()


def test_ida_y_vuelta_calcula_los_dos_tramos(page):
    page.click('[data-tipo="ida-vuelta"]')
    buscar(page, "LIM", "BSB")

    tramos = page.locator("#selector-tramos .tramo")
    expect(tramos).to_have_count(2)
    expect(tramos.nth(0)).to_contain_text("Ida")
    expect(tramos.nth(1)).to_contain_text("Vuelta")

    expect(page.locator(".tarjeta.rapida .iata").first).to_have_text("LIM")

    tramos.nth(1).click()
    expect(page.locator(".tarjeta.rapida .iata").first).to_have_text("BSB")

    expect(page.locator("#res-total")).to_be_visible()
    expect(page.locator("#res-total")).to_contain_text("Ida y vuelta")


def test_campo_vuelta_se_atenua_con_solo_ida(page):
    page.click('[data-tipo="ida-vuelta"]')
    expect(page.locator(".campo-vuelta")).not_to_have_class(re.compile(r"\binactivo\b"))

    page.click('[data-tipo="solo-ida"]')
    expect(page.locator(".campo-vuelta")).to_have_class(re.compile(r"\binactivo\b"))


def test_boarding_pass_se_abre_y_se_cierra(page):
    buscar(page, "LIM", "BSB")

    page.locator('[data-ver="rapida"]').click()
    expect(page.locator("#velo.visible")).to_be_visible()
    expect(page.locator(".bp-codigo")).to_contain_text("LIM")
    expect(page.locator(".bp-precio-final")).to_contain_text("$")

    page.keyboard.press("Escape")
    expect(page.locator("#velo.visible")).to_have_count(0)


def test_modificar_busqueda_vuelve_a_la_portada(page):
    buscar(page, "LIM", "BSB")

    page.click("#boton-modificar")

    expect(page.locator("#inicio.activa")).to_be_visible()
    expect(page.locator("#resultados.activa")).to_have_count(0)


def test_sin_desborde_horizontal_en_mobile(page):
    page.set_viewport_size({"width": 390, "height": 844})
    buscar(page, "LIM", "BSB")

    ancho = page.evaluate("() => document.documentElement.scrollWidth")
    assert ancho <= 390, f"la página desborda a {ancho}px"


# ---------------------------------------------------------------------------
# Precio y pasajeros
# ---------------------------------------------------------------------------
def test_precio_de_tarjeta_dice_por_pasajero_con_uno_solo(page):
    buscar(page, "LIM", "BSB")
    expect(page.locator(".tarjeta.rapida .precio .nota")).to_have_text("estimado por pasajero")


def test_precio_de_tarjeta_pasa_a_total_con_varios_pasajeros(page):
    page.click("#resumen-pasajeros")
    page.click('[data-paso="adultos"][data-delta="1"]')
    page.click("#cerrar-popover")

    buscar(page, "LIM", "BSB")

    expect(page.locator(".tarjeta.rapida .precio .nota")).to_have_text("total 2 pasajeros")


def test_total_de_ida_y_vuelta_refleja_los_pasajeros(page):
    page.click('[data-tipo="ida-vuelta"]')
    page.click("#resumen-pasajeros")
    page.click('[data-paso="adultos"][data-delta="1"]')
    page.click("#cerrar-popover")

    buscar(page, "LIM", "BSB")

    total = page.locator("#res-total")
    expect(total).to_be_visible()
    expect(total).to_contain_text("$")


# ---------------------------------------------------------------------------
# Teclado
# ---------------------------------------------------------------------------
def test_autocompletado_se_elige_con_el_teclado(page):
    page.fill("#origen", "LIM")
    lista = page.locator("#lista-origen.visible")
    expect(lista).to_be_visible(timeout=5000)

    page.press("#origen", "ArrowDown")
    expect(lista.locator("li").first).to_have_class(re.compile(r"\bactivo\b"))

    page.press("#origen", "Enter")

    assert page.input_value("#origen") == "LIM"
    expect(page.locator("#lista-origen.visible")).to_have_count(0)
    # Enter eligió la sugerencia: no disparó la búsqueda.
    expect(page.locator("#inicio.activa")).to_be_visible()
