# Análisis de video para Física I

Programa en Python que analiza videos de experimentos de **caída libre** y **tiro oblicuo**, mide la posición del objeto cuadro a cuadro y calcula las magnitudes físicas del movimiento. Incluye un **tutor de física con IA** que responde preguntas sobre los resultados del experimento analizado.

Hecho como trabajo práctico de **Física I** (Ingeniería en Computación, Universidad Nacional del Sur, 2026).

> Estado: versión beta.

## Qué hace

- **Calibración:** se marca el origen, una distancia conocida y los FPS reales del video para convertir píxeles a metros.
- **Seguimiento del objeto:** selección manual o detección automática con YOLOv8 (opcional).
- **Cinemática:** posición, velocidad y aceleración en x e y, con ajuste por mínimos cuadrados a
  `x(t) = x0 + vx·t` e `y(t) = y0 + v0y·t − g·t²/2`.
- **Dinámica y energía:** diagrama de cuerpo libre, fuerzas y energía (en N y J si se carga la masa, o por kilo si no).
- **Gráficos y comparación** entre experimentos, con exportación de las mediciones a CSV.
- **Chat de física:** un tutor (modelo local con Ollama, o Gemini opcional) que explica los resultados en lenguaje simple.
- **Interfaz de escritorio** con reproductor del video y estadísticas en pantalla.
- Suite de **tests** automatizados (`tests/`).

## Tecnologías

Python 3.12 · OpenCV · NumPy · SciPy · SymPy · Matplotlib · Tkinter · YOLOv8 (Ultralytics, opcional) · Ollama / Gemini (opcional)

## Instalación (Windows / PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
# Opcional: detección automática con YOLO
.\.venv\Scripts\python.exe -m pip install -r requirements-yolo.txt
```

Para usar Gemini, copiá `.env.example` como `api.env` y poné tu propia clave.

## Uso

```powershell
.\.venv\Scripts\python.exe chat_fisica.py
```

Elegí un video, pulsá **Analizar**, calibrá y seleccioná el objeto. Los resultados se guardan en `resultados/` y se cargan en el chat.

Los videos del experimento no se incluyen en el repositorio por su tamaño. Guía completa en [`docs/USO.md`](docs/USO.md) y detalles del chat en [`docs/CHAT.md`](docs/CHAT.md).

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests
```

## Autores

- Ivan Houriet
- Tomás Arias
