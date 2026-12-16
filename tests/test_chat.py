"""Contrato del chat con el SDK real y un servidor simulado; sin claves reales."""
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from agente import (AsistenteFisica, cargar_configuracion, explicar_error,
                    leer_adjunto, leer_resultados, MAX_TOTAL)
from chat_fisica import documento_formulas


class ChatTests(unittest.TestCase):
    def asistente(self):
        from google.genai import types
        cliente = MagicMock()
        cliente.chats.create.return_value.send_message.return_value = SimpleNamespace(text='Respuesta de física')
        return AsistenteFisica(cliente=cliente, tipos=types, modelo='modelo-prueba'), cliente

    def test_conversacion_reutiliza_sesion_y_configura_instrucciones(self):
        agente, cliente = self.asistente()
        self.assertEqual(agente.preguntar('Un tiro a 20 m/s'), 'Respuesta de física')
        agente.preguntar('¿Y la altura máxima?')
        cliente.chats.create.assert_called_once()
        config = cliente.chats.create.call_args.kwargs['config']
        self.assertIn('Física I', config.system_instruction)
        self.assertEqual(cliente.chats.create.return_value.send_message.call_count, 2)
        agente.cerrar()
        cliente.close.assert_called_once()

    def test_pdf_imagen_y_resultados_se_envian_como_partes(self):
        agente, cliente = self.asistente()
        with tempfile.TemporaryDirectory() as d:
            pdf = Path(d)/'apuntes.pdf'; pdf.write_bytes(b'%PDF-1.4\n')
            png = Path(d)/'ejercicio.png'; png.write_bytes(b'\x89PNG\r\n\x1a\n')
            agente.preguntar('Explicame el ejercicio', [pdf, png], '{"tipo":"caida"}')
        partes = cliente.chats.create.return_value.send_message.call_args.args[0]
        binarios = [p.inline_data for p in partes if hasattr(p, 'inline_data')]
        self.assertEqual([p.mime_type for p in binarios], ['application/pdf', 'image/png'])
        self.assertEqual(binarios[0].data, b'%PDF-1.4\n')
        self.assertIn('RESULTADOS DE VIDEO', partes[1])

    def test_falta_clave_y_compatibilidad_api_env(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ValueError, 'Falta GEMINI_API_KEY'):
                cargar_configuracion(d)
            (Path(d)/'api.env').write_text('GEMINI_API_KEY=clave-simulada\nGEMINI_MODEL=modelo-propio\n')
            self.assertEqual(cargar_configuracion(d), ('clave-simulada', 'modelo-propio'))

    def test_env_tiene_prioridad_y_no_depende_de_cwd(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {}, clear=True):
            (Path(d)/'.env').write_text('GEMINI_API_KEY=principal\n')
            (Path(d)/'api.env').write_text('GEMINI_API_KEY=secundaria\n')
            self.assertEqual(cargar_configuracion(d)[0], 'principal')

    def test_resultados_sin_rutas_y_validacion(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'resultados.json'
            p.write_text(json.dumps({'tipo':'caida', 'aceleracion_m_s2':10.15, 'video':'C:/privado/video.mp4'}))
            texto = leer_resultados(p)
            self.assertNotIn('C:/privado', texto)
            self.assertEqual(json.loads(texto)['aceleracion_m_s2'], 10.15)
            for invalido in ('{}', '{"tipo":"caida","aceleracion_m_s2":NaN}', 'no es json'):
                p.write_text(invalido)
                with self.assertRaises(ValueError):
                    leer_resultados(p)

    def test_no_envia_adjuntos_invalidos_o_excesivos(self):
        agente, cliente = self.asistente()
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'archivo.exe'; p.write_bytes(b'contenido')
            with self.assertRaises(ValueError):
                agente.preguntar('Revisá esto', [p])
            vacio = Path(d)/'vacio.pdf'; vacio.touch()
            with self.assertRaises(ValueError):
                leer_adjunto(vacio)
        with patch('agente.leer_adjunto', return_value=('grande.pdf', 'application/pdf', b'x'*(MAX_TOTAL//2+1))):
            with self.assertRaisesRegex(ValueError, '15 MiB'):
                agente.preguntar('Revisá', ['a.pdf', 'b.pdf'])
        cliente.chats.create.return_value.send_message.assert_not_called()

    def test_respuesta_vacia_y_error_de_cuota(self):
        agente, cliente = self.asistente()
        cliente.chats.create.return_value.send_message.return_value = SimpleNamespace(text=None)
        with self.assertRaisesRegex(RuntimeError, 'no devolvió texto'):
            agente.preguntar('Hola')
        class ErrorCuota(Exception):
            code = 429
        self.assertIn('cuota', explicar_error(ErrorCuota('detalle interno')))

    def test_clave_no_se_muestra_en_error(self):
        with patch.dict(os.environ, {'GEMINI_API_KEY':'secreto-de-prueba'}):
            self.assertNotIn('secreto-de-prueba', explicar_error(ValueError('clave secreto-de-prueba')))

    def test_html_escapa_codigo_y_conserva_formulas(self):
        texto = r'<script>alert(1)</script> \(v = v_0 + at\)'
        html = documento_formulas(texto)
        self.assertIn('&lt;script&gt;', html)
        self.assertNotIn('<script>alert(1)', html)
        self.assertIn(r'\(v = v_0 + at\)', html)


if __name__ == '__main__':
    unittest.main()
