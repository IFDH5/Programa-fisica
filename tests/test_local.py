"""Contrato local: historial, errores y adjuntos sin credenciales."""
import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from agente_local import AsistenteLocal


class LocalTests(unittest.TestCase):
    @patch('agente_local.request.build_opener')
    def test_historial_y_conexion_solo_local(self, abrir):
        abrir.return_value.open.side_effect = [
            io.BytesIO(json.dumps({'message': {'content': texto}}).encode())
            for texto in ('La aceleración cambia la velocidad.', 'Sí, al frenar también.')]
        with patch.dict('os.environ', {}, clear=True):
            agente = AsistenteLocal()
            agente.preguntar('¿Qué es acelerar?')
            agente.preguntar('¿Y frenar?')
        peticion = abrir.return_value.open.call_args.args[0]
        self.assertEqual(peticion.full_url, 'http://127.0.0.1:11434/api/chat')
        mensajes = json.loads(peticion.data)['messages']
        self.assertEqual([m['role'] for m in mensajes], ['system', 'user', 'assistant', 'user'])
        self.assertIn('cambia la velocidad', mensajes[2]['content'])
        agente.cerrar()
        self.assertEqual(agente.mensajes, [])

    @patch('agente_local.request.build_opener')
    def test_errores_no_guardan_turno_fallido(self, abrir):
        agente = AsistenteLocal()
        for exc, texto in [(URLError('offline'), 'Abrí Ollama'),
                           (HTTPError('local', 404, '', {}, None), 'ollama pull')]:
            abrir.return_value.open.side_effect = exc
            with self.assertRaisesRegex(RuntimeError, texto):
                agente.preguntar('hola')
            self.assertEqual(len(agente.mensajes), 1)
        abrir.return_value.open.side_effect = None
        abrir.return_value.open.return_value = io.BytesIO(b'{"message":{"content":""}}')
        with self.assertRaisesRegex(RuntimeError, 'no devolvió texto'):
            agente.preguntar('hola')
        self.assertEqual(len(agente.mensajes), 1)

    @patch('agente_local.request.build_opener')
    @patch('agente_local.leer_adjunto', return_value=('imagen.png', 'image/png', b'imagen'))
    def test_imagen_y_resultados(self, leer, abrir):
        abrir.return_value.open.return_value = io.BytesIO(b'{"message":{"content":"Explicacion"}}')
        AsistenteLocal().preguntar('Explicá', ['imagen.png'], '{"tipo":"caida"}')
        mensaje = json.loads(abrir.return_value.open.call_args.args[0].data)['messages'][-1]
        self.assertEqual(mensaje['images'], ['aW1hZ2Vu'])
        self.assertIn('RESULTADOS DE VIDEO', mensaje['content'])

    @patch('agente_local.request.build_opener')
    def test_limites_no_envian_ni_recortan(self, abrir):
        agente = AsistenteLocal()
        with self.assertRaisesRegex(ValueError, 'demasiado largos'):
            agente.preguntar('x' * 18001)
        agente.mensajes.append({'role': 'user', 'content': 'x' * 24000})
        with self.assertRaisesRegex(ValueError, 'Nuevo chat'):
            agente.preguntar('hola')
        abrir.assert_not_called()

    def test_pdf_escaneado_pide_imagen(self):
        from pypdf import PdfWriter
        pdf = PdfWriter()
        pdf.add_blank_page(width=100, height=100)
        datos = io.BytesIO()
        pdf.write(datos)
        with self.assertRaisesRegex(ValueError, 'como imagen'):
            AsistenteLocal._leer_pdf('escaneado.pdf', datos.getvalue())
