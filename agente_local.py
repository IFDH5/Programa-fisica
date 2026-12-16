"""Tutor local con Ollama: no carga credenciales ni usa servicios de nube."""
import base64
import io
import json
from urllib import error, request

from agente import leer_adjunto, MAX_TOTAL
from instrucciones import INSTRUCCIONES_FISICA
from motor_portable import url_motor


class AsistenteLocal:
    def __init__(self):
        self.modelo = 'qwen3.5:4b'
        self.mensajes = [{'role': 'system', 'content': INSTRUCCIONES_FISICA}]

    def preguntar(self, pregunta, adjuntos=(), resultados=None):
        pregunta = pregunta.strip()
        if not pregunta:
            raise ValueError('Escribí una pregunta para enviar.')
        archivos = [leer_adjunto(p) for p in adjuntos]
        if sum(len(datos) for _, _, datos in archivos) > MAX_TOTAL:
            raise ValueError('Los adjuntos juntos superan los 15 MiB.')
        partes = [pregunta]
        imagenes = []
        if resultados:
            partes.append('RESULTADOS DE VIDEO APORTADOS POR EL USUARIO:\n' + resultados)
        for nombre, mime, datos in archivos:
            if mime == 'application/pdf':
                partes.append(self._leer_pdf(nombre, datos))
            else:
                partes.append('Imagen adjunta: ' + nombre)
                imagenes.append(base64.b64encode(datos).decode('ascii'))
        contenido = '\n\n'.join(partes)
        if len(contenido) > 18000:
            raise ValueError('La consulta y los documentos son demasiado largos para el modelo local. Enviá hasta 18000 caracteres por consulta o dividí el PDF.')
        mensaje = {'role': 'user', 'content': contenido}
        if imagenes:
            mensaje['images'] = imagenes
        # No descartar contexto silenciosamente ni guardar turnos fallidos.
        if sum(len(m['content']) for m in self.mensajes) + len(contenido) > 24000:
            raise ValueError('Este chat alcanzó su límite de contexto local. Abrí Nuevo chat y adjuntá el material relevante.')
        payload = {'model': self.modelo, 'messages': self.mensajes + [mensaje],
                   'stream': False, 'think': False,
                   'options': {'temperature': 0.2, 'num_ctx': 16384, 'num_predict': 1800}}
        peticion = request.Request(url_motor() + '/api/chat',
            data=json.dumps(payload).encode('utf-8'), headers={'Content-Type': 'application/json'})
        try:
            # Evitar que un proxy del sistema intercepte las consultas locales.
            with request.build_opener(request.ProxyHandler({})).open(peticion, timeout=600) as respuesta:
                datos = json.load(respuesta)
        except error.HTTPError as exc:
            if exc.code == 404:
                raise RuntimeError('Falta el modelo local. Ejecutá: ollama pull qwen3.5:4b') from exc
            raise RuntimeError('Ollama no pudo generar la respuesta. Revisá que haya memoria disponible y reiniciá Ollama.') from exc
        except (error.URLError, OSError) as exc:
            raise RuntimeError('No se pudo completar la consulta local. Abrí Ollama desde Inicio y reintentá. La primera respuesta puede tardar unos minutos.') from exc
        except (ValueError, UnicodeError) as exc:
            raise RuntimeError('Ollama devolvió una respuesta inválida. Reinicialo y reintentá.') from exc
        respuesta = datos.get('message', {}).get('content', '').strip()
        if not respuesta:
            raise RuntimeError('La IA local no devolvió texto. Reformulá la consulta.')
        if datos.get('done_reason') == 'length':
            respuesta += '\n\n[Se alcanzó el límite de respuesta. Podés pedir «continuá».]'
        # El informe activo se reenvía en cada consulta desde la interfaz; no duplicarlo
        # en el historial permite repreguntar sin agotar el contexto con el mismo JSON.
        guardado = dict(mensaje)
        if resultados:
            guardado['content'] = contenido.replace('RESULTADOS DE VIDEO APORTADOS POR EL USUARIO:\n' + resultados,
                                                    '[Consulta sobre el informe de video adjunto en este turno.]')
        self.mensajes.extend([guardado, {'role': 'assistant', 'content': respuesta}])
        return respuesta

    @staticmethod
    def _leer_pdf(nombre, datos):
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise RuntimeError('Para leer PDFs, instalá requirements-chat.txt.') from exc
        try:
            lector = PdfReader(io.BytesIO(datos))
            if lector.is_encrypted:
                raise ValueError('El PDF tiene contraseña. Adjuntá una copia desbloqueada.')
            paginas = []
            cantidad = 0
            for numero, pagina in enumerate(lector.pages, 1):
                texto = (pagina.extract_text() or '').strip()
                if not texto:
                    raise ValueError(f'{nombre}, página {numero}: no tiene texto extraíble. Adjuntá esa página como imagen.')
                cantidad += len(texto)
                if cantidad > 18000:
                    raise ValueError('El PDF es demasiado largo. Dividilo en fragmentos más pequeños.')
                paginas.append(f'Página {numero}:\n{texto}')
            if not paginas:
                raise ValueError('El PDF no contiene páginas.')
            return 'Texto extraído de ' + nombre + ' (no incluye sus gráficos):\n' + '\n'.join(paginas)
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError('No se pudo leer el PDF. Probá adjuntar las páginas como imágenes.') from exc

    def cerrar(self):
        self.mensajes.clear()
