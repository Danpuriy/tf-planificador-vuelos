/* =========================================================================
   app.js -- Lógica del navegador.

   Estructura:
     1. Estado y pantallas
     2. Autocompletado de aeropuertos
     3. Búsqueda contra /api/ruta
     4. Tarjetas de vuelo
     5. Comparación y validación con Bellman-Ford
     6. Mapa con tooltips por tramo
     7. Boarding pass
     8. Ordenar, intercambiar y pasajeros
   ========================================================================= */

/* -------------------- 1. ESTADO Y PANTALLAS -------------------- */

let origen = null;   // { iata, ciudad, pais }
let destino = null;

// Última respuesta de la API. Se guarda para reordenar sin volver a pedirla.
let datosActuales = null;

// Un viaje puede tener más de un tramo: "solo ida" tiene uno, "ida y vuelta"
// tiene dos. Se guardan todos juntos para poder cambiar entre ellos sin volver
// a pedirle nada al servidor.
let legs = [];            // [{ etiqueta: "Ida" | "Vuelta", datos }]
let legActivo = 0;        // índice del tramo que se está mostrando
let tipoViaje = "solo-ida";

// Fechas mostradas en pantalla. El grafo es estático, así que no afectan el
// cálculo: sirven para que el resumen diga algo coherente.
let fechaIdaTexto = "";
let fechaVueltaTexto = "";


// Pasajeros: solo afectan el precio mostrado, no la ruta.
const pasajeros = { adultos: 1, ninos: 0, bebes: 0 };

const pantallaInicio = document.getElementById("inicio");
const pantallaResultados = document.getElementById("resultados");

function mostrarPantalla(pantalla) {
  document.querySelectorAll(".pantalla").forEach((p) => p.classList.remove("activa"));
  pantalla.classList.add("activa");
}

/* -------------------- 2. AUTOCOMPLETADO -------------------- */

function configurarBuscador(idInput, idLista, alElegir) {
  const input = document.getElementById(idInput);
  const lista = document.getElementById(idLista);
  let temporizador = null;
  let peticion = 0;      // token para descartar respuestas que llegan tarde
  let indiceActivo = -1; // sugerencia resaltada con el teclado

  const opciones = () => Array.from(lista.querySelectorAll("li"));

  function cerrar() {
    ocultarLista(lista);
    input.setAttribute("aria-expanded", "false");
    indiceActivo = -1;
  }

  function resaltar(indice) {
    const items = opciones();
    if (!items.length) return;
    indiceActivo = (indice + items.length) % items.length;
    items.forEach((item, i) => {
      const activo = i === indiceActivo;
      item.classList.toggle("activo", activo);
      item.setAttribute("aria-selected", String(activo));
    });
    items[indiceActivo].scrollIntoView({ block: "nearest" });
  }

  function elegir(a) {
    input.value = a.iata;
    peticion++;          // invalida cualquier búsqueda todavía en vuelo
    cerrar();
    alElegir(a);
  }

  input.addEventListener("input", () => {
    clearTimeout(temporizador);
    indiceActivo = -1;
    const texto = input.value.trim();

    if (texto.length < 1) {
      cerrar();
      return;
    }

    // Cada búsqueda lleva un número. Si al volver ya hay una más nueva, esta
    // respuesta se descarta: si no, una petición lenta puede pisar el
    // resultado de una posterior y la lista queda mostrando lo que no es.
    const miPeticion = ++peticion;

    temporizador = setTimeout(async () => {
      try {
        const respuesta = await fetch(
          `/api/aeropuertos?q=${encodeURIComponent(texto)}&limite=12`
        );
        const aeropuertos = await respuesta.json();
        if (miPeticion !== peticion) return;

        renderizarSugerencias(lista, aeropuertos, elegir);
        input.setAttribute("aria-expanded", String(aeropuertos.length > 0));
      } catch (error) {
        console.error("Error buscando aeropuertos:", error);
      }
    }, 200);
  });

  input.addEventListener("keydown", (evento) => {
    const abierta = lista.classList.contains("visible");
    const items = opciones();

    if (evento.key === "ArrowDown" && abierta) {
      evento.preventDefault();
      evento.stopImmediatePropagation();
      resaltar(indiceActivo + 1);
    } else if (evento.key === "ArrowUp" && abierta) {
      evento.preventDefault();
      evento.stopImmediatePropagation();
      resaltar(indiceActivo <= 0 ? items.length - 1 : indiceActivo - 1);
    } else if (evento.key === "Enter" && abierta && indiceActivo >= 0) {
      evento.preventDefault();
      evento.stopImmediatePropagation();
      elegir(items[indiceActivo].aeropuerto);
    } else if (evento.key === "Escape") {
      cerrar();
    }
  });

  input.addEventListener("blur", () => setTimeout(cerrar, 150));
}

function renderizarSugerencias(lista, aeropuertos, elegir) {
  lista.innerHTML = "";

  if (!aeropuertos.length) {
    ocultarLista(lista);
    return;
  }

  aeropuertos.forEach((a) => {
    const item = document.createElement("li");
    item.setAttribute("role", "option");
    item.setAttribute("aria-selected", "false");
    item.aeropuerto = a;

    // textContent y no innerHTML: los nombres del dataset son texto, no HTML.
    // Hay aeropuertos con "&" en el nombre ("Bill & Hillary Clinton...").
    const codigo = document.createElement("strong");
    codigo.textContent = a.iata;
    item.appendChild(codigo);
    item.appendChild(document.createTextNode(` · ${a.ciudad}`));
    const detalle = document.createElement("small");
    detalle.textContent = a.nombre;
    item.appendChild(detalle);

    item.addEventListener("mousedown", (evento) => {
      evento.preventDefault();
      elegir(a);
    });

    lista.appendChild(item);
  });

  lista.classList.add("visible");
}

function ocultarLista(lista) {
  lista.innerHTML = "";
  lista.classList.remove("visible");
}

function pintarAeropuertos() {
  document.getElementById("origen-lugar").textContent = origen
    ? `${origen.ciudad}, ${origen.pais}`
    : "";
  document.getElementById("destino-lugar").textContent = destino
    ? `${destino.ciudad}, ${destino.pais}`
    : "";

  document.getElementById("res-origen").textContent = origen ? origen.iata : "—";
  document.getElementById("res-destino").textContent = destino ? destino.iata : "—";
}

function pintarHoras() {
  // El select se llena en JS para no repetir 24 <option> en el HTML.
  // La malla horaria genera salidas a cualquier minuto; el control pide la
  // hora en punto desde la que se busca, y el backend filtra por salida_min.
  const select = document.getElementById("hora");
  if (!select) return;

  for (let h = 0; h < 24; h++) {
    const valor = `${String(h).padStart(2, "0")}:00`;
    const opcion = document.createElement("option");
    opcion.value = valor;
    opcion.textContent = valor;
    select.appendChild(opcion);
  }

  select.value = "08:00";
}

/* -------------------- 3. BÚSQUEDA -------------------- */

function mostrarMensaje(texto) {
  document.getElementById("mensaje").textContent = texto || "";
}

async function pedirRuta(iataOrigen, iataDestino, hora) {
  const respuesta = await fetch(
    `/api/ruta?origen=${encodeURIComponent(iataOrigen)}&destino=${encodeURIComponent(iataDestino)}` +
      `&hora=${encodeURIComponent(hora)}`
  );
  const datos = await respuesta.json();

  if (!respuesta.ok) {
    throw new Error(datos.error || "No se pudo calcular la ruta.");
  }

  return datos;
}

async function buscar() {
  const boton = document.getElementById("buscar");
  const iataOrigen = document.getElementById("origen").value.trim().toUpperCase();
  const iataDestino = document.getElementById("destino").value.trim().toUpperCase();
  const hora = document.getElementById("hora").value || "08:00";

  mostrarMensaje("");

  if (!iataOrigen || !iataDestino) {
    mostrarMensaje("Escribe un origen y un destino.");
    return;
  }

  boton.disabled = true;
  boton.textContent = "Buscando...";
  document.getElementById("res-hora").textContent = `Salida desde ${hora}`;

  try {
    const ida = await pedirRuta(iataOrigen, iataDestino, hora);
    const nuevos = [{ etiqueta: "Ida", datos: ida }];

    // "Ida y vuelta" es la misma búsqueda con los aeropuertos invertidos.
    // El grafo es dirigido, así que la vuelta no es espejo de la ida: se
    // calcula de verdad y puede dar un camino distinto.
    if (tipoViaje === "ida-vuelta") {
      const vuelta = await pedirRuta(iataDestino, iataOrigen, hora);
      nuevos.push({ etiqueta: "Vuelta", datos: vuelta });
    }

    legs = nuevos;
    legActivo = 0;
    datosActuales = legs[0].datos;
    origen = datosActuales.origen;
    destino = datosActuales.destino;

    mostrarPantalla(pantallaResultados);
    pintarAeropuertos();
    pintarPasajeros();
    pintarFechas();
    pintarSelectorTramos();

    renderizarVuelos();
    renderizarItinerarios();
    renderizarComparacion();
    renderizarValidacion();

    // El mapa vive dentro de la pantalla de resultados: recién ahora tiene
    // tamaño, así que se inicializa (o se re-mide) en este momento.
    iniciarMapa();
    dibujarTodo();
  } catch (error) {
    console.error(error);
    mostrarMensaje(error.message || "Error de conexión con el servidor.");
  } finally {
    boton.disabled = false;
    boton.textContent = "Buscar vuelos";
  }
}

/* -------------------- 3b. TRAMOS DEL VIAJE -------------------- */

/** Pinta las pestañas "Ida" / "Vuelta". Solo aparecen si hay más de un tramo. */
function pintarSelectorTramos() {
  const contenedor = document.getElementById("selector-tramos");
  if (!contenedor) return;

  if (legs.length < 2) {
    contenedor.innerHTML = "";
    contenedor.hidden = true;
    pintarTotales();
    return;
  }

  contenedor.hidden = false;
  contenedor.innerHTML = legs
    .map((leg, indice) => {
      const activo = indice === legActivo ? " activo" : "";
      const rapida = leg.datos.opciones && leg.datos.opciones.rapida;
      const ruta = rapida && rapida.encontrada ? rapida.camino.join(" → ") : "sin ruta";
      return `<button class="tramo${activo}" data-tramo="${indice}">
        <span class="tramo-etiqueta">${leg.etiqueta}</span>
        <span class="tramo-ruta">${ruta}</span>
      </button>`;
    })
    .join("");

  contenedor.querySelectorAll("[data-tramo]").forEach((boton) => {
    boton.addEventListener("click", () => cambiarTramo(Number(boton.dataset.tramo)));
  });

  pintarTotales();
}

/** Cambia el tramo visible sin volver a pedir la ruta al servidor. */
function cambiarTramo(indice) {
  if (indice === legActivo || !legs[indice]) return;

  legActivo = indice;
  datosActuales = legs[indice].datos;
  origen = datosActuales.origen;
  destino = datosActuales.destino;

  pintarSelectorTramos();
  renderizarVuelos();
  renderizarItinerarios();
  renderizarComparacion();
  renderizarValidacion();
  dibujarTodo();
}

/** Muestra el total del viaje en la barra de resumen cuando hay varios tramos. */
function pintarTotales() {
  const contenedor = document.getElementById("res-total");
  if (!contenedor) return;

  if (legs.length < 2) {
    contenedor.hidden = true;
    contenedor.textContent = "";
    return;
  }

  let km = 0;
  let minutos = 0;
  let usd = 0;
  let completa = true;

  legs.forEach(({ datos }) => {
    const ruta = datos.opciones && datos.opciones.rapida;
    if (!ruta || !ruta.encontrada) {
      completa = false;
      return;
    }
    km += ruta.distancia_total_km;
    minutos += ruta.tiempo_total_min;
    usd += ruta.costo_total_usd;
  });

  contenedor.hidden = false;

  if (!completa) {
    contenedor.textContent = "Ida y vuelta · una de las dos rutas no existe";
    return;
  }

  contenedor.innerHTML =
    `Ida y vuelta · ${formatearKm(km)} km · ${formatearDuracion(minutos)} · ` +
    `<strong>${formatearPrecio(precioConPasajeros(usd))}</strong> total`;
}


/* -------------------- 4. TARJETAS DE VUELO -------------------- */

function plural(cantidad, singular, formaPlural) {
  return cantidad === 1 ? singular : formaPlural;
}

function formatearDuracion(minutos) {
  const total = Math.round(minutos);
  const horas = Math.floor(total / 60);
  const resto = total % 60;
  if (horas === 0) return `${resto} min`;
  return `${horas} h ${String(resto).padStart(2, "0")} min`;
}

function formatearKm(km) {
  return km.toLocaleString("es-PE", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function formatearPrecio(usd) {
  return "$ " + usd.toLocaleString("es-PE", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

/** Multiplica el precio base por los pasajeros que pagan (bebés no pagan). */
function precioConPasajeros(usd) {
  const pagantes = pasajeros.adultos + pasajeros.ninos;
  return usd * Math.max(pagantes, 1);
}

/** Aclara si el monto mostrado es de una persona o el total del grupo. */
function notaPrecio() {
  const pagantes = pasajeros.adultos + pasajeros.ninos;
  return pagantes > 1 ? `total ${pagantes} pasajeros` : "estimado por pasajero";
}

/**
 * Cuánto trabajo hizo cada algoritmo, con la unidad que corresponde.
 *
 * BFS y Dijkstra cuentan NODOS visitados. Bellman-Ford no: barre todas las
 * aristas en cada pasada, así que su contador son RELAJACIONES (las veces que
 * mejoró una distancia). Mezclarlos bajo una sola etiqueta "visitados" sería
 * comparar cosas distintas, y el número de Bellman-Ford es el mismo para
 * cualquier destino porque no corta al llegar.
 */
function textoTrabajo(fila) {
  if (fila.algoritmo === "Bellman-Ford") {
    return `${fila.visitados.toLocaleString("es-PE")} relaj. · ${fila.pasadas} pasadas`;
  }
  return `${fila.visitados.toLocaleString("es-PE")} nodos`;
}

/** "Avianca - Aerovias Nacionales de Colombia" -> "Avianca". */
function nombreCorto(aerolinea) {
  if (!aerolinea) return "Aerolínea";
  return aerolinea.split(" - ")[0].trim();
}

function iniciales(aerolinea) {
  const limpio = nombreCorto(aerolinea).replace(/[^A-Za-zÁÉÍÓÚÑ]/g, "");
  return (limpio.slice(0, 2) || "··").toUpperCase();
}

/** Degradado estable por aerolínea: suma de códigos de carácter módulo 6. */
function claseBadge(aerolinea) {
  const nombre = nombreCorto(aerolinea);
  let suma = 0;
  for (let i = 0; i < nombre.length; i++) suma += nombre.charCodeAt(i);
  return `c${(suma % 6) + 1}`;
}

/**
 * Horarios. El backend manda los minutos reales de cada tramo (malla horaria
 * determinista sobre el grafo de OpenFlights). Estas constantes son el
 * respaldo para cuando los tramos no traen `salida_min`/`llegada_min`:
 * se reconstruye una salida 08:35 y 90 minutos por escala.
 */
const SALIDA_BASE_MIN = 8 * 60 + 35;
const TIEMPO_ESCALA_MIN = 90;

function minutosAHora(minutos) {
  // Los tiempos del modelo son decimales (290.3 min); hay que redondear antes
  // de descomponer en horas y minutos o la hora sale con decimales.
  const total = Math.round(minutos);
  const dia = Math.floor(total / (24 * 60));
  const resto = total % (24 * 60);
  const hh = String(Math.floor(resto / 60)).padStart(2, "0");
  const mm = String(resto % 60).padStart(2, "0");
  return { hora: `${hh}:${mm}`, dia };
}

function calcularHorarios(tramos) {
  // El backend manda los minutos reales de salida y llegada de cada tramo.
  // Si no vinieran (datos viejos), se reconstruyen a partir de la duración.
  if (tramos.every((t) => typeof t.salida_min === "number")) {
    return tramos.map((t) => ({
      sale: minutosAHora(t.salida_min),
      llega: minutosAHora(t.llegada_min),
    }));
  }

  const horarios = [];
  let cursor = SALIDA_BASE_MIN;

  tramos.forEach((t) => {
    const sale = cursor;
    const llega = cursor + Math.round(t.tiempo_min);
    horarios.push({
      sale: minutosAHora(sale),
      llega: minutosAHora(llega),
    });
    cursor = llega + TIEMPO_ESCALA_MIN;
  });

  return horarios;
}

/** Diagrama del trayecto con la escala ubicada en su posición proporcional. */
function diagramaHTML(camino, duracionMin, escalas, relleno) {
  const paradas = camino.slice(1, -1);
  const nodos = paradas
    .map((iata, i) => {
      const posicion = ((i + 1) / (paradas.length + 1)) * 100;
      return `<div class="parada" style="left:${posicion}%"></div>`;
    })
    .join("");

  const textoEscalas =
    escalas === 0
      ? "0 escalas"
      : `${escalas} ${plural(escalas, "escala", "escalas")} · ${paradas.join(" · ")}`;

  return `<div class="diagrama">
      <div class="duracion">${formatearDuracion(duracionMin)}</div>
      <div class="linea${relleno ? " relleno" : ""}"></div>
      <div class="nodo inicio"></div>
      ${nodos}
      <div class="nodo fin"></div>
      <div class="escalas">${textoEscalas}</div>
    </div>`;
}

function tarjetaHTML(resultado, clave, etiqueta, clasesEtiqueta, tradeoff) {
  const camino = resultado.camino;
  const tramos = resultado.detalle_tramos || [];
  const primero = tramos[0] || {};
  const horarios = calcularHorarios(tramos);
  const salida = horarios[0] ? horarios[0].sale : { hora: "—", dia: 0 };
  const llegada = horarios.length ? horarios[horarios.length - 1].llega : { hora: "—", dia: 0 };

  const ciudadSalida = resultado.puntos[0] ? resultado.puntos[0].ciudad : "";
  const ultimoPunto = resultado.puntos[resultado.puntos.length - 1];
  const ciudadLlegada = ultimoPunto ? ultimoPunto.ciudad : "";

  const llegadaTexto =
    llegada.dia > 0 ? `${llegada.hora}<small class="dia-siguiente">+${llegada.dia} día</small>` : llegada.hora;

  const nombre = nombreCorto(primero.aerolinea);
  const esPrincipal = clave === "rapida";

  return `<article class="vuelo${esPrincipal ? " principal" : ""} tarjeta ${clave}" data-ruta="${clave}">
    <div class="vuelo-cabecera">
      <div class="badge-aerolinea ${claseBadge(primero.aerolinea)}">${iniciales(primero.aerolinea)}</div>
      <div>
        <div class="vuelo-aerolinea">${nombre}</div>
        <div class="vuelo-equipo">Equipo ${primero.avion || "—"}</div>
      </div>
      <span class="etiqueta-opcion ${clasesEtiqueta}">${etiqueta}</span>
    </div>

    <div class="vuelo-trayecto">
      <div class="extremo">
        <div class="hora">${salida.hora}</div>
        <div class="iata">${camino[0]}</div>
        <div class="ciudad">${ciudadSalida}</div>
      </div>

      ${diagramaHTML(camino, resultado.tiempo_total_min, resultado.escalas, esPrincipal)}

      <div class="extremo derecha">
        <div class="hora">${llegadaTexto}</div>
        <div class="iata">${camino[camino.length - 1]}</div>
        <div class="ciudad">${ciudadLlegada}</div>
      </div>
    </div>

    <div class="ruta-texto">${camino.join(" → ")}</div>
    ${tradeoff ? `<div class="tradeoff">${tradeoff}</div>` : ""}

    <div class="vuelo-pie">
      <div class="detalle">
        <strong>${formatearKm(resultado.distancia_total_km)} km</strong><br>
        ${resultado.algoritmo} · ${(resultado.visitados || 0).toLocaleString("es-PE")} visitados · ${resultado.tiempo_ms || 0} ms
      </div>
      <div class="precio">
        <span class="monto">${formatearPrecio(precioConPasajeros(resultado.costo_total_usd))}</span>
        <span class="nota">${notaPrecio()}</span>
      </div>
      <button class="boton-ver" data-ver="${clave}">Ver</button>
    </div>
  </article>`;
}

const ORDEN_OPCIONES = ["rapida", "barata", "menos_escalas"];

const ETIQUETAS_OPCION = {
  rapida: { texto: "Más rápida", clase: "azul" },
  barata: { texto: "Más barata", clase: "verde" },
  menos_escalas: { texto: "Menos escalas", clase: "ambar" },
};

/**
 * Frase de trade-off, como la que muestra una agencia real.
 *
 * Compara cada opción contra la más rápida, que es la referencia. Si son la
 * misma ruta, lo dice en vez de inventar una diferencia.
 */
function textoTradeoff(clave, opciones) {
  const rapida = opciones.rapida;
  const actual = opciones[clave];

  if (!rapida || !rapida.encontrada || !actual || !actual.encontrada) return "";

  if (clave === "rapida") {
    const barata = opciones.barata;
    if (!barata || !barata.encontrada) return "";
    const diferencia = actual.costo_total_usd - barata.costo_total_usd;
    if (Math.abs(diferencia) < 0.5) return "También es la más barata.";
    return `Cuesta ${formatearPrecio(precioConPasajeros(diferencia))} más que la más barata.`;
  }

  const diferenciaMin = actual.tiempo_total_min - rapida.tiempo_total_min;
  const diferenciaUsd = actual.costo_total_usd - rapida.costo_total_usd;
  const partes = [];

  if (diferenciaMin > 0.5) partes.push(`tarda ${formatearDuracion(diferenciaMin)} más`);
  if (diferenciaUsd > 0.5) {
    partes.push(`cuesta ${formatearPrecio(precioConPasajeros(diferenciaUsd))} más`);
  } else if (diferenciaUsd < -0.5) {
    partes.push(`ahorra ${formatearPrecio(precioConPasajeros(-diferenciaUsd))}`);
  }

  if (!partes.length) return "Misma ruta que la más rápida.";
  return `Vs. la más rápida: ${partes.join(" y ")}.`;
}

function renderizarVuelos() {
  const contenedor = document.getElementById("lista-vuelos");
  const opciones = datosActuales.opciones;
  const claves = ORDEN_OPCIONES.filter((k) => opciones[k] && opciones[k].encontrada);
  const contador = document.getElementById("res-opciones");

  if (contador) {
    contador.textContent = claves.length
      ? `${claves.length} ${plural(claves.length, "opción encontrada", "opciones encontradas")}`
      : "sin rutas";
  }

  if (!claves.length) {
    contenedor.innerHTML = `<div class="comparacion">No hay ninguna ruta entre esos dos aeropuertos.</div>`;
    return;
  }

  contenedor.innerHTML = claves
    .map((clave) =>
      tarjetaHTML(
        opciones[clave],
        clave,
        ETIQUETAS_OPCION[clave].texto,
        ETIQUETAS_OPCION[clave].clase,
        textoTradeoff(clave, opciones)
      )
    )
    .join("");

  // Resaltar sobre el mapa la ruta de la tarjeta bajo el cursor.
  contenedor.querySelectorAll(".vuelo").forEach((tarjeta) => {
    const clave = tarjeta.dataset.ruta;

    tarjeta.addEventListener("mouseenter", () => {
      tarjeta.classList.add("resaltado");
      resaltar(clave, true);
    });

    tarjeta.addEventListener("mouseleave", () => {
      tarjeta.classList.remove("resaltado");
      resaltar(null, false);
    });
  });

  // Botones "Ver" -> boarding pass.
  contenedor.querySelectorAll("[data-ver]").forEach((boton) => {
    boton.addEventListener("click", (evento) => {
      evento.stopPropagation();
      abrirBoardingPass(boton.dataset.ver);
    });
  });
}

/* -------------------- 5. COMPARACIÓN Y VALIDACIÓN -------------------- */

function renderizarItinerarios() {
  const contenedor = document.getElementById("lista-itinerarios");
  if (!contenedor) return;

  const todos = datosActuales.itinerarios || [];
  if (!todos.length) {
    contenedor.innerHTML = "";
    return;
  }

  const visibles = todos.slice(0, 12);

  contenedor.innerHTML = `
    <div class="boleto-cabecera">
      <h3>Todos los vuelos del día</h3>
      <span>${visibles.length} de ${todos.length}</span>
    </div>
    <div class="boleto-lista">
      ${visibles
        .map((it, indice) => {
          const escalasTexto =
            it.escalas === 0
              ? "directo"
              : `${it.escalas} ${plural(it.escalas, "escala", "escalas")} · ${Math.round(
                  it.espera_total_min
                )} min de espera`;

          // Un boleto puede salir o llegar al día siguiente: sin la marca,
          // "23:01 → 10:58" parece un error de signo.
          const sale = minutosAHora(it.salida_min);
          const llega = minutosAHora(it.llegada_min);
          const marca = (h) => (h.dia > 0 ? `${h.hora}<small class="dia-siguiente">+${h.dia}</small>` : h.hora);

          return `<button class="boleto" data-boleto="${indice}">
            <span class="boleto-horas">${marca(sale)}<i>→</i>${marca(llega)}</span>
            <span class="boleto-ruta">${it.camino.join(" · ")}</span>
            <span class="boleto-detalle">${formatearDuracion(it.tiempo_total_min)} · ${escalasTexto}</span>
            <span class="boleto-precio">${formatearPrecio(precioConPasajeros(it.costo_total_usd))}</span>
          </button>`;
        })
        .join("")}
    </div>`;

  contenedor.querySelectorAll("[data-boleto]").forEach((boton) => {
    boton.addEventListener("click", () =>
      abrirBoardingPassDe(visibles[Number(boton.dataset.boleto)])
    );
  });
}

function renderizarComparacion() {
  const contenedor = document.getElementById("panel-comparacion");
  const opciones = datosActuales.opciones;
  const rutas = ORDEN_OPCIONES.map((k) => opciones[k]).filter((r) => r && r.encontrada);

  if (rutas.length < 2) {
    contenedor.innerHTML = "";
    return;
  }

  const caminos = new Set(rutas.map((r) => r.camino.join(">")));
  let texto;

  if (caminos.size === 1) {
    texto =
      "Las tres opciones son <strong>la misma ruta</strong>: no hay trade-off " +
      "entre tiempo, costo y escalas para este par de aeropuertos.";
  } else {
    const rapida = opciones.rapida;
    const barata = opciones.barata;
    const escalas = opciones.menos_escalas;
    const partes = [];

    if (barata.encontrada && barata.camino.join(">") !== rapida.camino.join(">")) {
      partes.push(
        `la más barata tarda <strong>${formatearDuracion(
          barata.tiempo_total_min - rapida.tiempo_total_min
        )}</strong> más`
      );
    }

    if (escalas.encontrada && escalas.camino.join(">") !== rapida.camino.join(">")) {
      partes.push(
        `la de menos escalas usa <strong>${escalas.escalas} ${plural(
          escalas.escalas,
          "escala",
          "escalas"
        )}</strong> y tarda <strong>${formatearDuracion(
          escalas.tiempo_total_min - rapida.tiempo_total_min
        )}</strong> más`
      );
    }

    texto = partes.length
      ? `Tres criterios, tres respuestas posibles: ${partes.join("; ")}.`
      : "Las tres opciones llegan a la misma ruta.";
  }

  contenedor.innerHTML = `<div class="comparacion">${texto}</div>`;
}

function renderizarValidacion() {
  document.getElementById("panel-validacion").innerHTML = `
    <div class="validacion">
      <div class="validacion-cabecera">
        <span class="etiqueta-opcion violeta">Validación</span>
        <h3>Tres algoritmos, un solo grafo</h3>
      </div>
      <p>
        Bellman-Ford corre con el mismo peso de tiempo que Dijkstra y tiene que
        encontrar la misma ruta. No compite: corrobora que la elección es correcta
        cuando los pesos no son negativos. Es O(V·E), así que se ejecuta solo
        cuando lo pedís.
      </p>
      <button class="boton-validar" id="boton-validar">Ejecutar validación</button>
    </div>`;

  document.getElementById("boton-validar").addEventListener("click", ejecutarValidacion);
}

function filaHTML(fila, color, etiqueta, criterio) {
  return `<tr>
    <td><span class="punto ${color}"></span>${etiqueta}
      <span class="ruta-mini">${fila.camino.join(" → ")}</span>
      <span class="ruta-mini">(${criterio})</span>
    </td>
    <td>${formatearDuracion(fila.tiempo_total_min)}</td>
    <td>${formatearPrecio(precioConPasajeros(fila.costo_total_usd))}</td>
    <td>${textoTrabajo(fila)}</td>
    <td>${fila.tiempo_ms}</td>
  </tr>`;
}

async function ejecutarValidacion() {
  const boton = document.getElementById("boton-validar");
  if (!boton) return;

  boton.disabled = true;
  boton.textContent = "Ejecutando Bellman-Ford...";

  try {
    const respuesta = await fetch(
      `/api/ruta?origen=${encodeURIComponent(origen.iata)}&destino=${encodeURIComponent(
        destino.iata
      )}&validar=true`
    );
    const datos = await respuesta.json();

    if (!respuesta.ok || !datos.comparacion) {
      boton.disabled = false;
      boton.textContent = "No se pudo validar";
      return;
    }

    // ¿COINCIDEN DE VERDAD?
    //   Antes el panel decía "Coinciden" sin mirar los resultados. Eso es
    //   justo lo que este panel debería demostrar, así que se compara el
    //   camino y la distancia. Con pesos no negativos los dos tienen que
    //   coincidir; si no coinciden, hay un bug y la UI tiene que decirlo.
    const comparables = datos.comparacion.every((fila) => fila.encontrada);
    const dijkstraTiempo = datos.comparacion.find((fila) => fila.algoritmo === "Dijkstra");
    const bellman = datos.bellman_ford;
    const coinciden =
      comparables &&
      Boolean(dijkstraTiempo) &&
      bellman.camino.join(">") === dijkstraTiempo.camino.join(">") &&
      Math.abs(bellman.tiempo_total_min - dijkstraTiempo.tiempo_total_min) < 0.01;

    let veredicto;
    if (!comparables) {
      veredicto = "No hay ruta entre esos dos aeropuertos, así que no hay nada que validar.";
    } else if (coinciden) {
      veredicto =
        "Bellman-Ford encontró la misma ruta y el mismo tiempo total que Dijkstra. " +
        "Hizo muchas más relajaciones y necesitó varias pasadas: es el precio de ser O(V·E).";
    } else {
      veredicto =
        "Bellman-Ford y Dijkstra NO coinciden. Con el mismo peso y sin pesos negativos " +
        "deben dar la misma ruta: esto sería un error de implementación, no una diferencia de criterio.";
    }

    const filas = datos.comparacion
      .map((fila) => {
        const color =
          fila.algoritmo === "BFS" ? "ambar" : fila.algoritmo === "Dijkstra" ? "azul" : "violeta";
        return filaHTML(fila, color, fila.algoritmo, fila.criterio);
      })
      .join("");

    // Referencia técnica: la ruta de menor distancia. No es una opción para
    // el pasajero; sirve para probar que "más corta" no es "más rápida".
    const referencia = datos.referencia_distancia;
    const filaReferencia = referencia
      ? filaHTML(referencia, "gris", "Dijkstra", "distancia")
      : "";

    document.getElementById("panel-validacion").innerHTML = `
      <div class="validacion">
        <div class="validacion-cabecera">
          <span class="etiqueta-opcion violeta">Validación</span>
          <h3>Tres algoritmos, un solo grafo</h3>
          <span class="${coinciden ? "marca-ok" : "marca-no"}">${
            comparables ? (coinciden ? "Coinciden" : "No coinciden") : "Sin ruta"
          }</span>
        </div>
        <p>${veredicto}</p>
        <table class="tabla-validacion">
          <thead>
            <tr>
              <th>Algoritmo</th>
              <th>tiempo</th>
              <th>costo</th>
              <th>Trabajo</th>
              <th>ms</th>
            </tr>
          </thead>
          <tbody>${filas}${filaReferencia}</tbody>
        </table>
      </div>`;
  } catch (error) {
    console.error(error);
    boton.disabled = false;
    boton.textContent = "Error de conexión";
  }
}

/* -------------------- 6. MAPA -------------------- */

let mapa = null;
let capa = null;
let visiblesPorClave = { rapida: [], barata: [], menos_escalas: [] };
let zonasHover = [];

function granCirculo(lat1, lon1, lat2, lon2, pasos = 64) {
  const aRad = Math.PI / 180;
  const p1 = lat1 * aRad, l1 = lon1 * aRad;
  const p2 = lat2 * aRad, l2 = lon2 * aRad;

  const d = 2 * Math.asin(
    Math.sqrt(
      Math.sin((p2 - p1) / 2) ** 2 +
      Math.cos(p1) * Math.cos(p2) * Math.sin((l2 - l1) / 2) ** 2
    )
  );

  if (d === 0) return [[lat1, lon1]];

  const puntos = [];
  for (let i = 0; i <= pasos; i++) {
    const f = i / pasos;
    const A = Math.sin((1 - f) * d) / Math.sin(d);
    const B = Math.sin(f * d) / Math.sin(d);

    const x = A * Math.cos(p1) * Math.cos(l1) + B * Math.cos(p2) * Math.cos(l2);
    const y = A * Math.cos(p1) * Math.sin(l1) + B * Math.cos(p2) * Math.sin(l2);
    const z = A * Math.sin(p1) + B * Math.sin(p2);

    puntos.push([
      Math.atan2(z, Math.sqrt(x * x + y * y)) / aRad,
      Math.atan2(y, x) / aRad,
    ]);
  }
  return puntos;
}

function iniciarMapa() {
  if (mapa) {
    mapa.invalidateSize();
    return;
  }

  mapa = L.map("mapa", { worldCopyJump: true, zoomControl: false }).setView([-8, -62], 3);

  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: "&copy; OpenStreetMap",
  }).addTo(mapa);

  L.control.zoom({ position: "bottomright" }).addTo(mapa);

  capa = L.featureGroup().addTo(mapa);

  window.addEventListener("resize", () => mapa.invalidateSize());
}

function tooltipTramoHTML(tramo) {
  return `
    <div class="t-titulo">${tramo.de} → ${tramo.a}</div>
    <div class="t-aerolinea">${tramo.aerolinea}</div>
    <div class="t-fila"><span>Equipo</span><span>${tramo.avion}</span></div>
    <div class="t-fila"><span>${formatearKm(tramo.km)} km</span><span>${formatearDuracion(
      tramo.tiempo_min
    )}</span></div>
    <div class="t-precio">${formatearPrecio(precioConPasajeros(tramo.costo_usd))}</div>`;
}

function dibujarRuta(resultado, color, trazo) {
  const visibles = [];

  if (!resultado.encontrada || resultado.puntos.length < 2) return visibles;

  const puntos = resultado.puntos;
  const tramos = resultado.detalle_tramos || [];

  for (let i = 0; i < puntos.length - 1; i++) {
    const a = puntos[i];
    const b = puntos[i + 1];
    const arco = granCirculo(a.lat, a.lon, b.lat, b.lon, 64);

    visibles.push(
      L.polyline(arco, {
        color,
        weight: 4,
        opacity: 0.92,
        dashArray: trazo,
        lineCap: "round",
      }).addTo(capa)
    );

    const tramo = tramos[i];
    if (tramo) {
      zonasHover.push(
        L.polyline(arco, { color, weight: 18, opacity: 0, lineCap: "round" })
          .bindTooltip(tooltipTramoHTML(tramo), {
            sticky: true,
            direction: "top",
            className: "tooltip-vuelo",
            offset: [0, -8],
          })
          .addTo(capa)
      );
    }
  }

  return visibles;
}

function dibujarMarcadores() {
  const unicos = new Map();
  ORDEN_OPCIONES.forEach((clave) => {
    const ruta = datosActuales.opciones[clave];
    if (!ruta) return;
    (ruta.puntos || []).forEach((p) => unicos.set(p.iata, p));
  });

  unicos.forEach((p) => {
    const esOrigen = p.iata === datosActuales.origen.iata;
    const esDestino = p.iata === datosActuales.destino.iata;

    L.circleMarker([p.lat, p.lon], {
      radius: esOrigen || esDestino ? 7 : 5,
      color: "#fff",
      weight: 2.5,
      fillColor: esOrigen ? "#059669" : esDestino ? "#e11d48" : "#64748b",
      fillOpacity: 1,
    })
      .bindTooltip(
        `<div class="t-titulo">${p.iata}</div>
         <div class="t-fila"><span>${p.ciudad}</span><span>${p.pais}</span></div>`,
        { direction: "top", className: "tooltip-vuelo", offset: [0, -6] }
      )
      .addTo(capa);
  });
}

function dibujarTodo() {
  if (!mapa) return;

  capa.clearLayers();
  zonasHover = [];

  const opciones = datosActuales.opciones;
  visiblesPorClave = {
    rapida: dibujarRuta(opciones.rapida, "#2563eb", null),
    barata: dibujarRuta(opciones.barata, "#059669", "9 6"),
    menos_escalas: dibujarRuta(opciones.menos_escalas, "#d97706", "2 6"),
  };
  dibujarMarcadores();

  mapa.invalidateSize();
  const limites = capa.getBounds();
  if (limites.isValid()) {
    mapa.fitBounds(limites.pad(0.12));
    requestAnimationFrame(() => {
      mapa.invalidateSize();
      mapa.fitBounds(limites.pad(0.12));
    });
  }
}

function resaltar(clave, activo) {
  Object.entries(visiblesPorClave).forEach(([k, grupo]) => {
    const esClave = k === clave;
    grupo.forEach((l) => {
      l.setStyle({
        weight: esClave && activo ? 7 : 4,
        opacity: activo ? (esClave ? 1 : 0.25) : 0.92,
      });
      if (esClave && activo) l.bringToFront();
    });
  });
}

/* -------------------- 7. BOARDING PASS -------------------- */

function abrirBoardingPass(clave) {
  const resultado = datosActuales.opciones[clave];
  if (!resultado || !resultado.encontrada) return;
  pintarBoardingPass(resultado);
}

function abrirBoardingPassDe(resultado) {
  if (!resultado) return;
  pintarBoardingPass(resultado);
}

function pintarBoardingPass(resultado) {

  const tramos = resultado.detalle_tramos || [];
  const primero = tramos[0] || {};
  const horarios = calcularHorarios(tramos);
  const salida = horarios[0] ? horarios[0].sale : { hora: "—" };
  const llegada = horarios.length ? horarios[horarios.length - 1].llega : { hora: "—" };

  const badge = document.getElementById("bp-badge");
  badge.textContent = iniciales(primero.aerolinea);
  badge.className = `badge-aerolinea ${claseBadge(primero.aerolinea)}`;

  // Una ruta puede combinar aerolíneas: mostramos todas, no solo la primera.
  const aerolineas = [...new Set(tramos.map((t) => nombreCorto(t.aerolinea)))];
  document.getElementById("bp-aerolinea").textContent = aerolineas.join(" · ");
  const equipos = [...new Set(tramos.map((t) => t.avion).filter(Boolean))];
  document.getElementById("bp-vuelo").textContent = `Equipo ${equipos.join(" · ") || "—"}`;

  const horas = document.querySelectorAll(".bp-ruta .hora");
  horas[0].textContent = salida.hora;
  horas[1].textContent = llegada.dia > 0 ? `${llegada.hora} (+${llegada.dia})` : llegada.hora;

  const iatas = document.querySelectorAll(".bp-ruta .iata");
  iatas[0].textContent = resultado.camino[0];
  iatas[1].textContent = resultado.camino[resultado.camino.length - 1];

  const ciudades = document.querySelectorAll(".bp-ruta .ciudad");
  const primeroPunto = resultado.puntos[0];
  const ultimoPunto = resultado.puntos[resultado.puntos.length - 1];
  ciudades[0].textContent = primeroPunto ? `${primeroPunto.ciudad}, ${primeroPunto.pais}` : "";
  ciudades[1].textContent = ultimoPunto ? `${ultimoPunto.ciudad}, ${ultimoPunto.pais}` : "";

  const valores = document.querySelectorAll(".bp-grid strong");
  valores[0].textContent = `${resultado.tramos} ${plural(resultado.tramos, "tramo", "tramos")}`;
  valores[1].textContent =
    resultado.escalas === 0
      ? "directo"
      : `${resultado.escalas} · ${resultado.camino.slice(1, -1).join(", ")}`;
  valores[2].textContent = formatearDuracion(resultado.tiempo_total_min);
  valores[3].textContent = `${formatearKm(resultado.distancia_total_km)} km`;

  document.querySelector(".bp-codigo").textContent = `${resultado.camino.join("")} · ${resultado.algoritmo}`;
  document.querySelector(".bp-precio-final").innerHTML =
    `${formatearPrecio(precioConPasajeros(resultado.costo_total_usd))}<small>Total estimado</small>`;

  document.getElementById("velo").classList.add("visible");
}

/* -------------------- 8. ORDENAR, INTERCAMBIAR, PASAJEROS -------------------- */

function pintarPasajeros() {
  document.getElementById("n-adultos").textContent = pasajeros.adultos;
  document.getElementById("n-ninos").textContent = pasajeros.ninos;
  document.getElementById("n-bebes").textContent = pasajeros.bebes;

  const partes = [`${pasajeros.adultos} ${plural(pasajeros.adultos, "adulto", "adultos")}`];
  if (pasajeros.ninos > 0) partes.push(`${pasajeros.ninos} ${plural(pasajeros.ninos, "niño", "niños")}`);
  if (pasajeros.bebes > 0) partes.push(`${pasajeros.bebes} ${plural(pasajeros.bebes, "bebé", "bebés")}`);

  const texto = `${partes.join(", ")} · Economía`;
  document.getElementById("resumen-pasajeros").textContent = texto;
  document.getElementById("res-pasajeros").textContent = texto;

  document.querySelectorAll("[data-paso]").forEach((boton) => {
    const campo = boton.dataset.paso;
    const delta = Number(boton.dataset.delta);
    const minimo = campo === "adultos" ? 1 : 0;
    boton.disabled = pasajeros[campo] + delta < minimo;
  });

  // Si ya hay resultados en pantalla, el precio se recalcula al instante.
  // Hay que refrescar las dos cosas: las tarjetas y el total de ida y vuelta.
  if (datosActuales) {
    renderizarVuelos();
    renderizarItinerarios();
    pintarTotales();
  }
}

/* -------------------- ARRANQUE -------------------- */

configurarBuscador("origen", "lista-origen", (a) => {
  origen = a;
  pintarAeropuertos();
});

configurarBuscador("destino", "lista-destino", (a) => {
  destino = a;
  pintarAeropuertos();
});

document.getElementById("buscar").addEventListener("click", buscar);

["origen", "destino"].forEach((id) => {
  document.getElementById(id).addEventListener("keydown", (evento) => {
    if (evento.key === "Enter") buscar();
  });
});

document.getElementById("intercambiar").addEventListener("click", () => {
  const campoOrigen = document.getElementById("origen");
  const campoDestino = document.getElementById("destino");
  [campoOrigen.value, campoDestino.value] = [campoDestino.value, campoOrigen.value];
  [origen, destino] = [destino, origen];
  pintarAeropuertos();
});

document.getElementById("boton-modificar").addEventListener("click", () => {
  mostrarPantalla(pantallaInicio);
});

document.querySelectorAll("[data-paso]").forEach((boton) => {
  boton.addEventListener("click", () => {
    const campo = boton.dataset.paso;
    pasajeros[campo] += Number(boton.dataset.delta);
    pintarPasajeros();
  });
});

document.querySelectorAll(".tipo").forEach((boton) => {
  boton.addEventListener("click", () => {
    document.querySelectorAll(".tipo").forEach((b) => b.classList.remove("activo"));
    boton.classList.add("activo");
    tipoViaje = boton.dataset.tipo;

    // La fecha de vuelta solo tiene sentido si hay vuelta.
    const campoVuelta = document.querySelector(".campo-vuelta");
    if (campoVuelta) campoVuelta.classList.toggle("inactivo", tipoViaje !== "ida-vuelta");
  });
});

const popover = document.getElementById("popover-pasajeros");
const campoPasajeros = document.getElementById("campo-pasajeros");

campoPasajeros.addEventListener("click", (evento) => {
  if (evento.target.closest(".popover")) return;
  popover.classList.toggle("visible");
});

document.getElementById("cerrar-popover").addEventListener("click", () => {
  popover.classList.remove("visible");
});

const velo = document.getElementById("velo");
document.getElementById("cerrar").addEventListener("click", () => velo.classList.remove("visible"));
velo.addEventListener("click", (evento) => {
  if (evento.target === velo) velo.classList.remove("visible");
});
document.addEventListener("keydown", (evento) => {
  if (evento.key === "Escape") velo.classList.remove("visible");
});

/**
 * Las fechas son solo una comodidad de la interfaz: el grafo de OpenFlights es
 * estático (no tiene horarios ni temporadas), así que no cambian el resultado.
 */
function pintarFechas() {
  const hoy = new Date();
  const vuelta = new Date(hoy.getTime() + 7 * 24 * 60 * 60 * 1000);
  const formato = { day: "2-digit", month: "short", year: "numeric" };

  fechaIdaTexto = hoy.toLocaleDateString("es-PE", formato);
  fechaVueltaTexto = vuelta.toLocaleDateString("es-PE", formato);

  document.getElementById("fecha-ida").textContent = fechaIdaTexto;
  document.getElementById("fecha-vuelta").textContent = fechaVueltaTexto;

  // En la barra de resumen solo se muestra la vuelta si el viaje la tiene.
  document.getElementById("res-fecha").textContent =
    tipoViaje === "ida-vuelta" ? `${fechaIdaTexto} — ${fechaVueltaTexto}` : fechaIdaTexto;

  // El campo de vuelta se atenúa cuando el viaje es solo de ida.
  const campoVuelta = document.querySelector(".campo-vuelta");
  if (campoVuelta) campoVuelta.classList.toggle("inactivo", tipoViaje !== "ida-vuelta");
}

pintarFechas();
pintarAeropuertos();
pintarHoras();
pintarPasajeros();
