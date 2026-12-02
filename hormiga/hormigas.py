
import tkinter as tk
from tkinter import messagebox

import numpy as np
import random

import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg


# ==========================================
# 1. CONFIGURACION DE LA INTERFAZ
# ==========================================

ventana = tk.Tk()
ventana.title("Algoritmo de Colonia de Hormigas")
ventana.geometry("1050x700")
ventana.config(bg="#eeeeee")


# ==========================================
# 2. VARIABLES DEL ALGORITMO
# ==========================================

num_ciudades = 12

ciudades = np.random.rand(num_ciudades, 2) * 100

feromonas = None
distancias = None

mejor_ruta = None
mejor_distancia = float('inf')
historial = []


# ==========================================
# 3. CALCULAR DISTANCIAS
# ==========================================

def calcular_distancias():

    global distancias

    distancias = np.zeros((num_ciudades, num_ciudades))

    for i in range(num_ciudades):

        for j in range(num_ciudades):

            distancias[i][j] = np.sqrt(
                (ciudades[i][0] - ciudades[j][0])**2 +
                (ciudades[i][1] - ciudades[j][1])**2
            )


# ==========================================
# 4. CONSTRUIR RUTA DE UNA HORMIGA
# ==========================================

def construir_ruta():

    ciudad_actual = random.randint(0, num_ciudades - 1)

    ruta = [ciudad_actual]

    no_visitadas = list(range(num_ciudades))

    no_visitadas.remove(ciudad_actual)

    while no_visitadas:

        probabilidades = []

        for ciudad in no_visitadas:

            feromona = feromonas[ciudad_actual][ciudad]

            visibilidad = 1 / distancias[ciudad_actual][ciudad]

            atraccion = feromona * (visibilidad ** 2)

            probabilidades.append(atraccion)

        probabilidades = np.array(probabilidades)

        probabilidades = probabilidades / probabilidades.sum()

        siguiente = random.choices(
            no_visitadas,
            weights=probabilidades,
            k=1
        )[0]

        ruta.append(siguiente)

        ciudad_actual = siguiente

        no_visitadas.remove(siguiente)

    # Regresar a la ciudad inicial
    ruta.append(ruta[0])

    return ruta


# ==========================================
# 5. CALCULAR LONGITUD DE RUTA
# ==========================================

def calcular_longitud(ruta):

    longitud = 0

    for i in range(len(ruta) - 1):

        a = ruta[i]
        b = ruta[i + 1]

        longitud += distancias[a][b]

    return longitud


# ==========================================
# 6. ALGORITMO DE COLONIA DE HORMIGAS
# ==========================================

def ejecutar_aco():

    global feromonas
    global mejor_ruta
    global mejor_distancia
    global historial

    try:

        hormigas = int(entrada_hormigas.get())

        iteraciones = int(entrada_iteraciones.get())

        if hormigas < 1 or iteraciones < 1:
            raise ValueError

    except ValueError:

        messagebox.showerror(
            "Error",
            "Ingresa cantidades enteras mayores que cero."
        )

        return

    # Reiniciar valores
    feromonas = np.ones((num_ciudades, num_ciudades))

    mejor_ruta = None

    mejor_distancia = float('inf')

    historial = []

    evaporacion = 0.5

    Q = 100

    # Repetir el algoritmo
    for iteracion in range(iteraciones):

        rutas = []
        longitudes = []

        # Cada hormiga construye una ruta
        for hormiga in range(hormigas):

            ruta = construir_ruta()

            longitud = calcular_longitud(ruta)

            rutas.append(ruta)

            longitudes.append(longitud)

            # Guardar la mejor ruta
            if longitud < mejor_distancia:

                mejor_distancia = longitud

                mejor_ruta = ruta.copy()

        # Evaporar feromonas
        feromonas *= (1 - evaporacion)

        # Depositar feromonas
        for ruta, longitud in zip(rutas, longitudes):

            deposito = Q / longitud

            for i in range(len(ruta) - 1):

                a = ruta[i]

                b = ruta[i + 1]

                feromonas[a][b] += deposito

                feromonas[b][a] += deposito

        historial.append(mejor_distancia)

    # Mostrar resultados
    etiqueta_resultado.config(
        text=f"Mejor distancia: {mejor_distancia:.2f}"
    )

    dibujar_resultados()


# ==========================================
# 7. GENERAR NUEVAS CIUDADES
# ==========================================

def generar_ciudades():

    global ciudades
    global num_ciudades
    global mejor_ruta
    global mejor_distancia
    global historial

    num_ciudades = 12

    ciudades = np.random.rand(num_ciudades, 2) * 100

    mejor_ruta = None

    mejor_distancia = float('inf')

    historial = []

    calcular_distancias()

    etiqueta_resultado.config(
        text="Genera una nueva ruta"
    )

    dibujar_resultados()


# ==========================================
# 8. DIBUJAR GRAFICAS
# ==========================================

def dibujar_resultados():

    ax1.clear()

    ax2.clear()

    # Dibujar ciudades
    ax1.scatter(
        ciudades[:, 0],
        ciudades[:, 1],
        color='blue',
        s=70
    )

    # Etiquetar ciudades
    for i, ciudad in enumerate(ciudades):

        ax1.text(
            ciudad[0] + 1,
            ciudad[1] + 1,
            str(i)
        )

    # Dibujar mejor ruta
    if mejor_ruta is not None:

        for i in range(len(mejor_ruta) - 1):

            a = mejor_ruta[i]

            b = mejor_ruta[i + 1]

            ax1.plot(
                [ciudades[a][0], ciudades[b][0]],
                [ciudades[a][1], ciudades[b][1]],
                color='red',
                linewidth=1.5
            )

        ax2.plot(
            historial,
            color='green'
        )

        ax2.set_title("Evolución de la mejor distancia")

        ax2.set_xlabel("Iteraciones")

        ax2.set_ylabel("Distancia")

        ax2.grid(True)

    else:

        ax2.set_title("Esperando ejecución")

    ax1.set_title("Mejor ruta encontrada")

    ax1.set_xlabel("Coordenada X")

    ax1.set_ylabel("Coordenada Y")

    ax1.grid(True)

    figura.tight_layout()

    canvas.draw()


# ==========================================
# 9. DISEÑO DE LA INTERFAZ
# ==========================================

titulo = tk.Label(
    ventana,
    text="COLONIA DE HORMIGAS - ACO",
    font=("Arial", 18, "bold"),
    bg="#eeeeee"
)

titulo.pack(pady=15)


# Panel de controles
panel = tk.Frame(
    ventana,
    bg="#dddddd",
    padx=15,
    pady=12
)

panel.pack(fill="x", padx=20)


# Cantidad de hormigas
tk.Label(
    panel,
    text="Hormigas:",
    bg="#dddddd",
    font=("Arial", 11)
).grid(row=0, column=0, padx=5)

entrada_hormigas = tk.Entry(
    panel,
    width=10
)

entrada_hormigas.insert(0, "10")

entrada_hormigas.grid(row=0, column=1, padx=5)


# Cantidad de iteraciones
tk.Label(
    panel,
    text="Iteraciones:",
    bg="#dddddd",
    font=("Arial", 11)
).grid(row=0, column=2, padx=5)

entrada_iteraciones = tk.Entry(
    panel,
    width=10
)

entrada_iteraciones.insert(0, "100")

entrada_iteraciones.grid(row=0, column=3, padx=5)


# Boton ejecutar
boton_ejecutar = tk.Button(
    panel,
    text="Ejecutar ACO",
    command=ejecutar_aco,
    bg="#4CAF50",
    fg="white",
    font=("Arial", 10, "bold"),
    padx=10
)

boton_ejecutar.grid(row=0, column=4, padx=10)


# Boton nuevas ciudades
boton_nuevo = tk.Button(
    panel,
    text="Nuevas ciudades",
    command=generar_ciudades,
    bg="#4285F4",
    fg="white",
    font=("Arial", 10, "bold"),
    padx=10
)

boton_nuevo.grid(row=0, column=5, padx=10)


# Resultado
etiqueta_resultado = tk.Label(
    ventana,
    text="Genera una nueva ruta",
    font=("Arial", 13, "bold"),
    bg="#eeeeee"
)

etiqueta_resultado.pack(pady=10)


# ==========================================
# 10. INTEGRAR MATPLOTLIB CON TKINTER
# ==========================================

figura, (ax1, ax2) = plt.subplots(
    1,
    2,
    figsize=(11, 5)
)

canvas = FigureCanvasTkAgg(
    figura,
    master=ventana
)

canvas.get_tk_widget().pack(
    fill="both",
    expand=True,
    padx=15,
    pady=10
)


# Preparar datos iniciales
calcular_distancias()

dibujar_resultados()


# ==========================================
# 11. INICIAR PROGRAMA
# ==========================================

ventana.mainloop()
