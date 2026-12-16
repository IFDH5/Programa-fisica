# Correcciones del proyecto de Física

## Qué se corrigió

1. El video original de caída libre usaba AV1. OpenCV podía abrir el archivo,
   pero fallaba al decodificar cuadros en el entorno de verificación. Se convirtió
   a H.264 sin pérdida. FFmpeg framemd5 confirmó igualdad de todos los cuadros
   YUV420P y sus marcas temporales. El perfil conserva ambas firmas SHA-256.
2. FPS nulos, negativos o no finitos se rechazan antes de medir; en básquet
   `--fps 0` ya no se sustituye silenciosamente por los FPS del archivo.
3. FPS y factor de ralentización son excluyentes. Inicio y fin se piden juntos
   también en el modo automático.
4. `--no-mostrar` exige intervalo, longitud, referencia, origen y selección
   del objeto por argumentos cuando corresponde. No abre selectores ocultos.
   Si falta YOLO, informa el problema sin pasar al marcado manual sin ventanas.
5. El resumen automático distingue la componente vertical vy de la rapidez.
   Se añadieron campos de rapidez inicial y final sin cambiar el significado
   de los campos históricos de componente vertical.
6. El panel de caída libre identifica si el tiempo proviene de rótulos o de
   FPS indicados por el usuario.
7. La opción de comparación con Grupo 7 ya no se ignora en modo automático:
   informa que requiere datos CSV o métodos interactivos con ejes compatibles.

## Validación

- Python 3.12, OpenCV 5.0.0, NumPy, SciPy y Matplotlib en Linux.
- 40 pruebas unitarias e integración aprobadas (32 existentes y 8 nuevas).
- Ambos MP4 analizados completamente con `--no-mostrar`.
- Caída libre: 176 detecciones; aceleración ajustada
  10.1517 m/s² hacia abajo;
  duración física estimada 0.7219 s.
- Básquet: 49 detecciones; aceleración vertical
  -2.3248 m/s² referida al tiempo de reproducción.
- Pruebas de controles de reproducción con eventos simulados.
  No se verificaron manualmente las ventanas de Windows ni el modelo YOLO real.

## Ejecutar en Windows

Extraiga el ZIP en una carpeta nueva. Si quiere incorporar los cambios a su
repositorio, copie los archivos sobre su carpeta original conservando su .git.
No se incluyen entornos virtuales, historial Git ni claves.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Pruebas sin ventanas:

```powershell
.\.venv\Scripts\python.exe main.py --tipo caida --no-mostrar
.\.venv\Scripts\python.exe main.py --tipo oblicuo --no-mostrar
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Límites de las mediciones

La corrección no fuerza g=9.81. La escala del básquet sigue siendo aproximada
y su reloj físico no está verificado: no interprete sus velocidades como
velocidades reales del lanzamiento sin indicar FPS físicos o ralentización
conocidos. La aceleración horizontal cero sigue siendo un supuesto del modelo.

Se añadió un chat independiente conectado con Gemini. El analizador de video
conserva sus cálculos locales. Instalación y uso: README_CHAT.md.

Archivos nuevos: agente.py, instrucciones.py, chat_fisica.py, requirements-chat.txt
y .env.example. main.py acepta --chat. .gitignore excluye api.env y otros *.env.

Los adjuntos son PDF o imágenes, de hasta 10 MiB cada uno y 15 MiB por envío.
Las pruebas del SDK usan cliente simulado, sin llamadas reales autenticadas.
