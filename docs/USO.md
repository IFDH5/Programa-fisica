# Análisis de caída libre y tiro oblicuo

## Video y chat integrados

Ejecutá `.\.venv\Scripts\python.exe chat_fisica.py`. Elegí un archivo de las
carpetas `VIDEOS-GRUPO-7` o `VIDEOS-GRUPO-7-2do` y pulsá **Analizar elegido**.
**Subir video** permite elegir otro archivo y su tipo de movimiento.

Para estos videos se prepara la calibración: origen, distancia conocida, FPS
físicos y tramo de vuelo sin contactos. Después se selecciona el objeto para el
seguimiento. Los perfiles automáticos históricos solo corresponden a
`caida_libre.mp4` y `tiro_oblicuo.mp4`, si esos archivos están disponibles;
no se aplican a los videos del grupo.

La masa es opcional: **Cancelar** en la pregunta de masa continúa con N/kg y
J/kg. Con masa se muestran N y J. El reproductor individual muestra movimiento,
estadísticas y DCL ideal: peso hacia abajo durante todo el vuelo. Para analizar
otro video, cerrá el reproductor anterior.

Los resultados se cargan automáticamente en el chat al guardarse, incluso si
el reproductor sigue abierto. El selector junto a los adjuntos permite volver
a un experimento analizado durante la sesión. Podés preguntar, por ejemplo:
“¿qué velocidad tiene al final?”, “explicame las fuerzas” o “¿cómo cambia la
energía?”. El informe activo se conserva entre preguntas. Cada ejecución guarda
sus archivos en una carpeta independiente dentro de `resultados/`.

Las magnitudes dependen de la calibración y del reloj físico indicado. No se
infieren fuerzas de impacto ni rotación con el modelo de vuelo libre.

Mide posiciones en un video, convierte píxeles a metros y ajusta:

```text
x(t) = x0 + vx*t
y(t) = y0 + v0y*t - g*t²/2
```

Al iniciar se elige entre los dos videos incluidos: **tiro oblicuo (básquet)** y
**caída libre**. Para ambos se muestran tiempo, posición x/y, velocidad vx/vy
y aceleración ax/ay junto al video, y se guardan las mediciones en CSV.

## Instalación (Windows / PowerShell)

El modo automático utiliza OpenCV, NumPy, SciPy y Matplotlib.
La corrección fue probada con Python 3.12; use un entorno separado para instalar las dependencias.
El método opcional YOLO también requiere PyTorch y una versión compatible de Python.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Opcional, para detección automática (en un entorno compatible con PyTorch):

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-yolo.txt
```

`yolov8n.pt` es el modelo predeterminado. Se puede elegir otro con `--modelo`.
YOLO reconoce las clases de su entrenamiento: no detecta necesariamente una
bolita pequeña o un objeto arbitrario. Si no reconoce el objeto, use modo manual.

## Ejecutar

Desde la carpeta del proyecto:

```powershell
.\.venv\Scripts\python.exe main.py
```

Se abre una ventana con dos botones:

- **Tiro oblicuo — tiro al aro de básquet:** abre `tiro_oblicuo.mp4`, salta la
  introducción y sigue automáticamente la pelota en el tramo de vuelo de la primera
  toma (cuadros 390–438), antes de llegar al aro. No pide clics ni ingresar datos.
  El eje y es positivo hacia arriba. La escala es aproximada y el tiempo es el del
  archivo; los detalles están en la sección de referencias de básquet.
- **Caída libre:** abre `caida_libre.mp4`, detecta automáticamente el disco naranja
  y utiliza la regla y las referencias de tiempo del perfil incluido.
  El eje y es positivo hacia abajo, siguiendo la regla del video.

**Mientras se reproduce el video**, el programa detecta el objeto y calcula con
las mediciones acumuladas. A la izquierda se ve el video y su trayectoria; a la
derecha aparecen tiempo, x/y, vx/vy, rapidez, ax/ay y gráficos que se actualizan.
Espera seis detecciones antes de mostrar el primer ajuste. Los resultados en vivo
son provisionales y se refinan a medida que avanza el video.
Al terminar guarda los resultados y deja el panel final pausado: **R** repite el
tramo y el deslizador permite revisar los valores de cada cuadro con el ajuste final.
Las velocidades y aceleraciones se calculan con el modelo ajustado a las posiciones;
ax = 0 es un supuesto del modelo ideal, no una medición independiente.
Los resultados se guardan por separado en `resultados/tiro_oblicuo/` y
`resultados/caida_libre/`. Puede elegir directamente sin abrir el selector:

```powershell
.\.venv\Scripts\python.exe main.py --tipo oblicuo
.\.venv\Scripts\python.exe main.py --tipo caida
.\.venv\Scripts\python.exe main.py --tipo caida --no-mostrar
```

También se reconoce el tipo al pasar `tiro_oblicuo.mp4` o `caida_libre.mp4` como
argumento. Para otro nombre de archivo, indique `--tipo` explícitamente.

Controles de la reproducción automática de ambos videos:

- **Espacio:** pausa/reanudar. **Esc:** cerrar. **R:** repetir en el panel final.
- Arrastre la barra **Recorrer tramo** para volver atrás o avanzar: el video se
  pausa y el panel muestra tiempo, posición y velocidad del cuadro elegido.
  Toda la barra corresponde al tramo medido, tanto en básquet como en caída libre.
- **Flecha izquierda / derecha:** retroceder o avanzar un cuadro, en pausa.
  **Espacio** reanuda desde la posición elegida.
- La velocidad y aceleración provienen de un ajuste a las posiciones medidas.
- El recorrido corresponde al tramo visible, no a una predicción del impacto.
- `--no-mostrar` calcula y guarda sin abrir ventanas en ambos modos automáticos.

### Referencias del video de básquet

`tiro_oblicuo.perfil.json` identifica por SHA-256 el archivo incluido y guarda el
tramo, una zona inicial de búsqueda y una referencia visual. Cada ejecución vuelve
a detectar el centro por color y diferencia con el fondo; no contiene una
trayectoria ni resultados prefijados. Si se pierde la pelota, no se inventan puntos.

La escala usa el diámetro visible de aproximadamente 45 px en el cuadro 408 y
**supone una pelota de tamaño 7, de 0.239 m de diámetro**. Las posiciones en metros
son aproximadas: no se corrige la perspectiva de la cámara televisiva. El origen
es la primera detección, no el suelo ni el instante exacto de liberación.

El video está editado y no proporciona un reloj físico verificable para el vuelo.
Por defecto se calculan segundos de reproducción y las velocidades/aceleraciones
correspondientes a ese tiempo. El panel lo indica; `fps_fisicos` se guarda como
`null`. Con un factor de cámara lenta conocido, use `--factor-lento N`, o `--fps`
con los FPS físicos. No se deduce ese factor suponiendo g = 9.81.

El modo automático analiza la primera toma. Para otro tramo o una calibración
propia, use `--metodo opencv`, `--metodo manual` o `--metodo yolo`.

### Referencias del MP4 incluido

`caida_libre.perfil.json` contiene las marcas de la regla en metros y los rótulos
de tiempo de 0.0 a 0.7 s, **leídos visualmente del video durante la preparación**.
No contiene posiciones de la trayectoria ni resultados prefijados: el programa
vuelve a detectar y medir el objeto en cada ejecución. No es un OCR genérico.
El perfil se aplica únicamente al archivo verificado mediante SHA-256.
El MP4 distribuido se convirtió de AV1 a H.264 sin pérdida para permitir su lectura
en OpenCV. Se verificaron los mismos cuadros YUV y tiempos; el perfil conserva
el hash del original y el de la versión compatible.

El ajuste de los rótulos da aproximadamente **242.43 cuadros por segundo físico**,
frente a los 30 FPS de reproducción. Es una estimación desde las anotaciones del
video, no una lectura de la cámara original. Se supone ralentización uniforme.
La regla se interpola entre marcas; se extrapola ligeramente en sus extremos.
El eje y es positivo **hacia abajo**, con origen en el cero de la regla; el centro
inicial está por encima de ese cero y su coordenada y es negativa.

La incertidumbre del ajuste no incluye errores de la regla, del reloj, perspectiva
o pequeños movimientos de la cámara. Las referencias y su procedencia se guardan
en `resultados.json`. Puede reemplazar el tiempo con `--fps` o `--factor-lento`
si dispone de un dato más preciso.

Se generan `mediciones.csv`, `resultados.json`, `resumen.txt` y `graficos.png` en
`resultados/caida_libre/`. Contienen posiciones medidas, tiempo, valores del modelo, posición
inicial, velocidad inicial/final, recorrido, descenso medido y aceleración.

## Modos interactivos para otros experimentos

Para elegir otros métodos (los pasos siguientes corresponden a estos modos):

```powershell
.\.venv\Scripts\python.exe main.py caida_libre.mp4 --metodo manual --tipo caida
.\.venv\Scripts\python.exe main.py tiro_oblicuo.mp4 --tipo oblicuo --metodo yolo --salida resultados_oblicuo
```

El video de tiro oblicuo de básquet está incluido en el proyecto.

1. **Tiempo e intervalo:** indique el factor de cámara lenta en la ventana inicial
   (1 para velocidad normal). Luego mueva el deslizador al primer cuadro después de liberar el
   objeto y pulse Enter. Seleccione el último cuadro antes del contacto y pulse
   Enter otra vez. La numeración comienza en cero. También puede usar
   `--inicio 20 --fin 50` (valores ilustrativos).
2. **Escala:** ingrese la longitud real de una referencia visible, en **metros**,
   y haga clic en sus dos extremos en el primer cuadro del intervalo.
3. **Origen:** haga clic en un punto de referencia; se recomienda el nivel del
   suelo. El eje y queda positivo hacia arriba y x hacia la derecha.
4. **Objeto:** en OpenCV, dibuje un rectángulo ajustado alrededor del objeto
   (incluyendo su contorno) y pulse Enter. Se muestra el video con el rectángulo
   y la trayectoria. El seguimiento compara su apariencia en cuadros sucesivos;
   si la semejanza baja de `--umbral-seguimiento` (0.65), se detiene. Revise que
   siga al objeto correcto; si cambia mucho de forma o se confunde con el fondo,
   use el modo manual. Esc cancela. Puede dar `--roi X Y ANCHO ALTO` en píxeles
   originales para evitar la selección inicial.
   En YOLO, dibuje un rectángulo alrededor del objeto y pulse Enter.
   Se conserva el ID inicialmente seleccionado; los cuadros donde se pierde
   se omiten, sin comprimir el tiempo. Revise los residuos para detectar fallos.
   En modo manual haga clic en el centro en cada cuadro y pulse Enter;
   Espacio omite un cuadro, Esc cancela. `--paso 2` marca uno de cada dos cuadros.
5. Se necesitan al menos **6 mediciones**. Se guardan en la subcarpeta del experimento
   dentro de `resultados/`, o en la carpeta indicada con `--salida`.

### Archivos de salida

- `mediciones.csv`: posiciones originales, metros, errores, tiempos y valores del modelo.
- `resultados.json`: parámetros, covarianzas, comparación con g de referencia,
  incertidumbres, calibración y observaciones.
- `resumen.txt`: magnitudes con unidades.
- `graficos.png`: trayectoria, posiciones, velocidades, rapidez, aceleraciones del modelo y residuos.

Volver a ejecutar en la misma carpeta de salida reemplaza estos cuatro archivos.
Use `--salida otra_carpeta` para conservar experimentos distintos.
Al terminar se abre una ventana con el video, la trayectoria medida, los gráficos
y el resumen de resultados. Puede reproducir/pausar o desplazarse por los cuadros;
se muestran el tiempo físico, la posición medida y la velocidad del ajuste.
La reproducción conserva la velocidad del archivo para poder revisar la caída.
`--no-mostrar` desactiva la vista del seguimiento
y la ventana de gráficos, pero conserva los archivos de salida. No se generan mediciones sintéticas como
sustituto de un video o de detecciones faltantes.

## Parámetros físicos e incertidumbres de los modos interactivos

- Cámara fija, perpendicular al plano del movimiento y con vertical de imagen
  alineada con la gravedad. Referencia y objeto deben estar en el mismo plano.
- El video debe tener FPS constantes. En cámara lenta, use `--fps` con la tasa
  real de adquisición **de los cuadros conservados**, no necesariamente la de
  reproducción. No se modela incertidumbre temporal ni perspectiva.
- Alternativamente use `--factor-lento N`: FPS físicos = FPS del archivo × N.
  No se permite combinarlo con `--fps`. El factor debe ser uniforme en el tramo;
  videos con rampas de velocidad o cuadros interpolados requieren el original.
  Sin estas opciones se pregunta el factor en una ventana. Con `--no-mostrar`
  es obligatorio indicar una de ellas, incluso `--factor-lento 1` para video normal.
- `--longitud`: distancia de referencia en metros.
- `--sigma-px`: desviación estándar estimada de localización por eje, en píxeles
  (por defecto **1 px, una suposición que debe revisarse**). También se utiliza
  para localizar los extremos de la referencia.
- `--sigma-longitud`: incertidumbre estándar de la longitud, en metros.
- `--sigma-origen-px`: incertidumbre estándar del origen, por eje.
- Escala y origen se propagan como errores comunes, después del ajuste. Se
  conserva la correlación entre parámetros para propagar las magnitudes.
- Si `--sigma-px 0`, los errores de ajuste se estiman desde los residuos.
- `--y-piso`: nivel final del **centro del objeto**, en metros respecto al origen;
  por defecto 0. Para una pelota cuyo centro toca a una altura igual al radio
  sobre el suelo, use ese radio si eligió el suelo como origen.
  Este nivel se considera exacto; su incertidumbre no está incluida.
- `--g-referencia`: valor de comparación, por defecto 9.81 m/s².

Las velocidades iniciales se refieren al cuadro `--inicio`. La caída desde
reposo debería dar vx y v0y compatibles con cero si ese instante se eligió bien.
El alcance es una distancia no negativa; el desplazamiento horizontal conserva
su signo. La altura máxima es respecto al origen. El ángulo se mide desde +x;
si la rapidez es cercana a cero, el ángulo no tiene interpretación estable.

Tiempo de vuelo y alcance son **predicciones del modelo ideal**, no mediciones
independientes del impacto. No se informan si g o las condiciones de vuelo son
inválidas. Se informa la fracción válida del muestreo de incertidumbres y se
rechaza la propagación si más del 10% de las muestras son no físicas.

Una desaceleración horizontal es solo un indicio: también puede provenir de
errores de seguimiento, cámara o perspectiva. Un chi cuadrado reducido alto
indica desacuerdo con el modelo o incertidumbres subestimadas.

## Reutilizar mediciones / ejecución sin ventanas

`--datos-csv mediciones.csv` acepta columnas `fotograma,x,y` en píxeles. Para
evitar toda interacción, indique además `--inicio`, `--fin`, `--longitud`,
`--referencia X1 Y1 X2 Y2` y `--origen X Y`. Use valores reales de su experimento.
También puede pasar `--punto-objeto X Y` para elegir el objeto YOLO sin dibujar.
Para OpenCV, use `--roi X Y ANCHO ALTO`. Agregue `--no-mostrar` para ejecutar
sin ventanas una vez indicados todos los datos de selección y calibración.

```powershell
.\.venv\Scripts\python.exe main.py --help
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Comparación con el Grupo 7

La comparación está disponible para modos interactivos o `--datos-csv`; los perfiles
automáticos tienen convenciones y escalas propias y rechazan esta opción.
La comparación es opcional. Agregue `--grupo7-json grupo7.json` al comando de
ejecución. Se guarda en `resultados.json`, bajo `comparacion_grupo7`, y se resume
en `resumen.txt`. Sin esa opción, el análisis funciona como antes.

Formatos aceptados:

- Un `resultados.json` generado por este programa (compara parámetros).
- Un objeto plano como `{"g": 9.8, "sigma_g": 0.1, "vx": 3, "sigma_vx": 0.05}`.
- Una lista de al menos dos mediciones con `tiempo_s` (o `t`), `x_m`, `y_m`,
  `sigma_x_m` y `sigma_y_m` (compara trayectorias).
- Un objeto con `mediciones` (la lista) y `parametros` (los parámetros planos
  o el informe completo) para realizar ambas comparaciones.

Los tiempos deben estar ordenados y no repetirse. Ambas trayectorias deben usar
los mismos ejes, origen, unidades y comienzo del tiempo. Solo se compara el
intervalo común; no se extrapola. Se interpola linealmente la trayectoria del
Grupo 7 y, conservadoramente, su incertidumbre. Esta aproximación no modela el
error de interpolación entre muestras muy separadas.

Las incertidumbres faltantes no se inventan. Sin incertidumbre suficiente,
la compatibilidad queda indeterminada (`null` en JSON). Las comparaciones
suponen errores independientes entre grupos. Los z por punto son diagnósticos,
no una prueba estadística global de las trayectorias. `compatibles` solo es
verdadero si todos los puntos de ambos ejes tienen z definido y menor o igual
a 2; una discrepancia conocida lo hace falso, y los casos restantes son `null`.

## Organización

- `video.py`: metadatos, cuadros y selección de intervalo.
- `deteccion.py`: seguimiento OpenCV por plantilla, YOLO por ID y marcado manual.
- `calibracion.py`: escala, origen y conversión a metros.
- `cinematica.py`: ajustes, incertidumbres y magnitudes.
- `comparacion.py`: comparación con gravedad de referencia y caída desde reposo.
- `visualizacion.py`: visualización de mediciones y ajustes (unifica los antiguos
  `Graficos.py` y `graficos.py`, cuyos nombres colisionaban en Windows).
- `main.py`: interfaz de consola e integración.
- `automatico.py`: detección del disco, calibración desde el perfil y análisis sin clics.
- `basket.py`: detección de la pelota y cinemática del básquet sin clics.
- `tiro_oblicuo.perfil.json`: tramo y referencia aproximada del video de básquet verificado.
- `caida_libre.perfil.json`: referencias visuales verificadas del MP4 incluido.

## Correcciones incluidas

- Video de caída libre H.264 sin pérdida para evitar fallos de decodificación AV1.
- Validación de FPS, factor de ralentización e intervalo antes de abrir ventanas.
- `--no-mostrar` exige selección y calibración por argumentos; no abre selectores
  ni cambia silenciosamente de YOLO a marcado manual.
- Resumen automático: componente vertical vy separada de la rapidez total.
  Los campos históricos `velocidad_inicial_m_s` y `velocidad_final_m_s` conservan
  su significado de componente vertical por compatibilidad; `rapidez_inicial_m_s`
  y `rapidez_final_m_s` son las magnitudes de la velocidad.
- El panel distingue tiempo desde rótulos y FPS indicados por el usuario.
- 40 pruebas automatizadas; análisis completo verificado con ambos MP4 incluidos.

Consulte `CAMBIOS.md` para ver la validación y las limitaciones.

## Chat con Gemini

Además del analizador, el proyecto incluye un chat con historial, imágenes, PDFs
y consultas sobre resultados JSON. Ver docs/CHAT.md para instalar y configurar.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-chat.txt
.\.venv\Scripts\python.exe chat_fisica.py
```
