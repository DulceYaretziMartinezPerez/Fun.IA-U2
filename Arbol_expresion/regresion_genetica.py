#!/usr/bin/env python3
"""
Regresión simbólica con algoritmo genético (hecho a mano).

Busca una ecuación f(x) que reproduzca los puntos de un CSV externo
(fila 1 = encabezado; desde la fila 2: x en la columna A, y en la B).

Solo se importa tkinter (la ventana). No se usa math, cmath, random, ast ni csv:
las funciones matemáticas, el generador aleatorio, la lectura/escritura de CSV,
el algoritmo genético y las métricas están escritos aquí.

Aptitud = NMSE = sum|y - y_hat|^2 / sum|y|^2   (menor es mejor)
Cruce con recuperación de seguridad; mutación con probabilidad dada en la UI.
Métodos de mutación (uno al azar): hojas, nodos internos, switching, rama nueva.
"""

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

# ======================================================================
# Constantes y matemáticas escritas a mano
# ======================================================================
PI = 3.141592653589793
E = 2.718281828459045
LN2 = 0.6931471805599453
LN10 = 2.302585092994046
INF = float("inf")


class ErrorDominio(Exception):
    """Operación no definida (raíz de negativo, log(0), división entre 0...)."""


def piso(v):
    n = int(v)
    return n - 1 if v < n else n


def techo(v):
    n = int(v)
    return n + 1 if v > n else n


def f_sqrt(x):
    if x < 0:
        raise ErrorDominio("sqrt")
    if x == 0:
        return 0.0
    escala = 1.0
    while x > 1e16:
        x *= 1e-16
        escala *= 1e8
    while x < 1e-16:
        x *= 1e16
        escala *= 1e-8
    g = x if x > 1 else 1.0
    for _ in range(100):                      # método de Newton
        n = 0.5 * (g + x / g)
        if abs(n - g) <= 1e-16 * n:
            g = n
            break
        g = n
    return g * escala


def f_exp(x):
    if x > 709.0:
        raise ErrorDominio("exp")
    if x < -745.0:
        return 0.0
    n = int(x / LN2 + (0.5 if x >= 0 else -0.5))
    r = x - n * LN2
    t = s = 1.0
    for k in range(1, 20):                    # serie de Taylor
        t *= r / k
        s += t
    return s * 2.0 ** n


def f_ln(x):
    if x <= 0:
        raise ErrorDominio("log")
    k = 0
    while x > 1.5:
        x *= 0.5
        k += 1
    while x < 0.75:
        x *= 2.0
        k -= 1
    z = (x - 1) / (x + 1)                     # ln x = 2 atanh((x-1)/(x+1))
    z2, t, s = z * z, z, 0.0
    for j in range(1, 40, 2):
        s += t / j
        t *= z2
    return 2 * s + k * LN2


def f_log10(x):
    return f_ln(x) / LN10


def _reducir(x):
    if x != x or abs(x) > 1e9:
        raise ErrorDominio("trig")
    k = int(x / (2 * PI) + (0.5 if x >= 0 else -0.5))
    return x - k * 2 * PI


def f_sin(x):
    r = _reducir(x)
    r2, t, s = r * r, r, r
    for k in range(1, 16):
        t *= -r2 / ((2 * k) * (2 * k + 1))
        s += t
    return s


def f_cos(x):
    r = _reducir(x)
    r2, t, s = r * r, 1.0, 1.0
    for k in range(1, 16):
        t *= -r2 / ((2 * k - 1) * (2 * k))
        s += t
    return s


def f_tan(x):
    c = f_cos(x)
    if abs(c) < 1e-9:
        raise ErrorDominio("tan")
    return f_sin(x) / c


def f_atan(x):
    if x < 0:
        return -f_atan(-x)
    inv = x > 1
    if inv:
        x = 1.0 / x
    x = x / (1.0 + f_sqrt(1.0 + x * x))       # atan x = 2 atan(x / (1 + sqrt(1+x^2)))
    x = x / (1.0 + f_sqrt(1.0 + x * x))
    x2, t, s = x * x, x, 0.0
    for m in range(15):
        s += t / (2 * m + 1)
        t *= -x2
    s *= 4.0
    return PI / 2 - s if inv else s


def f_asin(x):
    if abs(x) > 1:
        raise ErrorDominio("asin")
    if x == 1:
        return PI / 2
    if x == -1:
        return -PI / 2
    return f_atan(x / f_sqrt(1 - x * x))


def f_acos(x):
    return PI / 2 - f_asin(x)


def f_pow(a, b):
    try:
        r = a ** b
    except (ZeroDivisionError, OverflowError):
        raise ErrorDominio("pow")
    if isinstance(r, complex):                # base negativa con exponente fraccionario
        raise ErrorDominio("pow")
    return r


UNARIAS = {"sin": f_sin, "cos": f_cos, "tan": f_tan, "asin": f_asin,
           "acos": f_acos, "atan": f_atan, "sqrt": f_sqrt, "exp": f_exp,
           "log": f_ln, "log10": f_log10, "abs": abs}
BINARIAS = ["+", "-", "*", "/", "**"]         # biblioteca de operadores del AG
LISTA_UNARIAS = list(UNARIAS)
ENTORNO = {"__builtins__": {}, "pw": f_pow}
for _k, _fn in UNARIAS.items():
    ENTORNO["f_" + _k] = _fn


# ======================================================================
# Generador de números aleatorios (xorshift64*), sin la biblioteca random
# ======================================================================
_M64 = (1 << 64) - 1


class Aleatorio:
    def __init__(self, semilla):
        self.s = ((semilla * 6364136223846793005 + 1442695040888963407) & _M64) \
            or 88172645463325252
        for _ in range(10):
            self.u64()

    def u64(self):
        x = self.s
        x ^= x >> 12
        x ^= (x << 25) & _M64
        x ^= x >> 27
        self.s = x
        return (x * 2685821657736338717) & _M64

    def random(self):
        return (self.u64() >> 11) / 9007199254740992.0

    def randint(self, a, b):
        return a + int(self.random() * (b - a + 1))

    def uniform(self, a, b):
        return a + (b - a) * self.random()

    def choice(self, seq):
        return seq[int(self.random() * len(seq))]

    def gauss(self):                          # aprox. normal (suma de 12 uniformes)
        return sum(self.random() for _ in range(12)) - 6.0


# ======================================================================
# Árbol de expresión
# ======================================================================
class Nodo:
    __slots__ = ("valor", "hijos")

    def __init__(self, valor, hijos=None):
        self.valor = valor                    # "x", operador, función o constante (float)
        self.hijos = hijos or []

    def es_hoja(self):
        return not self.hijos


def copiar(n):
    return Nodo(n.valor, [copiar(h) for h in n.hijos])


def tamano(n):
    return 1 + sum(tamano(h) for h in n.hijos)


def profundidad(n):
    return 0 if not n.hijos else 1 + max(profundidad(h) for h in n.hijos)


def listar(n, padre=None, idx=0, prof=0, out=None):
    """Lista en pre-order de tuplas (nodo, padre, índice_en_padre, profundidad)."""
    if out is None:
        out = []
    out.append((n, padre, idx, prof))
    for i, h in enumerate(n.hijos):
        listar(h, n, i, prof + 1, out)
    return out


def reemplazar(raiz, padre, idx, nuevo):
    if padre is None:
        return nuevo
    padre.hijos[idx] = nuevo
    return raiz


def fmt(v):
    t = f"{v:.6g}"
    return f"({t})" if v < 0 else t


def etiqueta(n):
    return fmt(n.valor) if isinstance(n.valor, float) else n.valor


def a_texto(n, py=False):
    """Expresión como texto. py=True devuelve código evaluable por compilar()."""
    v = n.valor
    if n.es_hoja():
        if isinstance(v, float):
            return f"({v!r})" if py else fmt(v)
        return v
    if v in UNARIAS:
        return f"{'f_' if py else ''}{v}({a_texto(n.hijos[0], py)})"
    a, b = a_texto(n.hijos[0], py), a_texto(n.hijos[1], py)
    if v == "**" and py:
        return f"pw({a}, {b})"
    return f"({a} {v} {b})"


def texto_final(n):
    t = a_texto(n)
    return t[1:-1] if len(n.hijos) == 2 else t


def compilar(n):
    return eval("lambda x: " + a_texto(n, True), ENTORNO)


def preorden(n):
    yield n
    for h in n.hijos:
        yield from preorden(h)


# ---------------------------------------------------------------- generación
def constante(R):
    if R.random() < 0.15:
        return float(R.randint(-5, 9))
    return round(R.uniform(-10, 10), 2)


def hoja_aleatoria(R):
    return Nodo("x") if R.random() < 0.6 else Nodo(constante(R))


def arbol_aleatorio(R, prof, lleno):
    if prof == 0 or (not lleno and R.random() < 0.3):
        return hoja_aleatoria(R)
    if R.random() < 0.6:
        op = R.choice(BINARIAS)
        izq = arbol_aleatorio(R, prof - 1, lleno)
        if op == "**" and R.random() < 0.7:
            der = Nodo(float(R.choice([2, 3, 4, 0.5])))
        else:
            der = arbol_aleatorio(R, prof - 1, lleno)
        return Nodo(op, [izq, der])
    return Nodo(R.choice(LISTA_UNARIAS), [arbol_aleatorio(R, prof - 1, lleno)])


# ---------------------------------------------------------------- mutaciones
def mut_hojas(raiz, R, pmax):
    n = R.choice([t[0] for t in listar(raiz) if t[0].es_hoja()])
    if n.valor == "x":
        n.valor = constante(R)
    elif R.random() < 0.3:
        n.valor = "x"
    else:
        n.valor = round(n.valor + R.gauss() * (1 + abs(n.valor) * 0.2), 4)
    return raiz


def mut_nodos(raiz, R, pmax):
    internos = [t[0] for t in listar(raiz) if not t[0].es_hoja()]
    if not internos:
        return None
    n = R.choice(internos)
    lista = BINARIAS if len(n.hijos) == 2 else LISTA_UNARIAS
    n.valor = R.choice([o for o in lista if o != n.valor])
    return raiz


def mut_switching(raiz, R, pmax):
    """Intercambia las dos ramas de un nodo no conmutativo (-, /, **)."""
    cand = [t[0] for t in listar(raiz) if t[0].valor in ("-", "/", "**")]
    if not cand:
        return None
    R.choice(cand).hijos.reverse()
    return raiz


def mut_rama(raiz, R, pmax):
    n, padre, idx, prof = R.choice(listar(raiz))
    d = min(3, pmax - prof)
    nuevo = arbol_aleatorio(R, R.randint(0, d) if d > 0 else 0, R.random() < 0.5)
    return reemplazar(raiz, padre, idx, nuevo)


METODOS = [("hojas", mut_hojas), ("nodos internos", mut_nodos),
           ("switching", mut_switching), ("rama nueva", mut_rama)]


def mutar(arbol, R, pmax):
    """Elige un método de mutación al azar. Devuelve (nuevo_árbol, nombre)."""
    for _ in range(6):
        nombre, fn = R.choice(METODOS)
        r = fn(copiar(arbol), R, pmax)
        if r is not None:
            return r, nombre
    return None, ""


def cruzar(a, b, R):
    """Intercambio de subárboles (90% de las veces en un nodo interno)."""
    def punto(lista):
        ints = [t for t in lista if not t[0].es_hoja()]
        return R.choice(ints) if ints and R.random() < 0.9 else R.choice(lista)
    hijo = copiar(a)
    _, padre, idx, _ = punto(listar(hijo))
    sub = copiar(punto(listar(b))[0])
    return reemplazar(hijo, padre, idx, sub)


# ======================================================================
# Aptitud y métricas
# ======================================================================
COEF_TAMANO = 0.0002                          # penalización leve por árbol grande
PC = 0.9                                      # probabilidad de cruce
ELITE = 2


def nmse_de(ys, yh):
    sse = sum((a - b) * (a - b) for a, b in zip(ys, yh))
    den = sum(a * a for a in ys)
    return sse / den if den > 0 else sse


def predecir(f, xs):
    """Evalúa f en cada x. Devuelve None si algún valor no está definido."""
    out = []
    try:
        for x in xs:
            v = f(x)
            if v != v or v == INF or v == -INF:
                return None
            out.append(v)
    except (ErrorDominio, ZeroDivisionError, OverflowError, ValueError, TypeError):
        return None
    return out


def evaluar_arbol(arbol, xs, ys):
    """(nmse, aptitud) o None si el árbol no es válido sobre los datos."""
    try:
        f = compilar(arbol)
    except (SyntaxError, RecursionError, MemoryError):
        return None
    yh = predecir(f, xs)
    if yh is None:
        return None
    nmse = nmse_de(ys, yh)
    if nmse != nmse or nmse == INF:
        return None
    return nmse, nmse + COEF_TAMANO * tamano(arbol)


def metricas(ys, yh):
    n = len(ys)
    ybar = sum(ys) / n
    sse = sum((a - b) * (a - b) for a, b in zip(ys, yh))
    sst = sum((a - ybar) * (a - ybar) for a in ys)
    ener = sum(a * a for a in ys)
    mse = sse / n
    return {"n": n, "ybar": ybar, "mse": mse, "rmse": f_sqrt(mse),
            "r2": None if sst == 0 else 1 - sse / sst,
            "nmse": None if ener == 0 else sse / ener}


# ======================================================================
# Algoritmo genético
# ======================================================================
class Individuo:
    __slots__ = ("arbol", "nmse", "aptitud")

    def __init__(self, arbol, nmse, aptitud):
        self.arbol, self.nmse, self.aptitud = arbol, nmse, aptitud


class AG:
    def __init__(self, R, xs, ys, n, pmut, pmax):
        self.R, self.xs, self.ys = R, xs, ys
        self.n, self.pmut, self.pmax = n, pmut, pmax
        self.gen = 0
        self.recuperaciones = 0
        self.stats = {nombre: 0 for nombre, _ in METODOS}
        self.pob = self._inicial()
        self.mejor = min(self.pob, key=lambda i: i.aptitud)
        self.hist = [self.mejor.nmse]

    def _nuevo(self, arbol):
        r = evaluar_arbol(arbol, self.xs, self.ys)
        return Individuo(arbol, *r) if r else None

    def _inicial(self):                       # ramped half-and-half, solo árboles válidos
        pob, intentos = [], 0
        while len(pob) < self.n and intentos < self.n * 80:
            d = 2 + intentos % (self.pmax - 1)
            ind = self._nuevo(arbol_aleatorio(self.R, d, intentos % 2 == 0))
            intentos += 1
            if ind:
                pob.append(ind)
        while len(pob) < self.n:
            pob.append(self._nuevo(Nodo("x")))
        return pob

    def _torneo(self, k=3):
        return min((self.R.choice(self.pob) for _ in range(k)),
                   key=lambda i: i.aptitud)

    def _cruce_seguro(self, a, b):
        """Si el hijo es demasiado profundo o no evaluable, reintenta; si no se
        logra, se recupera una copia del mejor de los dos padres."""
        for _ in range(10):
            h = cruzar(a.arbol, b.arbol, self.R)
            if profundidad(h) > self.pmax:
                continue
            ind = self._nuevo(h)
            if ind:
                return ind
        self.recuperaciones += 1
        return a if a.aptitud <= b.aptitud else b

    def _mutar_seguro(self, ind):
        for _ in range(10):
            m, nombre = mutar(ind.arbol, self.R, self.pmax)
            if m is None or profundidad(m) > self.pmax:
                continue
            nuevo = self._nuevo(m)
            if nuevo:
                self.stats[nombre] += 1
                return nuevo
        return ind                            # recuperación: se conserva sin mutar

    def generacion(self):
        R = self.R
        orden = sorted(self.pob, key=lambda i: i.aptitud)
        nueva = orden[:ELITE]
        while len(nueva) < self.n:
            a, b = self._torneo(), self._torneo()
            hijo = self._cruce_seguro(a, b) if R.random() < PC else a
            if R.random() < self.pmut:
                hijo = self._mutar_seguro(hijo)
            nueva.append(hijo)
        self.pob = nueva
        self.gen += 1
        self.mejor = min(nueva, key=lambda i: i.aptitud)
        self.hist.append(self.mejor.nmse)


# ======================================================================
# CSV escrito a mano (fila 1 = encabezado; A = x, B = y)
# ======================================================================
def leer_csv(ruta):
    with open(ruta, encoding="utf-8-sig") as f:
        lineas = [l for l in f.read().splitlines() if l.strip()]
    if len(lineas) < 2:
        raise ValueError("El CSV necesita un encabezado y al menos una fila de datos.")
    delim = next((d for d in (";", "\t", ",") if d in lineas[0]), None) \
        or max(",;\t", key=lambda d: lineas[1].count(d))
    if lineas[1].count(delim) == 0:
        raise ValueError("No encontré las columnas A y B (separador , ; o tabulador).")
    pares, malas = [], 0
    for l in lineas[1:]:
        p = l.split(delim)
        try:
            x = float(p[0].strip().strip('"').replace(",", ".").replace("−", "-"))
            y = float(p[1].strip().strip('"').replace(",", ".").replace("−", "-"))
            if x != x or y != y or abs(x) == INF or abs(y) == INF:
                raise ValueError
            pares.append((x, y))
        except (ValueError, IndexError):
            malas += 1
    if len(pares) < 3:
        raise ValueError("Se necesitan al menos 3 pares (x, y) válidos desde la fila 2.")
    pares.sort()
    return [p[0] for p in pares], [p[1] for p in pares], malas


def escribir_csv(ruta, xs, ys):
    lineas = ["x,y"] + [f"{x:.10g},{y:.10g}" for x, y in zip(xs, ys)]
    with open(ruta, "w", newline="", encoding="utf-8-sig") as f:
        f.write("\n".join(lineas) + "\n")


# ======================================================================
# Dibujo (marcas de ejes, posiciones del árbol)
# ======================================================================
def marcas(lo, hi, objetivo=8):
    rango = hi - lo
    if rango <= 0:
        return [lo]
    bruto = rango / objetivo
    mag = 1.0
    while bruto >= 10 * mag:
        mag *= 10
    while bruto < mag:
        mag /= 10
    paso = mag
    for m in (1, 2, 5, 10):
        if bruto <= m * mag:
            paso = m * mag
            break
    return [round(k * paso, 10)
            for k in range(techo(lo / paso - 1e-9), piso(hi / paso + 1e-9) + 1)]


def rango_con_margen(vals):
    lo, hi = min(vals), max(vals)
    if hi - lo < 1e-12:
        lo, hi = lo - 1, hi + 1
    pad = (hi - lo) * 0.08
    return lo - pad, hi + pad


def dibujar_ejes(c, w, h, xmin, xmax, ymin, ymax):
    izq, der, sup, inf = 64, 20, 16, 34
    ancho, alto = w - izq - der, h - sup - inf

    def px(x):
        return izq + (x - xmin) / (xmax - xmin) * ancho

    def py(y):
        return sup + (ymax - y) / (ymax - ymin) * alto

    for t in marcas(xmin, xmax):
        c.create_line(px(t), sup, px(t), sup + alto, fill="#e8e8e8")
        c.create_text(px(t), sup + alto + 12, text=f"{t:g}", font=("Segoe UI", 8))
    for t in marcas(ymin, ymax):
        c.create_line(izq, py(t), izq + ancho, py(t), fill="#e8e8e8")
        c.create_text(izq - 6, py(t), text=f"{t:g}", anchor="e", font=("Segoe UI", 8))
    c.create_rectangle(izq, sup, izq + ancho, sup + alto, outline="#999")
    if ymin < 0 < ymax:
        c.create_line(izq, py(0), izq + ancho, py(0), fill="#444", width=2)
    if xmin < 0 < xmax:
        c.create_line(px(0), sup, px(0), sup + alto, fill="#444", width=2)
    return px, py


def posiciones(raiz):
    pos, sig = {}, [0]

    def rec(n, nivel):
        if n.es_hoja():
            x = sig[0]
            sig[0] += 1
        else:
            xs = [rec(h, nivel + 1) for h in n.hijos]
            x = sum(xs) / len(xs)
        pos[id(n)] = (x, nivel)
        return x

    rec(raiz, 0)
    return pos


# ======================================================================
# Interfaz
# ======================================================================
COLOR_OP, COLOR_HOJA = "#cfe8ff", "#d9f2d9"
COLOR_PUNTOS, COLOR_CURVA = "#ef6c00", "#1565c0"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Regresión simbólica con algoritmo genético — sin librerías")
        self.geometry("1120x820")
        self.minsize(820, 600)
        self.datos = None                     # (xs, ys) completos, ordenados por x
        self.ga = None
        self.corriendo = False
        self.f_mejor = None
        self.met = None
        self._mejor_visto = None
        self.max_gen = 0
        self._ui()

    # ------------------------------------------------------------ widgets
    def _ui(self):
        top = ttk.Frame(self, padding=(10, 8, 10, 2))
        top.pack(fill="x")
        ttk.Button(top, text="📂 Cargar CSV (A = x, B = y)",
                   command=self.cargar).pack(side="left")
        self.lbl_archivo = ttk.Label(top, text="(sin archivo)", foreground="#555")
        self.lbl_archivo.pack(side="left", padx=10)

        par = ttk.Frame(self, padding=(10, 2))
        par.pack(fill="x")
        self.v = {}
        for clave, texto, ini in (("pob", "Población", "100"), ("gen", "Generaciones", "200"),
                                  ("mut", "Prob. mutación (0-1)", "0.2"),
                                  ("prof", "Prof. máx", "6"), ("mue", "Muestras", "100"),
                                  ("sem", "Semilla (opc.)", "")):
            ttk.Label(par, text=texto).pack(side="left", padx=(8, 2))
            self.v[clave] = tk.StringVar(value=ini)
            ttk.Entry(par, textvariable=self.v[clave], width=7).pack(side="left")

        acc = ttk.Frame(self, padding=(10, 6))
        acc.pack(fill="x")
        self.b_ini = ttk.Button(acc, text="▶ Iniciar", command=self.iniciar)
        self.b_ini.pack(side="left")
        self.b_det = ttk.Button(acc, text="⏹ Detener", command=self.detener, state="disabled")
        self.b_det.pack(side="left", padx=6)
        ttk.Button(acc, text="💾 Exportar ajuste (x,y)",
                   command=self.exportar).pack(side="left")

        self.estado = tk.Label(self, text="Carga un CSV y pulsa Iniciar.", anchor="w",
                               padx=10, font=("Segoe UI", 10, "bold"), fg="#333")
        self.estado.pack(fill="x")

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=10, pady=(4, 0))
        self.c_aj = self._tab("📈 Ajuste")
        self.c_ev = self._tab("📉 Evolución (log10 NMSE)")
        marco = ttk.Frame(self.nb)
        self.nb.add(marco, text="🌳 Mejor árbol")
        self.c_ar = tk.Canvas(marco, bg="white", highlightthickness=0)
        sx = ttk.Scrollbar(marco, orient="horizontal", command=self.c_ar.xview)
        sy = ttk.Scrollbar(marco, orient="vertical", command=self.c_ar.yview)
        self.c_ar.configure(xscrollcommand=sx.set, yscrollcommand=sy.set)
        self.c_ar.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        marco.rowconfigure(0, weight=1)
        marco.columnconfigure(0, weight=1)
        self.nb.bind("<<NotebookTabChanged>>", lambda e: self._refrescar())

        inf = ttk.LabelFrame(self, text="Mejor ecuación", padding=6)
        inf.pack(fill="x", padx=10, pady=(6, 0))
        self.txt = tk.Text(inf, height=4, wrap="word", font=("Consolas", 11), state="disabled")
        self.txt.pack(fill="x")
        self.lbl_met = tk.Label(self, text="", anchor="w", justify="left", padx=10,
                                font=("Consolas", 10), fg="#7a3e00")
        self.lbl_met.pack(fill="x", pady=(2, 8))

    def _tab(self, titulo):
        c = tk.Canvas(self.nb, bg="white", highlightthickness=0)
        self.nb.add(c, text=titulo)
        c.bind("<Configure>", lambda e: self._refrescar())
        return c

    def _estado(self, texto, error=False):
        self.estado.configure(text=texto, fg="#b00020" if error else "#1b6e2f")

    # --------------------------------------------------------------- datos
    def cargar(self):
        ruta = filedialog.askopenfilename(
            title="CSV de referencia", filetypes=[("CSV", "*.csv"), ("Todos", "*.*")])
        if not ruta:
            return
        try:
            xs, ys, malas = leer_csv(ruta)
        except (OSError, UnicodeDecodeError, ValueError) as err:
            messagebox.showerror("Cargar CSV", str(err))
            return
        self.datos = (xs, ys)
        self.lbl_archivo.configure(
            text=f"{ruta.replace(chr(92), '/').split('/')[-1]}: {len(xs)} puntos"
                 + (f" ({malas} filas inválidas omitidas)" if malas else ""))
        self.ga = None
        self.f_mejor = None
        self._estado("CSV cargado. Ajusta los parámetros y pulsa Iniciar.")
        self._refrescar()

    def _parametros(self):
        def ent(clave, nombre, lo, hi):
            try:
                v = int(self.v[clave].get().strip())
            except ValueError:
                raise ValueError(f"'{nombre}' debe ser un entero.")
            if not lo <= v <= hi:
                raise ValueError(f"'{nombre}' debe estar entre {lo} y {hi}.")
            return v
        pob = ent("pob", "Población", 10, 2000)
        gen = ent("gen", "Generaciones", 1, 100000)
        prof = ent("prof", "Prof. máx", 2, 10)
        mue = ent("mue", "Muestras", 5, 100000)
        try:
            pm = float(self.v["mut"].get().strip().replace(",", "."))
        except ValueError:
            raise ValueError("'Prob. mutación' debe ser un número entre 0 y 1.")
        if not 0 <= pm <= 1:
            raise ValueError("'Prob. mutación' debe estar entre 0 y 1.")
        s = self.v["sem"].get().strip()
        try:
            sem = int(s) if s else id(object()) ^ (id(Aleatorio) << 7)
        except ValueError:
            raise ValueError("La semilla debe ser un entero (o déjala vacía).")
        return pob, gen, pm, prof, mue, sem

    # --------------------------------------------------------------- control
    def iniciar(self):
        if self.corriendo:
            return
        if not self.datos:
            self._estado("⚠ Primero carga un CSV (x en la columna A, y en la B).", True)
            return
        try:
            pob, gen, pm, prof, mue, sem = self._parametros()
        except ValueError as err:
            self._estado("⚠ " + str(err), True)
            return
        xs, ys = self.datos
        n = len(xs)
        idx = list(range(n)) if n <= mue else [int(i * n / mue) for i in range(mue)]
        self.max_gen = gen
        self._estado("Inicializando población…")
        self.update_idletasks()
        self.ga = AG(Aleatorio(sem), [xs[i] for i in idx], [ys[i] for i in idx], pob, pm, prof)
        self._mejor_visto = None
        self.corriendo = True
        self.b_ini.configure(state="disabled")
        self.b_det.configure(state="normal")
        self._actualizar_mejor()
        self.after(1, self._paso)

    def detener(self):
        self._terminar("Detenido")

    def _terminar(self, motivo):
        self.corriendo = False
        self.b_ini.configure(state="normal")
        self.b_det.configure(state="disabled")
        g = self.ga
        self._estado(f"{motivo} en la generación {g.gen}. Mejor NMSE (muestra) = "
                     f"{g.mejor.nmse:.6g}")

    def _paso(self):
        if not self.corriendo:
            return
        g = self.ga
        g.generacion()
        if g.mejor is not self._mejor_visto:
            self._actualizar_mejor()
        mut = ", ".join(f"{k} {v}" for k, v in g.stats.items())
        self._estado(f"Generación {g.gen}/{self.max_gen}   NMSE (muestra) = {g.mejor.nmse:.6g}"
                     f"   recuperaciones de cruce: {g.recuperaciones}   mutaciones: {mut}")
        self._refrescar()
        if g.gen >= self.max_gen:
            self._terminar("Terminado")
        elif g.mejor.nmse < 1e-10:
            self._terminar("Solución exacta encontrada")
        else:
            self.after(1, self._paso)

    def _actualizar_mejor(self):
        b = self.ga.mejor
        self._mejor_visto = b
        self.f_mejor = compilar(b.arbol)
        xs, ys = self.datos
        yh = predecir(self.f_mejor, xs)
        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", "f(x) = " + texto_final(b.arbol) + "\n\nPre-order: "
                        + " ".join(etiqueta(n) for n in preorden(b.arbol)))
        self.txt.configure(state="disabled")
        if yh is None:
            self.met = None
            self.lbl_met.configure(text="")
            return
        m = self.met = metricas(ys, yh)

        def g(v):
            return "no definido" if v is None else f"{v:.6g}"
        self.lbl_met.configure(text=(
            f"Métricas con los {m['n']} puntos del CSV (y = CSV, ŷ = f(x)):\n"
            f"ȳ = {g(m['ybar'])}   MSE = {g(m['mse'])}   RMSE = {g(m['rmse'])}   "
            f"R² = {g(m['r2'])}   NMSE = {g(m['nmse'])}   nodos = {tamano(b.arbol)}"))

    def exportar(self):
        if not (self.datos and self.f_mejor):
            messagebox.showwarning("Exportar", "Primero ejecuta el algoritmo.")
            return
        xs, _ = self.datos
        yh = predecir(self.f_mejor, xs)
        if yh is None:
            messagebox.showwarning("Exportar", "La mejor ecuación no está definida en todos los x.")
            return
        ruta = filedialog.asksaveasfilename(
            title="Guardar ajuste", defaultextension=".csv",
            initialfile="ajuste_ag.csv", filetypes=[("CSV", "*.csv")])
        if not ruta:
            return
        try:
            escribir_csv(ruta, xs, yh)
        except OSError as err:
            messagebox.showerror("Exportar", f"No se pudo guardar:\n{err}")
            return
        self._estado(f"✔ {len(xs)} puntos exportados a {ruta}")

    # --------------------------------------------------------------- dibujo
    def _refrescar(self):
        i = self.nb.index(self.nb.select())
        (self._dib_ajuste, self._dib_evol, self._dib_arbol)[i]()

    def _dib_ajuste(self):
        c = self.c_aj
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if not self.datos or w < 140 or h < 140:
            return
        xs, ys = self.datos
        xmin, xmax = xs[0], xs[-1]
        if xmax - xmin < 1e-12:
            xmin, xmax = xmin - 1, xmax + 1
        ymin, ymax = rango_con_margen(ys)
        span = ymax - ymin
        px, py = dibujar_ejes(c, w, h, xmin, xmax, ymin, ymax)
        paso = max(1, len(xs) // 1500)
        for x, y in list(zip(xs, ys))[::paso]:
            X, Y = px(x), py(y)
            c.create_oval(X - 2, Y - 2, X + 2, Y + 2, fill=COLOR_PUNTOS, outline="")
        if self.f_mejor:                      # curva de la mejor ecuación
            seg = []
            for i in range(400):
                x = xmin + (xmax - xmin) * i / 399
                try:
                    y = self.f_mejor(x)
                    ok = y == y and ymin - span < y < ymax + span
                except (ErrorDominio, ZeroDivisionError, OverflowError, ValueError, TypeError):
                    ok = False
                if ok:
                    seg.append((px(x), py(y)))
                    continue
                if len(seg) > 1:
                    c.create_line(*[v for p in seg for v in p], fill=COLOR_CURVA, width=2)
                seg = []
            if len(seg) > 1:
                c.create_line(*[v for p in seg for v in p], fill=COLOR_CURVA, width=2)
        c.create_text(70, 10, anchor="w", font=("Segoe UI", 9), fill=COLOR_PUNTOS,
                      text="● puntos del CSV")
        c.create_text(190, 10, anchor="w", font=("Segoe UI", 9), fill=COLOR_CURVA,
                      text="— mejor ecuación")

    def _dib_evol(self):
        c = self.c_ev
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if not self.ga or w < 140 or h < 140:
            return
        hist = self.ga.hist
        vals = [f_log10(v if v > 1e-16 else 1e-16) for v in hist]
        ymin, ymax = rango_con_margen(vals)
        xmax = max(len(hist) - 1, 1)
        px, py = dibujar_ejes(c, w, h, 0, xmax, ymin, ymax)
        pts = [(px(i), py(v)) for i, v in enumerate(vals)]
        if len(pts) > 1:
            c.create_line(*[v for p in pts for v in p], fill=COLOR_CURVA, width=2)
        else:
            c.create_oval(pts[0][0] - 3, pts[0][1] - 3, pts[0][0] + 3, pts[0][1] + 3,
                          fill=COLOR_CURVA)
        c.create_text(70, 10, anchor="w", font=("Segoe UI", 9),
                      text="eje x: generación    eje y: log10(NMSE) del mejor")

    def _dib_arbol(self):
        c = self.c_ar
        c.delete("all")
        if not self.ga:
            return
        raiz = self.ga.mejor.arbol
        pos = posiciones(raiz)
        r, ex, ey, m = 22, 74, 84, 50

        def xy(n):
            col, niv = pos[id(n)]
            return m + col * ex, m + niv * ey
        nodos = list(preorden(raiz))
        for n in nodos:
            x0, y0 = xy(n)
            for hh in n.hijos:
                x1, y1 = xy(hh)
                c.create_line(x0, y0, x1, y1, fill="#888", width=2)
        for i, n in enumerate(nodos, start=1):
            x, y = xy(n)
            c.create_oval(x - r, y - r, x + r, y + r, outline="black", width=2,
                          fill=COLOR_HOJA if n.es_hoja() else COLOR_OP)
            c.create_text(x, y, text=etiqueta(n), font=("Consolas", 11, "bold"))
            c.create_text(x + r - 2, y - r - 2, text=str(i), fill="#c00000",
                          font=("Segoe UI", 9, "bold"))
        ancho = 2 * m + max(p[0] for p in pos.values()) * ex
        alto = 2 * m + max(p[1] for p in pos.values()) * ey
        c.configure(scrollregion=(0, 0, ancho, alto))
        c.create_text(8, 8, anchor="nw", fill="#c00000", font=("Segoe UI", 9),
                      text="Números rojos = orden de visita en pre-order")


if __name__ == "__main__":
    App().mainloop()
