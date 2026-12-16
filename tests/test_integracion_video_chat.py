import json
from pathlib import Path
import queue
import tempfile
import threading
import unittest
from unittest.mock import Mock

from chat_fisica import AppChat


class IntegracionVideoChatTests(unittest.TestCase):
    def test_resultados_llegan_sin_cerrar_reproductor(self):
        app = Mock(cerrado=threading.Event(), cola=queue.Queue())
        proceso = Mock()
        proceso.poll.return_value = None
        with tempfile.TemporaryDirectory() as tmp:
            salida = Path(tmp)
            (salida/'resultados.json').write_text(json.dumps({
                'tipo': 'caida', 'aceleracion_m_s2': 9.8}), encoding='utf-8')
            (salida/'resumen.txt').write_text('Velocidad y fuerzas', encoding='utf-8')
            AppChat._esperar_video(app, proceso, salida, 'CaidaLibre1.mp4')
            evento, datos = app.cola.get_nowait()
            self.assertEqual(evento, 'video_listo')
            self.assertIn('CaidaLibre1.mp4', datos[0])
            self.assertEqual(json.loads(datos[1])['aceleracion_m_s2'], 9.8)

    def test_proceso_fallido_no_adopta_resultados_viejos(self):
        app = Mock(cerrado=threading.Event(), cola=queue.Queue())
        proceso = Mock()
        proceso.poll.return_value = 1
        with tempfile.TemporaryDirectory() as tmp:
            AppChat._esperar_video(app, proceso, Path(tmp), 'video.mp4')
        self.assertEqual(app.cola.get_nowait()[0], 'video_error')
