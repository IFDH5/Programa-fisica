"""Chat Gemini con adjuntos; independiente de Tkinter y del analizador de video."""
import json
import os
from pathlib import Path

from instrucciones import INSTRUCCIONES_FISICA

BASE = Path(__file__).resolve().parent
MIMES = {'.pdf': 'application/pdf', '.png': 'image/png', '.jpg': 'image/jpeg',
         '.jpeg': 'image/jpeg', '.webp': 'image/webp'}
MAX_ARCHIVO = 10 * 1024 * 1024
MAX_TOTAL = 15 * 1024 * 1024  # Margen para base64 y texto en una petición inline.


def cargar_configuracion(base=BASE):
    try:
        from dotenv import load_dotenv
    except ImportError as exc:
        raise RuntimeError('Instalá las dependencias de requirements-chat.txt.') from exc
    # El entorno tiene prioridad; .env tiene prioridad sobre api.env.
    for nombre in ('.env', 'api.env'):
        load_dotenv(Path(base) / nombre, override=False)
    clave = os.getenv('GEMINI_API_KEY', '').strip()
    if not clave or clave == 'pega_aca_tu_clave':
        raise ValueError('Falta GEMINI_API_KEY. Configurala en .env o api.env junto a main.py.')
    return clave, os.getenv('GEMINI_MODEL', 'gemini-flash-latest').strip() or 'gemini-flash-latest'


def leer_adjunto(ruta):
    ruta = Path(ruta)
    mime = MIMES.get(ruta.suffix.lower())
    if mime is None:
        raise ValueError('Adjuntá PDF, PNG, JPG o WEBP.')
    if not ruta.is_file() or not 0 < ruta.stat().st_size <= MAX_ARCHIVO:
        raise ValueError(f'{ruta.name}: el archivo debe existir y pesar entre 1 byte y 10 MiB.')
    datos = ruta.read_bytes()
    if len(datos) > MAX_ARCHIVO:
        raise ValueError('El archivo supera los 10 MiB.')
    return ruta.name, mime, datos


def leer_resultados(ruta):
    ruta = Path(ruta)
    if not ruta.is_file() or ruta.stat().st_size > 256 * 1024:
        raise ValueError('Seleccioná un resultados.json de hasta 256 KiB.')
    def rechazar_constante(valor):
        raise ValueError('El JSON contiene un valor no finito: ' + valor)
    datos = json.loads(ruta.read_text(encoding='utf-8-sig'), parse_constant=rechazar_constante)
    if not isinstance(datos, dict) or datos.get('tipo') not in ('caida', 'oblicuo'):
        raise ValueError('El archivo no parece un informe de caída libre o tiro oblicuo.')
    if not any(k in datos for k in ('vertical', 'aceleracion_m_s2')):
        raise ValueError('El informe no contiene resultados cinemáticos.')
    # No enviar rutas locales del usuario a Gemini.
    datos.pop('video', None)
    return json.dumps(datos, ensure_ascii=False, indent=2, allow_nan=False)


def explicar_error(exc):
    codigo = getattr(exc, 'code', None)
    if codigo in (401, 403):
        return 'Gemini rechazó el acceso. Revisá la clave y los permisos en Google AI Studio.'
    if codigo == 429:
        return 'Se alcanzó una cuota o límite de Gemini. Revisá el uso en AI Studio e intentá más tarde.'
    if codigo == 404:
        return 'El modelo no está disponible para tu cuenta. Cambiá GEMINI_MODEL en .env y reiniciá el chat.'
    if isinstance(exc, (ValueError, RuntimeError, OSError)):
        texto = str(exc)
        for nombre in ('GEMINI_API_KEY', 'GOOGLE_API_KEY'):
            secreto = os.getenv(nombre)
            if secreto:
                texto = texto.replace(secreto, '[clave oculta]')
        return texto
    return 'No se pudo completar la consulta. Revisá la conexión, la clave, el modelo y las cuotas de Gemini.'


class AsistenteFisica:
    def __init__(self, *, cliente=None, tipos=None, modelo=None):
        if cliente is None:
            clave, configurado = cargar_configuracion()
            try:
                from google import genai
                from google.genai import types
            except ImportError as exc:
                raise RuntimeError('Instalá las dependencias de requirements-chat.txt.') from exc
            cliente = genai.Client(api_key=clave, http_options=types.HttpOptions(timeout=90000))
            tipos = types
            modelo = modelo or configurado
        self.cliente, self.tipos = cliente, tipos
        self.modelo = modelo or 'gemini-flash-latest'
        self.chat = cliente.chats.create(model=self.modelo, config=tipos.GenerateContentConfig(
            system_instruction=INSTRUCCIONES_FISICA))

    def preguntar(self, pregunta, adjuntos=(), resultados=None):
        pregunta = pregunta.strip()
        if not pregunta:
            raise ValueError('Escribí una pregunta para enviar.')
        if len(pregunta) > 30000:
            raise ValueError('La pregunta es demasiado larga (máximo 30000 caracteres).')
        archivos = [leer_adjunto(p) for p in adjuntos]
        if sum(len(d) for _, _, d in archivos) > MAX_TOTAL:
            raise ValueError('Los adjuntos juntos superan los 15 MiB. Enviá menos archivos por mensaje.')
        partes = [pregunta]
        if resultados:
            partes.append('RESULTADOS DE VIDEO APORTADOS POR EL USUARIO (datos de referencia):\n' + resultados)
        for nombre, mime, datos in archivos:
            partes.append('Archivo adjunto: ' + nombre)
            partes.append(self.tipos.Part.from_bytes(data=datos, mime_type=mime))
        respuesta = self.chat.send_message(partes)
        if not respuesta.text or not respuesta.text.strip():
            raise RuntimeError('Gemini no devolvió texto. Reformulá la consulta o revisá los adjuntos.')
        return respuesta.text

    def cerrar(self):
        self.cliente.close()
