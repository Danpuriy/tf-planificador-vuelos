# AeroRutas · Planificador de Vuelos

**TF — 1ACC0184 Complejidad Algorítmica · UPC 2026-20**

Aplicación web que calcula y **visualiza itinerarios de vuelo** sobre un mapa de
OpenStreetMap, comparando tres criterios de optimalidad y validando el resultado
con un algoritmo independiente.

🔗 **Demo en vivo:** https://tf-vuelos.onrender.com

| Algoritmo | Optimiza | Complejidad |
|---|---|---|
| **BFS** | menos escalas (mínimo de tramos) | `O(V + E)` |
| **Dijkstra** | menor tiempo total | `O((V + E) log V)` |
| **Dijkstra** | menor costo total | `O((V + E) log V)` |
| **Bellman-Ford** | menor tiempo total (validación) | `O(V · E)` |

Las tres **opciones de vuelo** que ve el usuario optimizan cosas distintas:

| Opción | Algoritmo | Peso de la arista |
|---|---|---|
| **Más rápida** | Dijkstra | `tiempo de vuelo + 90 min de escala` |
| **Más barata** | Dijkstra | `40 USD + km × 0.09 USD` |
| **Menos escalas** | BFS | todas las aristas valen 1 |

Bellman-Ford optimiza lo mismo que el Dijkstra de tiempo, así que no se ofrece
como opción: se usa como **validación independiente**. Si ambos coinciden, el
camino de menor tiempo está bien calculado.

Sobre ese camino se aplica una **malla horaria** determinista (ver
[Modelo de tiempo y costo](#modelo-de-tiempo-y-costo)): cada ruta tiene salidas
repartidas en el día, y la pantalla muestra los boletos concretos que se pueden
comprar, no solo la ruta.

Datos: dataset público **OpenFlights** (aeropuertos, aerolíneas y rutas).

---

## Estructura del proyecto

```
TF/
├── app/
│   ├── algoritmos.py       # Grafo + BFS + Dijkstra + Bellman-Ford
│   ├── cargador_datos.py   # Lee los .dat de OpenFlights y arma el grafo
│   ├── horarios.py         # Malla horaria: salidas, duración y precio por ruta
│   ├── itinerarios.py      # Camino -> boletos concretos con horas y esperas
│   ├── servidor.py         # API con FastAPI
│   └── static/             # Frontend (dos pantallas + mapa Leaflet)
│       ├── index.html
│       ├── styles.css
│       └── app.js
├── data/
│   ├── airports.dat        # OpenFlights: aeropuertos
│   ├── airlines.dat        # OpenFlights: aerolíneas
│   └── routes.dat          # OpenFlights: rutas
├── mockup/
│   └── aerorutas.html      # Referencia visual aprobada (una sola página)
├── tests/
│   ├── test_algoritmos.py
│   ├── test_cargador_datos.py
│   ├── test_horarios.py
│   ├── test_api.py
│   └── e2e/test_e2e.py     # Playwright
├── requirements.txt        # Producción
├── requirements-dev.txt    # Desarrollo y pruebas
├── Dockerfile
├── render.yaml
└── README.md
```

---

## Requisitos

- Python 3.9 o superior.
- Conexión a internet: el mapa usa Leaflet y teselas de OpenStreetMap por CDN.

---

## Cómo correr en local

Desde la carpeta `TF/`:

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -r requirements.txt

cd app
uvicorn servidor:app --reload
```

Abrir en el navegador: **http://127.0.0.1:8000**

> El servidor se ejecuta **dentro de `app/`** porque `cargador_datos.py` busca
> los `.dat` en `../data`.

Para probar los algoritmos sin levantar el servidor:

```bash
python app/algoritmos.py       # autotest: BFS vs Dijkstra vs Bellman-Ford
python app/cargador_datos.py   # conteos del dataset + ruta de ejemplo
```

---

## Pruebas

```bash
pip install -r requirements-dev.txt
.venv/bin/playwright install chromium   # solo la primera vez (~100 MB)

pytest                                  # todo
pytest tests/e2e                        # solo navegador real
pytest -m "not e2e"                     # todo menos el navegador
```

**110 pruebas en verde**, en unos 16 segundos:

| Archivo | Pruebas | Qué cubre |
|---|---|---|
| `test_algoritmos.py` | 38 | Haversine, grafo, BFS, Dijkstra por tiempo/costo/distancia, Bellman-Ford y verificación por fuerza bruta en grafos aleatorios |
| `test_horarios.py` | 13 | Determinismo de la malla, ventana horaria, duración y precio, conexión mínima, totales del itinerario y deduplicación |
| `test_api.py` | 27 | Endpoints 200/404/422, contrato de `opciones`/`itinerarios`, estáticos y casos límite |
| `test_cargador_datos.py` | 7 | Parseo de los `.dat`, nulos `\N`, unión por ID |
| `e2e/test_e2e.py` | 25 | Navegador real: autocompletado, tres tarjetas, lista de boletos, boarding pass, validación, ida y vuelta, pasajeros, mobile |

La verificación por fuerza bruta enumera **todos los caminos simples** en grafos
aleatorios y comprueba que BFS devuelve el mínimo de tramos y que Dijkstra y
Bellman-Ford devuelven la mínima distancia.

---

## API

| Endpoint | Qué devuelve |
|---|---|
| `GET /health` | Estado del servidor y conteo de aeropuertos/rutas |
| `GET /api/estadisticas` | Totales del grafo |
| `GET /api/aeropuertos?q=LIM&limite=10` | Buscador para el autocompletado |
| `GET /api/ruta?origen=LIM&destino=BSB&hora=08:00` | Tres opciones con horario, todos los boletos del día y los puntos del mapa |
| `GET /api/ruta?origen=LIM&destino=BSB&hora=08:00&validar=true` | Agrega Bellman-Ford y la tabla de comparación |

`hora` es opcional (por defecto `08:00`) y fija desde cuándo se puede tomar el
primer vuelo. La portada expone un selector **"Salida desde"** que manda ese
parámetro; las salidas anteriores a esa hora aparecen al día siguiente, marcadas
con `+1`. La respuesta trae:

- `opciones.rapida` / `.barata` / `.menos_escalas`: el mejor itinerario de cada
  criterio, con `salida`, `llegada`, `espera_total_min`, `costo_total_usd`,
  `distancia_total_km`, `algoritmo` y `tiempo_ms`.
- `itinerarios`: hasta 20 boletos concretos ordenados por hora de salida.
- `bellman_ford`, `referencia_distancia`, `comparacion`: solo con `validar=true`.

`validar` es **opcional a propósito**: Bellman-Ford cuesta `O(V · E)` y no hace
falta para dibujar la pantalla. Medido en local con la API: **5.85 ms** sin
validar contra **42.47 ms** con validar, unas 7 veces más.

```bash
curl "http://127.0.0.1:8000/api/ruta?origen=LIM&destino=BSB&hora=08:00&validar=true"
```

---

## Modelo de tiempo y costo

El dataset **no trae** precios, horarios ni duración: solo origen, destino y
aerolínea. Por eso tiempo y costo son un **modelo declarado**, no datos reales.
Las constantes están en `app/algoritmos.py` y se pueden cambiar en un solo lugar.

```
tiempo_tramo = km / 850 km/h + 45 min de rodaje
tiempo_total = suma de tramos + 90 min por cada escala

costo_tramo  = 40 USD + km × 0.09 USD/km
```

Cada tramo lleva una variación determinística de ±8 % derivada de
`sha256(origen-destino)`, para que dos rutas del mismo largo no den idéntico.
Se usa `sha256` y no `hash()` porque el hash de Python cambia entre procesos.

### Malla horaria

Un camino no es todavía un vuelo: es una secuencia de aeropuertos. Para pasar de
camino a **boleto** hay una segunda capa, en `app/horarios.py`:

```
cantidad de salidas = 2 + sha256(aerolínea|origen|destino) % 3     → 2 a 4
salida_i            = repartida en la ventana 00:00 - 23:45
duración            = km / 850 km/h + 45 min de rodaje
precio              = costo_tramo × (1 ± 8 %)     distinto por salida
```

Todo sale del mismo `sha256`, así que la malla es **estable entre procesos y
entre despliegues**: el mismo vuelo aparece a la misma hora siempre. No es
aleatorio en tiempo de ejecución.

`app/itinerarios.py` combina la malla con el camino mediante un DFS sobre los
tramos (`O(F^L)`, con `F ≤ 4` salidas y `L` tramos) y descarta las conexiones
imposibles:

| Regla | Valor | Por qué |
|---|---|---|
| Conexión mínima | 45 min | bajar del avión y subir al siguiente |
| Conexión máxima | 8 h | más que eso es quedarse un día en el aeropuerto |
| Espera inicial máxima | 24 h | si ya no salen vuelos hoy, se toma el primero de mañana |

De ahí salen los boletos que muestra la pantalla, con **horas reales de salida y
llegada** y la espera real de cada escala. El `tiempo_total_min` del itinerario
es `vuelo + espera`, no el modelo de 90 min fijos: la malla puede encontrar una
conexión de 63 min, mejor que el supuesto del modelo estático.

> Los horarios y precios siguen siendo **sintéticos y deterministas**. El
> dataset no los trae. Lo que aporta la malla no es realismo de datos, sino que
> el problema pasa de "elegir un camino" a "elegir un boleto", que es donde los
> criterios tiempo/costo/escalas dejan de coincidir.

---

## Algoritmos

- **BFS** (`bfs_min_escalas`): recorre por niveles; en un grafo sin pesos el
  primer camino que llega al destino tiene la menor cantidad de aristas.
  **No mira kilómetros**, así que entre varias rutas con las mismas escalas
  devuelve la primera que encuentra.
- **Dijkstra** (`dijkstra_min_tiempo`, `dijkstra_min_costo`,
  `dijkstra_min_distancia`): cola de prioridad (`heapq`) sobre pesos positivos.
  Es el mismo algoritmo con tres funciones de peso distintas; el criterio se
  pasa como parámetro (`_dijkstra(origen, destino, peso, nombre)`).
- **Bellman-Ford** (`bellman_ford_min_tiempo`): relaja todas las aristas `V-1`
  veces, con **terminación temprana** cuando una pasada no cambia nada. Valida
  el camino de menor tiempo y además detecta ciclos negativos (que con tiempos
  positivos nunca ocurren, pero el algoritmo los reporta).

Los tres devuelven un `ResultadoRuta` con camino, distancia total, tramos,
escalas, tiempo y costo. BFS y Dijkstra además reportan cuántos nodos
visitaron; Bellman-Ford reporta **relajaciones** y pasadas, que es lo que
realmente mide su trabajo.

### Por qué el peso de tiempo ya incluye las escalas

`w_tiempo(arista) = tiempo de vuelo + 90 min`. Al sumar sobre un camino de `k`
tramos, `Σ(t + 90) − 90 = Σt + 90·(k − 1)`: los 90 min son costo de **nodo**,
no de arista. Por eso minimizar el peso de tiempo **también minimiza el número
de escalas**.

Medido sobre 37 pares origen-destino con ruta:

| Situación | Pares | % |
|---|---|---|
| Las tres opciones caen en la misma ruta | 23 | 62 % |
| "Menos escalas" es estrictamente peor que "más rápida" | 11 | 30 % |
| "Más barata" difiere de "más rápida" | 11 | 30 % |

Es decir: sobre el grafo estático, la tercera opción es casi siempre redundante.
Ese es exactamente el hueco que cierra la malla horaria: al elegir un **boleto**
y no un camino, la más rápida y la más barata pueden ser la misma ruta con
horarios distintos, y "menos escalas" puede ser un tercer vuelo real.

### Caso de referencia: LIM → BSB

| Algoritmo | Ruta | km | Tiempo | Costo | Trabajo |
|---|---|---|---|---|---|
| BFS | LIM → MIA → BSB | 10,026.55 | 888 min | $ 1,048.84 | 10 nodos |
| Dijkstra (tiempo) | LIM → GRU → BSB | 4,329.52 | 486 min | $ 470.25 | 218 nodos |
| Bellman-Ford | LIM → GRU → BSB | 4,329.52 | 486 min | $ 470.25 | 7,338 relajaciones en 6 pasadas |

Los dos caminos tienen **la misma cantidad de escalas**, pero difieren en
**5,697.03 km**. Es el ejemplo que mejor muestra que BFS y Dijkstra no son
intercambiables: optimizan cosas distintas.

### Donde "menos escalas" pierde: BKI → BIK

| Opción | Ruta | Escalas | km | Tiempo |
|---|---|---|---|---|
| Menos escalas (BFS) | BKI → CGK → DJJ → BIK | 2 | 5,986.5 | 910 min |
| Más rápida (Dijkstra) | BKI → TWU → TRK → UPG → BIK | 3 | 3,264.4 | 902 min |

La opción con **menos escalas es 8 minutos más lenta** y recorre **2,722 km más**:
el grafo no tiene pesos para BFS, así que un tramo largo y otro corto le cuestan
lo mismo. Es el contraejemplo que justifica ofrecer los tres criterios.

### Las tres opciones sobre boletos reales: LIM → MAD

| Opción | Ruta | Salida → Llegada | Duración | Precio |
|---|---|---|---|---|
| Más rápida | LIM → MAD | 23:01 → 10:58 | 11 h 57 | $ 894.65 |
| Más barata | LIM → CCS → MAD | 20:46 → 10:33 | 13 h 47 | $ 879.79 |
| Menos escalas | LIM → MAD | 23:01 → 10:58 | 11 h 57 | $ 894.65 |

Aquí sí hay trade-off real: la más barata **ahorra $ 14.86** pero tarda
**1 h 50 más** y hace una escala en Caracas. Y "menos escalas" coincide con la
más rápida, que es honesto: el vuelo directo es ambas cosas.

---

## Datos y limitaciones

- Dataset: **OpenFlights** (`airports.dat`, `airlines.dat`, `routes.dat`).
- **6,072 aeropuertos**, **36,707 rutas únicas**, **6,162 aerolíneas**
  (muy por encima del mínimo de 1,500 nodos del curso). De los 6,072, solo
  **3,178 tienen vuelos de salida**: el resto son nodos aislados o solo destino.
- Unión aerolínea ↔ ruta **por ID numérico**, no por código IATA.
- Pesos = distancia real en km por **Haversine**.
- Limitaciones a declarar: el dataset es una fotografía histórica (no vuelos en
  tiempo real). **Horarios y precios son sintéticos y deterministas**, no datos
  de mercado: el dataset no los trae. La malla se repite igual todos los días
  (no hay calendario ni estacionalidad) y no modela capacidad ni overbooking.
- Se evaluó usar una API real (Amadeus Self-Service) y se descartó: el entorno
  de pruebas devuelve datos cacheados, no cubre low-cost ni varias aerolíneas
  mayores, y —lo decisivo— si la API arma el itinerario, **los algoritmos dejan
  de calcular**. El objeto del TF es el cálculo, no el consumo de un servicio.

---

## Desplegar en Render

### Opción A — Blueprint

1. Subir el repo a GitHub.
2. Render → **New → Blueprint** → elegir el repo. `render.yaml` crea el servicio
   Docker automáticamente.

### Opción B — Manual

1. Render → **New → Web Service** → conectar el repo.
2. Runtime: **Docker** (Render detecta el `Dockerfile`).
3. **Create Web Service**.

> ⚠️ El plan gratuito **duerme** el servicio tras unos minutos sin uso. La
> primera visita puede tardar **30–60 segundos**. Antes de la exposición, abrir
> la URL unos minutos antes para precalentarla.

---

## Autores

- Daniel Kevin Rodriguez Espinoza — U20221b150
- Alfaro Auris Rodrigo Sebastián — U202424566
- Ramos Cusinga Renzo Silvester

Curso: 1ACC0184 Complejidad Algorítmica — UPC 2026-20
