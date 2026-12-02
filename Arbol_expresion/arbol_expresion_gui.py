#!/usr/bin/env python3
"""
Visualizador de árbol de expresión con recorrido pre-order (interfaz gráfica).

Solo usa la biblioteca estándar (tkinter), no hay que instalar nada.

Uso:  python arbol_expresion_gui.py
"""

import ast
import cmath
import csv
import math
import random
import tkinter as tk
from tkinter import filedialog, messagebox, ttk


# ======================================================================
# Estructura del árbol
# ======================================================================
class Nodo:
    def __init__(self, valor, hijos=None):
        self.valor = valor
        self.hijos = hijos or []

    def es_hoja(self):
        return not self.hijos


class ErrorExpresion(Exception):
    """Error de sintaxis o de uso (expresión mal escrita)."""


class ErrorMatematico(Exception):
    """Error al evaluar (división entre cero, dominio, desbordamiento...)."""


OPERADORES_BIN = {
    ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/",
    ast.Pow: "**", ast.Mod: "%", ast.FloorDiv: "//",
}

FUNCIONES = {
    "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "asin": math.asin, "acos": math.acos, "atan": math.atan,
    "sqrt": math.sqrt, "exp": math.exp, "log": math.log,
    "log10": math.log10, "abs": abs,
}

CONSTANTES = {"pi": math.pi, "e": math.e}

# Versiones para números complejos: permiten, por ejemplo, sqrt(-4) = 2i
FUNCIONES_COMPLEJAS = {
    "sin": cmath.sin, "cos": cmath.cos, "tan": cmath.tan,
    "asin": cmath.asin, "acos": cmath.acos, "atan": cmath.atan,
    "sqrt": cmath.sqrt, "exp": cmath.exp, "log": cmath.log,
    "log10": cmath.log10, "abs": abs,
}


# ======================================================================
# Construcción del árbol
# ======================================================================
def construir_arbol(texto):
    texto = texto.strip().replace("^", "**").replace("−", "-")
    if not texto:
        raise ErrorExpresion("Escribe una expresión.")
    if "," in texto and "(" not in texto:
        raise ErrorExpresion("Usa punto como separador decimal (3.5, no 3,5).")
    try:
        raiz = ast.parse(texto, mode="eval").body
    except SyntaxError:
        raise ErrorExpresion(
            "Sintaxis inválida. Revisa los paréntesis, los operadores "
            "y si falta un '*' (por ejemplo 2*x en vez de 2x)."
        )
    except (ValueError, MemoryError, RecursionError):
        raise ErrorExpresion("La expresión no se pudo interpretar.")
    return _convertir(raiz)


def _es_numero(texto):
    try:
        float(texto)
        return True
    except ValueError:
        return False


def limpiar_cero(r, tolerancia=1e-12):
    """Los resultados que en realidad son 0 (ruido de coma flotante, por
    ejemplo sin(pi) = 1.2e-16) se muestran como 0, nunca como -0 ni 1e-16."""
    return 0.0 if abs(r) < tolerancia else r


def _convertir(n):
    if isinstance(n, ast.BinOp):
        simbolo = OPERADORES_BIN.get(type(n.op))
        if simbolo is None:
            raise ErrorExpresion("Operador no soportado.")
        return Nodo(simbolo, [_convertir(n.left), _convertir(n.right)])

    if isinstance(n, ast.UnaryOp):
        if isinstance(n.op, ast.USub):
            hijo = _convertir(n.operand)
            if hijo.es_hoja() and _es_numero(hijo.valor):
                # un número negativo es una sola hoja: -3 (y --3 vuelve a 3)
                v = hijo.valor
                return Nodo(v[1:] if v.startswith("-") else "-" + v)
            return Nodo("neg", [hijo])
        if isinstance(n.op, ast.UAdd):
            return _convertir(n.operand)
        raise ErrorExpresion("Operador unario no soportado.")

    if isinstance(n, ast.Call):
        if not isinstance(n.func, ast.Name) or n.func.id not in FUNCIONES:
            raise ErrorExpresion(
                "Función no soportada. Disponibles: "
                + ", ".join(sorted(FUNCIONES))
            )
        nombre = n.func.id
        permitidos = (1, 2) if nombre == "log" else (1,)
        if n.keywords or len(n.args) not in permitidos:
            raise ErrorExpresion(
                f"'{nombre}' recibe {' o '.join(map(str, permitidos))} argumento(s)."
            )
        return Nodo(nombre, [_convertir(a) for a in n.args])

    if isinstance(n, ast.Name):
        return Nodo(n.id)

    if (isinstance(n, ast.Constant) and isinstance(n.value, (int, float))
            and not isinstance(n.value, bool)):
        return Nodo(str(n.value))

    raise ErrorExpresion("Hay un elemento que no se puede usar en la expresión.")


# ======================================================================
# Recorrido pre-order: raíz -> hijos de izquierda a derecha
# ======================================================================
def preorden(nodo):
    yield nodo
    for hijo in nodo.hijos:
        yield from preorden(hijo)


def arbol_ascii(nodo, prefijo="", es_ultimo=True, es_raiz=True, contador=None):
    if contador is None:
        contador = [0]
    contador[0] += 1
    etiqueta = f"[{contador[0]}] {nodo.valor}"
    if es_raiz:
        lineas, nuevo = [etiqueta], ""
    else:
        lineas = [prefijo + ("└── " if es_ultimo else "├── ") + etiqueta]
        nuevo = prefijo + ("    " if es_ultimo else "│   ")
    for i, hijo in enumerate(nodo.hijos):
        lineas += arbol_ascii(hijo, nuevo, i == len(nodo.hijos) - 1, False, contador)
    return lineas


def calcular_posiciones(raiz):
    """Devuelve {id(nodo): (columna, nivel)}. Hojas en columnas consecutivas,
    cada padre centrado sobre sus hijos."""
    pos = {}
    siguiente = [0]

    def rec(n, nivel):
        if n.es_hoja():
            x = siguiente[0]
            siguiente[0] += 1
        else:
            xs = [rec(h, nivel + 1) for h in n.hijos]
            x = sum(xs) / len(xs)
        pos[id(n)] = (x, nivel)
        return x

    rec(raiz, 0)
    return pos


# ======================================================================
# Evaluación con manejo de errores aritméticos
# ======================================================================
def variables(raiz):
    res = []
    for n in preorden(raiz):
        if n.es_hoja() and n.valor not in res and n.valor not in CONSTANTES:
            try:
                float(n.valor)
            except ValueError:
                res.append(n.valor)
    return res


def evaluar(nodo, valores):
    v = nodo.valor
    if nodo.es_hoja():
        if v in valores:
            return valores[v]
        if v in CONSTANTES:
            return CONSTANTES[v]
        return float(v)

    args = [evaluar(h, valores) for h in nodo.hijos]
    try:
        if v in FUNCIONES:
            r = _aplicar_funcion(v, args)
        elif v == "neg":
            r = -args[0]
        else:
            a, b = args
            if v == "+":
                r = a + b
            elif v == "-":
                r = a - b
            elif v == "*":
                r = a * b
            elif v == "/":
                r = _dividir(a, b)
            elif v == "**":
                r = a ** b
            elif v == "%":
                r = a % b
            else:
                r = a // b
    except ZeroDivisionError:
        # x/0 -> ±infinito (lo gestiona _dividir); 0**(-n) -> infinito;
        # x % 0 y x // 0 -> indefinido
        if v == "**":
            r = math.inf if not any(isinstance(x, complex) for x in args) else math.nan
        else:
            r = math.nan
    except TypeError:
        raise ErrorMatematico(f"'{v}' no admite números complejos.")
    except OverflowError:
        raise ErrorMatematico(f"El resultado de '{v}' es demasiado grande.")
    except ValueError:
        vals = ", ".join(formatear(x) for x in args)
        raise ErrorMatematico(
            f"'{v}' no está definido para ({vals})."
        )
    return r


def _aplicar_funcion(nombre, args):
    """Usa math y, si el argumento es negativo/complejo, cae a cmath."""
    if any(isinstance(x, complex) for x in args):
        return FUNCIONES_COMPLEJAS[nombre](*args)
    try:
        return FUNCIONES[nombre](*args)
    except ValueError:
        return FUNCIONES_COMPLEJAS[nombre](*args)


def _dividir(a, b):
    """División que admite b = 0:  a/0 = ±infinito,  0/0 = indefinido."""
    if b == 0:
        if isinstance(a, complex) or isinstance(b, complex):
            return math.nan
        if a == 0 or math.isnan(a):
            return math.nan
        return math.copysign(math.inf, a) * math.copysign(1.0, b)
    return a / b


def formatear(r):
    """Texto para mostrar un resultado: ∞, -∞, indefinido, a+bi o número."""
    if isinstance(r, complex):
        re, im = limpiar_cero(r.real), limpiar_cero(r.imag)
        if im == 0:
            return formatear(re)
        if re == 0:
            return f"{im:.10g}i"
        signo = "+" if im > 0 else "-"
        return f"{re:.10g} {signo} {abs(im):.10g}i"
    if math.isnan(r):
        return "indefinido"
    if math.isinf(r):
        return "∞" if r > 0 else "-∞"
    return f"{limpiar_cero(r):.10g}"


# ======================================================================
# Ecuaciones aleatorias (usa solo la biblioteca de operaciones permitida)
# ======================================================================
def generar_ecuacion(profundidad=3):
    """Genera una expresión aleatoria en x con los operadores y funciones
    permitidos. 'profundidad' controla qué tan grande puede ser el árbol."""
    binarios = ["+", "-", "*", "/", "**", "%", "//"]
    pesos = [5, 4, 5, 3, 2, 1, 1]
    funciones = sorted(FUNCIONES)

    def hoja():
        r = random.random()
        if r < 0.55:
            return "x"
        if r < 0.62:
            return random.choice(["pi", "e"])
        n = random.randint(1, 9)
        return f"({-n})" if random.random() < 0.15 else str(n)

    def gen(prof):
        if prof == 0 or random.random() < 0.15:
            return hoja()
        if random.random() < 0.35:
            return f"{random.choice(funciones)}({gen(prof - 1)})"
        op = random.choices(binarios, pesos)[0]
        a = gen(prof - 1)
        b = str(random.choice([2, 3])) if op == "**" else gen(prof - 1)
        return f"({a} {op} {b})"

    for _ in range(100):
        t = gen(profundidad)
        if t.startswith("("):          # las binarias siempre envuelven todo
            t = t[1:-1]
        if "x" not in t:
            continue
        try:
            construir_arbol(t)
            return t
        except ErrorExpresion:
            continue
    return "x"


def marcas_bonitas(lo, hi, objetivo=8):
    """Valores redondos (1, 2, 5 x 10^n) para rotular un eje entre lo y hi."""
    rango = hi - lo
    if rango <= 0:
        return [lo]
    bruto = rango / objetivo
    mag = 10 ** math.floor(math.log10(bruto))
    paso = mag
    for m in (1, 2, 5, 10):
        if bruto <= m * mag:
            paso = m * mag
            break
    k0, k1 = math.ceil(lo / paso - 1e-9), math.floor(hi / paso + 1e-9)
    return [round(k * paso, 10) for k in range(k0, k1 + 1)]


# ======================================================================
# CSV de referencia y métricas de error
# ======================================================================
def leer_csv_referencia(ruta):
    """Fila 1 = encabezado; desde la fila 2: x en la columna A, y en la B.
    Devuelve (lista de (x, y), filas_invalidas)."""
    with open(ruta, newline="", encoding="utf-8-sig") as f:
        lineas = [l for l in f.read().splitlines() if l.strip()]
    if len(lineas) < 2:
        raise ErrorExpresion("El CSV necesita un encabezado y al menos una fila de datos.")
    delim = next((d for d in (";", "\t", ",") if d in lineas[0]), None) \
        or max(",;\t", key=lambda d: lineas[1].count(d))
    if lineas[1].count(delim) == 0:
        raise ErrorExpresion("No encontré columnas A y B (separador: coma, ; o tabulador).")
    datos, malas = [], 0
    for fila in csv.reader(lineas[1:], delimiter=delim):
        try:
            x = float(fila[0].strip().replace(",", ".").replace("−", "-"))
            y = float(fila[1].strip().replace(",", ".").replace("−", "-"))
            if not (math.isfinite(x) and math.isfinite(y)):
                raise ValueError
            datos.append((x, y))
        except (ValueError, IndexError):
            malas += 1
    if not datos:
        raise ErrorExpresion("No se pudo leer ningún par (x, y) desde la fila 2.")
    return datos, malas


def calcular_metricas(pares):
    """pares = [(y, y_hat)]. NMSE = sum|y - y_hat|^2 / sum|y|^2."""
    n = len(pares)
    ys = [y for y, _ in pares]
    ybar = sum(ys) / n
    sse = sum((y - yh) ** 2 for y, yh in pares)
    sst = sum((y - ybar) ** 2 for y in ys)
    energia = sum(y * y for y in ys)
    mse = sse / n
    return {"n": n, "ybar": ybar, "mse": mse, "rmse": math.sqrt(mse),
            "r2": None if sst == 0 else 1 - sse / sst,
            "nmse": None if energia == 0 else sse / energia}


# ======================================================================
# Interfaz gráfica
# ======================================================================
COLOR_OPERADOR = "#cfe8ff"
COLOR_HOJA = "#d9f2d9"
COLOR_ACTIVO = "#ffd54f"
RADIO = 22
ESPACIO_X = 74
ESPACIO_Y = 84
MARGEN = 50
MAX_PUNTOS = 50000
COLOR_CURVA = "#1565c0"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Árbol de expresión — pre-order  |  v6: CSV x,y")
        self.geometry("1050x800")
        self.minsize(760, 560)

        self.raiz = None
        self.items = {}            # id(nodo) -> id del óvalo en el canvas
        self.entradas_var = {}     # nombre variable -> StringVar
        self.anim_id = None

        self._crear_widgets()
        self.entrada.insert(0, "3*x**2 + sin(y) - 4/(y+1)")
        self.entrada.focus_set()

    # ---------------------------------------------------------- widgets
    def _crear_widgets(self):
        sup = ttk.Frame(self, padding=10)
        sup.pack(fill="x")
        ttk.Label(sup, text="f =").pack(side="left")
        self.entrada = ttk.Entry(sup, font=("Consolas", 13))
        self.entrada.pack(side="left", fill="x", expand=True, padx=8)
        self.entrada.bind("<Return>", lambda e: self.graficar())
        ttk.Button(sup, text="Graficar", command=self.graficar).pack(side="left")
        self.btn_anim = ttk.Button(sup, text="▶ Animar pre-order",
                                   command=self.animar, state="disabled")
        self.btn_anim.pack(side="left", padx=(6, 0))
        ttk.Button(sup, text="🎲 Aleatoria", command=self.aleatoria).pack(side="left", padx=(6, 0))
        ttk.Label(sup, text="prof.").pack(side="left", padx=(6, 2))
        self.prof_var = tk.StringVar(value="3")
        ttk.Spinbox(sup, from_=1, to=5, width=3, textvariable=self.prof_var).pack(side="left")

        ttk.Label(
            self, padding=(10, 0),
            text="Operadores: + - * / ** ^ % //    Funciones: "
                 + ", ".join(sorted(FUNCIONES)) + "    Constantes: pi, e",
            foreground="#555",
        ).pack(fill="x")

        # estado / errores
        self.estado = tk.Label(self, text="", anchor="w", padx=10,
                               font=("Segoe UI", 10, "bold"))
        self.estado.pack(fill="x", pady=(6, 0))

        # pestañas: árbol / gráfica de la función
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=10, pady=(6, 0))
        tab_arbol = ttk.Frame(self.nb)
        self.nb.add(tab_arbol, text="🌳 Árbol de expresión")
        marco = ttk.Frame(tab_arbol, padding=(0, 6))
        marco.pack(fill="both", expand=True)
        self._crear_tab_funcion()
        self.canvas = tk.Canvas(marco, bg="white", highlightthickness=1,
                                highlightbackground="#bbb")
        sx = ttk.Scrollbar(marco, orient="horizontal", command=self.canvas.xview)
        sy = ttk.Scrollbar(marco, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=sx.set, yscrollcommand=sy.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        marco.rowconfigure(0, weight=1)
        marco.columnconfigure(0, weight=1)

        # panel inferior
        inf = ttk.Frame(self, padding=(10, 0, 10, 10))
        inf.pack(fill="x")

        izq = ttk.LabelFrame(inf, text="Recorrido pre-order", padding=6)
        izq.pack(side="left", fill="both", expand=True)
        self.txt_pre = tk.Text(izq, height=4, wrap="word",
                               font=("Consolas", 12), state="disabled")
        self.txt_pre.pack(fill="both", expand=True)
        self.txt_pre.tag_configure("activo", background=COLOR_ACTIVO)

        der = ttk.LabelFrame(inf, text="Evaluar", padding=6)
        der.pack(side="left", fill="y", padx=(10, 0))
        self.frame_vars = ttk.Frame(der)
        self.frame_vars.pack(fill="x")
        ttk.Button(der, text="Evaluar", command=self.evaluar_actual).pack(fill="x", pady=(6, 0))
        self.lbl_resultado = ttk.Label(der, text="", font=("Consolas", 11, "bold"))
        self.lbl_resultado.pack(fill="x", pady=(6, 0))

        # árbol ASCII (vista de terminal)
        asc = ttk.LabelFrame(self, text="Vista en texto", padding=6)
        asc.pack(fill="x", padx=10, pady=(0, 10))
        self.txt_ascii = tk.Text(asc, height=7, font=("Consolas", 10), state="disabled")
        sb = ttk.Scrollbar(asc, orient="vertical", command=self.txt_ascii.yview)
        self.txt_ascii.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.txt_ascii.pack(side="left", fill="x", expand=True)

    # ------------------------------------------------------------ util
    def _mostrar_estado(self, texto, error=False):
        self.estado.configure(text=texto, fg="#b00020" if error else "#1b6e2f")

    def _set_texto(self, widget, contenido):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", contenido)
        widget.configure(state="disabled")

    # --------------------------------------------------------- graficar
    def graficar(self):
        self._cancelar_anim()
        self.lbl_resultado.configure(text="")
        try:
            self.raiz = construir_arbol(self.entrada.get())
        except ErrorExpresion as err:
            self.raiz = None
            self._plot_datos = None
            self._dibujar_funcion()
            self.lbl_func.configure(text="")
            self.btn_anim.configure(state="disabled")
            self._mostrar_estado("⚠ " + str(err), error=True)
            return

        self._mostrar_estado("Árbol construido correctamente.")
        self.btn_anim.configure(state="normal")

        nodos = list(preorden(self.raiz))
        self._set_texto(self.txt_pre, "  ".join(n.valor for n in nodos))
        self._set_texto(self.txt_ascii, "\n".join(arbol_ascii(self.raiz)))
        self._dibujar(nodos)
        self._crear_campos_variables()
        self.graficar_funcion()

        if not self.entradas_var:
            self.evaluar_actual()

    def _dibujar(self, nodos):
        c = self.canvas
        c.delete("all")
        self.items = {}
        pos = calcular_posiciones(self.raiz)

        def xy(n):
            col, niv = pos[id(n)]
            return MARGEN + col * ESPACIO_X, MARGEN + niv * ESPACIO_Y

        # aristas primero (quedan debajo de los nodos)
        for n in nodos:
            x0, y0 = xy(n)
            for h in n.hijos:
                x1, y1 = xy(h)
                c.create_line(x0, y0, x1, y1, fill="#888", width=2)

        for i, n in enumerate(nodos, start=1):
            x, y = xy(n)
            relleno = COLOR_HOJA if n.es_hoja() else COLOR_OPERADOR
            self.items[id(n)] = c.create_oval(
                x - RADIO, y - RADIO, x + RADIO, y + RADIO,
                fill=relleno, outline="black", width=2)
            c.create_text(x, y, text=n.valor, font=("Consolas", 13, "bold"))
            c.create_text(x + RADIO - 2, y - RADIO - 2, text=str(i),
                          fill="#c00000", font=("Segoe UI", 9, "bold"))

        ancho = 2 * MARGEN + max(p[0] for p in pos.values()) * ESPACIO_X
        alto = 2 * MARGEN + max(p[1] for p in pos.values()) * ESPACIO_Y
        c.configure(scrollregion=(0, 0, ancho, alto))
        c.create_text(8, 8, anchor="nw", fill="#c00000", font=("Segoe UI", 9),
                      text="Números rojos = orden de visita en pre-order")

    # ---------------------------------------------------------- animar
    def _cancelar_anim(self):
        if self.anim_id is not None:
            self.after_cancel(self.anim_id)
            self.anim_id = None

    def _restaurar_colores(self):
        if not self.raiz:
            return
        for n in preorden(self.raiz):
            self.canvas.itemconfigure(
                self.items[id(n)],
                fill=COLOR_HOJA if n.es_hoja() else COLOR_OPERADOR)
        self.txt_pre.tag_remove("activo", "1.0", "end")

    def animar(self):
        if not self.raiz:
            return
        self._cancelar_anim()
        self._restaurar_colores()
        nodos = list(preorden(self.raiz))
        # rangos de cada token en el cuadro de texto del recorrido
        rangos, inicio = [], 0
        for n in nodos:
            rangos.append((inicio, inicio + len(n.valor)))
            inicio += len(n.valor) + 2

        def paso(i):
            self._restaurar_colores()
            if i >= len(nodos):
                self.anim_id = None
                return
            self.canvas.itemconfigure(self.items[id(nodos[i])], fill=COLOR_ACTIVO)
            a, b = rangos[i]
            self.txt_pre.tag_add("activo", f"1.0+{a}c", f"1.0+{b}c")
            self.anim_id = self.after(700, paso, i + 1)

        paso(0)

    # ------------------------------------------------ función f(x)
    def _crear_tab_funcion(self):
        tab = ttk.Frame(self.nb)
        self.nb.add(tab, text="📈 Gráfica de f(x)")
        ctr = ttk.Frame(tab, padding=(0, 8))
        ctr.pack(fill="x")
        self.v_xmin = tk.StringVar(value="-10")
        self.v_xmax = tk.StringVar(value="10")
        self.v_paso = tk.StringVar(value="0.1")
        self.v_alto = tk.StringVar(value="10")
        for texto, var in (("x mín", self.v_xmin), ("x máx", self.v_xmax),
                           ("paso", self.v_paso), ("altura máx", self.v_alto)):
            ttk.Label(ctr, text=texto).pack(side="left", padx=(8, 2))
            e = ttk.Entry(ctr, textvariable=var, width=7)
            e.pack(side="left")
            e.bind("<Return>", lambda ev: self.graficar_funcion())
        ttk.Button(ctr, text="Graficar función",
                   command=self.graficar_funcion).pack(side="left", padx=10)
        ttk.Button(ctr, text="💾 Exportar CSV",
                   command=self.exportar_csv).pack(side="left")
        self.csv_completo = tk.BooleanVar(value=False)
        ttk.Checkbutton(ctr, text="con i y estado",
                        variable=self.csv_completo).pack(side="left", padx=(4, 0))
        ttk.Button(ctr, text="📂 Cargar CSV y comparar",
                   command=self.cargar_referencia).pack(side="left", padx=(10, 0))
        ttk.Button(ctr, text="✖ Quitar CSV",
                   command=self.quitar_referencia).pack(side="left", padx=(4, 0))
        self._filas = []
        self._ref = None
        self.lbl_func = tk.Label(tab, text="", anchor="w", font=("Segoe UI", 9))
        self.lbl_func.pack(fill="x")
        self.lbl_met = tk.Label(tab, text="", anchor="w", justify="left",
                                font=("Consolas", 10), fg="#7a3e00")
        self.lbl_met.pack(fill="x")
        self.plot = tk.Canvas(tab, bg="white", highlightthickness=1,
                              highlightbackground="#bbb")
        self.plot.pack(fill="both", expand=True, pady=(4, 6))
        self.plot.bind("<Configure>", lambda e: self._dibujar_funcion())
        self._plot_datos = None

    @staticmethod
    def _num(texto, nombre):
        try:
            v = float(texto.strip().replace(",", ".").replace("−", "-"))
        except ValueError:
            raise ErrorExpresion(f"'{nombre}' no es un número válido.")
        if not math.isfinite(v):
            raise ErrorExpresion(f"'{nombre}' debe ser un número finito.")
        return v

    def graficar_funcion(self):
        if not self.raiz:
            return
        try:
            xmin = self._num(self.v_xmin.get(), "x mín")
            xmax = self._num(self.v_xmax.get(), "x máx")
            paso = self._num(self.v_paso.get(), "paso")
            alto = self._num(self.v_alto.get(), "altura máx")
            if xmin >= xmax:
                raise ErrorExpresion("x mín debe ser menor que x máx.")
            if paso <= 0:
                raise ErrorExpresion("El paso debe ser mayor que 0.")
            if alto <= 0:
                raise ErrorExpresion("La altura máxima debe ser mayor que 0.")
            n = int(math.floor((xmax - xmin) / paso + 1e-9)) + 1
            if n > MAX_PUNTOS:
                raise ErrorExpresion(
                    f"Demasiados puntos ({n}). Aumenta el paso o reduce el "
                    f"intervalo (máximo {MAX_PUNTOS} puntos).")
            fijos = {}                      # otras variables: se tratan como constantes
            for nombre, var in self.entradas_var.items():
                if nombre != "x":
                    fijos[nombre] = self._num(var.get(), nombre)
        except ErrorExpresion as err:
            self._plot_datos = None
            self._filas = []
            self.lbl_met.configure(text="")
            self._dibujar_funcion()
            self.lbl_func.configure(text="⚠ " + str(err), fg="#b00020")
            return

        puntos, fuera, sin_valor, filas = [], 0, 0, []
        for i in range(n):
            x = xmin + i * paso
            valores = dict(fijos)
            valores["x"] = x
            try:
                y = evaluar(self.raiz, valores)
            except (ErrorMatematico, RecursionError):
                y = None
            if isinstance(y, complex):
                y = y.real if abs(y.imag) < 1e-9 else None
            raw, estado = y, "ok"
            if y is None or math.isnan(y):
                sin_valor += 1
                raw, estado, y = None, "indefinido o complejo", None
            elif math.isinf(y) or abs(y) > alto:
                fuera += 1
                estado, y = "fuera de la altura máxima", None
            puntos.append((x, y))
            filas.append((i, x, raw, estado))

        self._plot_datos = {"puntos": puntos, "xmin": xmin, "xmax": xmax}
        self._filas = filas
        extra = "" if not fijos else "   (otras variables fijas: " + \
            ", ".join(f"{k}={v:g}" for k, v in fijos.items()) + ")"
        self.lbl_func.configure(
            text=f"f(x) = {self.entrada.get().strip()}    ·  {n} puntos  ·  "
                 f"{fuera} fuera de la altura máxima  ·  "
                 f"{sin_valor} sin valor real o indefinidos{extra}",
            fg="#333")
        self._actualizar_metricas(fijos)
        self._dibujar_funcion()

    def _actualizar_metricas(self, fijos):
        if not self._ref:
            self.lbl_met.configure(text="")
            return
        datos, malas = self._ref
        pares, omitidos = [], 0
        for x, y in datos:
            try:
                yh = evaluar(self.raiz, {**fijos, "x": x})
            except (ErrorMatematico, RecursionError):
                yh = None
            if isinstance(yh, complex):
                yh = yh.real if abs(yh.imag) < 1e-9 else None
            if yh is None or not math.isfinite(yh):
                omitidos += 1
                continue
            pares.append((y, yh))
        if not pares:
            self.lbl_met.configure(text="Comparación con CSV: ningún punto de f(x) es comparable.")
            return

        def g(v):
            return "no definido" if v is None else f"{v:.6g}"
        m = calcular_metricas(pares)
        self.lbl_met.configure(text=(
            f"Comparación con CSV (y = CSV, ŷ = f(x)):  {m['n']} puntos usados, "
            f"{omitidos} sin valor real, {malas} filas inválidas\n"
            f"ȳ = {g(m['ybar'])}   MSE = {g(m['mse'])}   RMSE = {g(m['rmse'])}   "
            f"R² = {g(m['r2'])}   NMSE = {g(m['nmse'])}"))

    def cargar_referencia(self):
        ruta = filedialog.askopenfilename(
            title="CSV de referencia (A = x, B = y)",
            filetypes=[("CSV", "*.csv"), ("Todos", "*.*")])
        if not ruta:
            return
        try:
            self._ref = leer_csv_referencia(ruta)
        except (OSError, UnicodeDecodeError, ErrorExpresion) as err:
            messagebox.showerror("Cargar CSV", str(err))
            return
        if self.raiz:
            self.graficar_funcion()
        else:
            self.lbl_met.configure(text="CSV cargado: escribe una función y pulsa Graficar.")

    def quitar_referencia(self):
        self._ref = None
        self.lbl_met.configure(text="")
        self._dibujar_funcion()

    def _dibujar_funcion(self):
        c = self.plot
        c.delete("all")
        d = self._plot_datos
        w, h = c.winfo_width(), c.winfo_height()
        if not d or w < 120 or h < 120:
            return
        izq, der, sup, inf = 62, 20, 16, 34
        validos = [y for _, y in d["puntos"] if y is not None]
        refs = [(x, y) for x, y in (self._ref[0] if self._ref else [])
                if d["xmin"] <= x <= d["xmax"]]
        validos += [y for _, y in refs]
        if not validos:
            c.create_text(w / 2, h / 2, justify="center", fill="#b00020",
                          font=("Segoe UI", 11),
                          text="No hay puntos para graficar con estos valores.\n"
                               "Revisa el intervalo, el paso o la altura máxima.")
            return

        ymin, ymax = min(validos), max(validos)
        if ymax - ymin < 1e-12:
            ymin, ymax = ymin - 1, ymax + 1
        pad = (ymax - ymin) * 0.08
        ymin, ymax = ymin - pad, ymax + pad
        xmin, xmax = d["xmin"], d["xmax"]
        ancho, alto_px = w - izq - der, h - sup - inf

        def px(x):
            return izq + (x - xmin) / (xmax - xmin) * ancho

        def py(y):
            return sup + (ymax - y) / (ymax - ymin) * alto_px

        # rejilla y rótulos
        for t in marcas_bonitas(xmin, xmax):
            X = px(t)
            c.create_line(X, sup, X, sup + alto_px, fill="#e8e8e8")
            c.create_text(X, sup + alto_px + 12, text=f"{t:g}", font=("Segoe UI", 8))
        for t in marcas_bonitas(ymin, ymax):
            Y = py(t)
            c.create_line(izq, Y, izq + ancho, Y, fill="#e8e8e8")
            c.create_text(izq - 6, Y, text=f"{t:g}", anchor="e", font=("Segoe UI", 8))
        c.create_rectangle(izq, sup, izq + ancho, sup + alto_px, outline="#999")

        # ejes x = 0 e y = 0
        if ymin < 0 < ymax:
            c.create_line(izq, py(0), izq + ancho, py(0), fill="#444", width=2)
        if xmin < 0 < xmax:
            c.create_line(px(0), sup, px(0), sup + alto_px, fill="#444", width=2)

        # curva: se corta donde no hay valor, y en las asíntotas (salto de signo grande)
        rango = ymax - ymin
        seg, prev = [], None

        def volcar():
            if len(seg) >= 2:
                c.create_line(*[v for p in seg for v in p], fill=COLOR_CURVA, width=2)
            elif len(seg) == 1:
                X, Y = seg[0]
                c.create_oval(X - 2, Y - 2, X + 2, Y + 2, fill=COLOR_CURVA, outline="")

        for x, y in d["puntos"]:
            if y is None:
                volcar()
                seg, prev = [], None
                continue
            if prev is not None and prev * y < 0 and abs(y - prev) > 0.5 * rango:
                volcar()
                seg = []
            seg.append((px(x), py(y)))
            prev = y
        volcar()
        for x, y in refs:                      # puntos del CSV externo
            X, Y = px(x), py(y)
            c.create_oval(X - 3, Y - 3, X + 3, Y + 3, fill="#ef6c00", outline="white")

    def _escribir_csv(self, ruta):
        """Escribe los puntos calculados (uno por cada paso) en un CSV."""
        with open(ruta, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            if self.csv_completo.get():
                w.writerow(["i", "x", "y", "estado"])
                for i, x, y, estado in self._filas:
                    w.writerow([i, f"{x:.10g}", "" if y is None else f"{y:.10g}", estado])
                return len(self._filas)
            # formato simple: A = x, B = y (el mismo que lee "Cargar CSV y comparar")
            w.writerow(["x", "y"])
            n = 0
            for _, x, y, _ in self._filas:
                if y is not None and math.isfinite(y):
                    w.writerow([f"{x:.10g}", f"{y:.10g}"])
                    n += 1
        return n

    def exportar_csv(self):
        if not self._filas:
            messagebox.showwarning("Exportar CSV", "Primero grafica una función válida.")
            return
        ruta = filedialog.asksaveasfilename(
            title="Guardar puntos", defaultextension=".csv",
            initialfile="puntos_funcion.csv", filetypes=[("CSV", "*.csv")])
        if not ruta:
            return
        try:
            n = self._escribir_csv(ruta)
        except OSError as err:
            messagebox.showerror("Exportar CSV", f"No se pudo guardar el archivo:\n{err}")
            return
        self.lbl_func.configure(text=f"✔ {n} puntos exportados a {ruta}", fg="#1b6e2f")

    def aleatoria(self):
        try:
            prof = max(1, min(5, int(self.prof_var.get())))
        except ValueError:
            prof = 3
        self.entrada.delete(0, "end")
        self.entrada.insert(0, generar_ecuacion(prof))
        self.graficar()

    # -------------------------------------------------------- evaluar
    def _crear_campos_variables(self):
        for w in self.frame_vars.winfo_children():
            w.destroy()
        self.entradas_var = {}
        for nombre in variables(self.raiz):
            fila = ttk.Frame(self.frame_vars)
            fila.pack(fill="x", pady=1)
            ttk.Label(fila, text=f"{nombre} =", width=6).pack(side="left")
            var = tk.StringVar(value="1")
            e = ttk.Entry(fila, textvariable=var, width=10)
            e.pack(side="left")
            e.bind("<Return>", lambda ev: self.evaluar_actual())
            self.entradas_var[nombre] = var

    def evaluar_actual(self):
        if not self.raiz:
            return
        valores = {}
        for nombre, var in self.entradas_var.items():
            texto = var.get().strip().replace(",", ".").replace("−", "-")
            try:
                valores[nombre] = float(texto)
            except ValueError:
                self.lbl_resultado.configure(text="")
                self._mostrar_estado(
                    f"⚠ El valor de '{nombre}' no es un número válido.", error=True)
                return
        try:
            r = evaluar(self.raiz, valores)
        except ErrorMatematico as err:
            self.lbl_resultado.configure(text="Error")
            self._mostrar_estado("⚠ " + str(err), error=True)
            return
        except RecursionError:
            self._mostrar_estado("⚠ La expresión es demasiado profunda.", error=True)
            return
        self.lbl_resultado.configure(text=f"= {formatear(r)}")
        if isinstance(r, complex) and abs(r.imag) >= 1e-12:
            self._mostrar_estado("Evaluación correcta (el resultado es un número complejo).")
        elif not isinstance(r, complex) and (math.isinf(r) or math.isnan(r)):
            self._mostrar_estado("Evaluación correcta (hubo una división entre cero).")
        else:
            self._mostrar_estado("Evaluación correcta.")


if __name__ == "__main__":
    App().mainloop()
