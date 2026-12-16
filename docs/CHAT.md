# IA de Física I sin clave de API

El chat es una aplicación de escritorio con **Qwen 3.5 (4B) ejecutado localmente por Ollama**.
No pide cuentas, no carga `.env` ni `api.env` y no consume cuotas de Gemini.
Podés escribir normalmente en español y hacer repreguntas sobre el mismo ejercicio.

## Abrir en esta computadora

Doble clic en **Abrir IA Fisica.vbs**, que abre la aplicación sin terminal.
La versión compilada está en `distribucion/Fisica IA/Fisica IA.exe`.
También funciona desde el código:

```powershell
.\.venv\Scripts\python.exe chat_fisica.py
```

Al ejecutar desde el código, mantené Ollama abierto (desde el menú Inicio).
El ejecutable portable inicia su propio motor automáticamente. La primera respuesta carga el modelo
y puede tardar unos minutos; la velocidad depende del procesador y la GPU.

## Compartir sin instalar Python ni Ollama

Pasá **`distribucion/Fisica-IA-Windows.zip`** a la otra computadora.
La otra persona debe **extraer todo** y abrir **`Fisica IA.exe`**.
Se abre solamente la ventana de la aplicación; el motor incluido funciona en segundo plano.
Conservá las carpetas `_internal`, `motor` y `modelos` junto al ejecutable.
Incluye el modelo y un motor CPU para Windows 10/11 de 64 bits. Se recomiendan 16 GB de RAM.
No incluye tus credenciales, conversaciones ni el código fuente del proyecto como archivos `.py`.
Más detalles en `LEEME_PORTABLE.txt`.

Para reconstruir el ZIP desde el código (requiere las dependencias de análisis, PyInstaller,
Ollama instalado y `qwen3.5:4b` descargado):

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\.venv\Scripts\python.exe empaquetar.py
```

## Instalar desde el código en otra computadora (Windows)

1. Instalá Python 3.11 o superior, con Tkinter y Python agregado al PATH.
2. Instalá [Ollama](https://ollama.com/download/windows) y abrilo.
3. En PowerShell ejecutá `ollama pull qwen3.5:4b` (descarga aproximadamente 3.3 GB).
4. Copiá el proyecto **sin `.env`, `api.env` ni `.venv`**. En esa carpeta ejecutá:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-chat.txt
```

5. Abrí **Abrir IA Fisica.vbs**.

Se recomiendan 16 GB de RAM y varios GB libres para el modelo. Internet se necesita
para instalar y descargar; después el chat local puede responder sin conexión.
Estos pasos son para desarrollar desde el código. Quien reciba el ZIP portable
solo necesita extraerlo y abrir el ejecutable. No necesita tu API ni una API propia.

## Uso

- Escribí por ejemplo: «No entiendo la diferencia entre velocidad y aceleración».
- Pulsá **Enviar** o **Ctrl+Enter**; Enter agrega una línea.
- **Nuevo chat** reinicia la conversación. **Guardar conversación** exporta el texto a JSON.
- Podés adjuntar PNG, JPG, WEBP y PDFs (10 MiB por archivo, 15 MiB por envío).
- Las imágenes se envían al modelo local con visión. De los PDFs solo se extrae texto:
  para gráficos, fórmulas mal extraídas o páginas escaneadas, adjuntá una imagen.
- El texto por consulta tiene un límite de 18000 caracteres y el historial de 24000;
  la aplicación avisa cuando debés dividir un documento o iniciar otro chat.
- **Ver fórmulas en navegador** muestra LaTeX con MathJax; esa visualización requiere
  internet para cargar MathJax. La conversación normal no lo requiere.

## Videos

Instalá además `requirements.txt` para usar el analizador. Los botones de caída libre
y básquet abren el análisis en otro proceso. Al terminar, adjuntá su `resultados.json`
y preguntá por las mediciones. La IA interpreta el informe; OpenCV/NumPy/SciPy realizan
el análisis del video. Las respuestas del modelo pueden contener errores de cálculo.

### Diagrama de cuerpo libre durante el movimiento

Los dos análisis muestran una flecha **P = mg**, anclada al centro detectado de la
pelota y dirigida hacia abajo. Aparece desde la primera detección, durante el análisis
en vivo y al reproducir, pausar o recorrer los resultados cuadro a cuadro. Si falta
una detección, no se dibuja una fuerza sobre una posición inventada.

El DCL representa **vuelo libre ideal sin aire**: en básquet el peso sigue hacia abajo
al subir, en la cima y al bajar. No representa contactos con mano, aro o suelo.
Como no se midió la masa, el peso queda simbólico; la gravedad de referencia de
9.81 m/s² no reemplaza la aceleración experimental del ajuste.

El informe `resultados.json` incluye `diagrama_cuerpo_libre`. Adjuntalo al chat y
preguntá, por ejemplo: «¿Por qué el peso apunta hacia abajo cuando la pelota sube?».
La superposición se dibuja localmente con OpenCV y la explicación usa Ollama.

Para probar cambios del código, abrí **Abrir IA Fisica.vbs** o **Abrir IA Fisica.bat**.
El acceso `.vbs` usa el código actualizado si existe el entorno `.venv`; en caso
contrario usa el ejecutable portable. El portable requiere reconstruirse con
`empaquetar.py` para incorporar cambios nuevos.

### Dinámica con masa ingresada

Al pulsar **Analizar caída libre** o **Analizar básquet**, la aplicación pide solamente la masa
en **kg**. El tiempo se obtiene automáticamente, sin preguntar FPS. Por ejemplo, una masa
medida de 600 g se ingresa como `0.600`. Cancelar cierra el diálogo sin lanzar el análisis.
Caída usa los rótulos calibrados; básquet usa los FPS del archivo para reproducir y
seguir la pelota. Como esos FPS no confirman la velocidad física de una toma en
cámara lenta, en básquet se calcula el peso y se mantiene el DCL, sin inventar
fuerzas netas físicas. Los FPS físicos siguen siendo una opción avanzada de terminal.

Con masa y tiempo disponibles, el panel actualiza en cada detección:

- Peso `P=mg` y fuerza neta `F=ma`, con componentes x e y.
- Fuerza residual `F_neta-P` (no equivale automáticamente a resistencia del aire).
- Cantidad de movimiento `p=mv` e impulso `I=Δp`.
- Energía cinética, potencial y mecánica; `Ep=0` en la primera posición ajustada.
- Trabajo neto, trabajo del peso y potencia instantánea `F·v`.

La flecha del peso sigue a la pelota. Un recuadro separado muestra la dirección de
la resultante: **no es una fuerza adicional que se sume al peso**.
Además, un recuadro en la esquina superior derecha del video muestra el **diagrama
de cuerpo libre**, con la pelota aislada, la flecha del peso y su valor en newtons.
El peso numérico aparece desde la primera detección cuando se ingresó la masa.
En el modelo ideal elegido, el DCL explicita `ΣFx=0`, `ΣFy=Py`, `ax=0` y
`ay=±g`, con el signo del eje de cada video. También indica que normal, fuerza de
la mano y arrastre son cero durante el vuelo sin contacto y sin aire. No se dibujan
flechas de fuerzas nulas ni una supuesta fuerza que empuje la pelota después de soltarla.
Se usa un ajuste cuadrático independiente en ambos ejes, sin imponer `ax=0`.
La aceleración y fuerza son constantes dentro de ese ajuste; en vivo se actualizan
con los puntos disponibles, mientras energía, impulso y cantidad de movimiento
cambian con el cuadro. Estos son valores inferidos del ajuste, no sensores de fuerza.

`mediciones.csv` contiene todas las magnitudes por detección, incluido el trabajo
residual y la potencia del peso. `resultados.json` incluye inicio, mitad y fin para
consultarlos con Ollama sin saturar el contexto. El análisis automático final también
compara arrastre lineal/cuadrático cuando hay masa, tiempo físico y suficientes datos;
un indicio de arrastre no es una demostración. Este informe de arrastre usa y hacia
arriba; el panel de caída conserva y hacia abajo. No hay datos de giro ni impactos
para calcular energía rotacional, torque, fuerzas de contacto o rebotes.

Desde terminal, por ejemplo (reemplazá la masa por la medida):

```powershell
.\.venv\Scripts\python.exe main.py --tipo caida --masa 0.600
```

En básquet agregá `--fps` con los FPS físicos conocidos. `--g-referencia` permite
cambiar la gravedad teórica empleada para peso y energía potencial.

## Problemas frecuentes

- **No se pudo completar la consulta local:** abrí Ollama y reintentá.
- **Falta el modelo:** ejecutá `ollama pull qwen3.5:4b`.
- **Respuesta lenta:** cerrá aplicaciones pesadas; cargar el modelo por primera vez tarda más.
- **PDF sin texto:** adjuntá las páginas como imágenes.

La integración anterior de Gemini queda disponible para uso explícito desde `agente.py`,
con dependencias opcionales en `requirements-gemini.txt`. La ventana usa únicamente la IA local.

## Pruebas

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Las pruebas antiguas de Gemini requieren también `requirements-gemini.txt`.
