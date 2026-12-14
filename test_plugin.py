import base64
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from websockets.sync.server import serve
from threading import Thread

sys.path.insert(0, str(next(Path(".").glob("*.sdPlugin"))))
import plugin


class TestPlugin(unittest.TestCase):
    def test_commands(self):
        for mode, expected in [('on','Turn on Lamp'), ('off','Turn off Lamp'),
                               ('toggle','Toggle Lamp'), ('custom','Start vacuum')]:
            self.assertEqual(plugin.command(dict(mode=mode, device=' Lamp ', command='Start vacuum')), expected)
        self.assertFalse(plugin.command({'device':' '}))

    def test_auth_status(self):
        from unittest.mock import Mock
        ws = Mock()
        instance = plugin.Plugin(ws)
        with tempfile.TemporaryDirectory() as tmp, patch.object(plugin, "TOKEN", Path(tmp)/"token"):
            for configured in (False, True):
                if configured:
                    plugin.TOKEN.touch()
                instance.event(dict(action=plugin.ACTION, context="key", event="sendToPlugin",
                                    payload={"type":"authStatus"}))
                msg = json.loads(ws.send.call_args.args[0])
                self.assertEqual(msg["payload"]["configured"], configured)

    def test_transport(self):
        with patch.object(plugin.Credentials, 'from_authorized_user_file'), patch.object(plugin,'TextAssistant') as client:
            plugin.assist("Toggle Lamp", "en-US")
            client.return_value.__enter__.return_value.assist.assert_called_once_with("Toggle Lamp")

    def test_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(['unzip','-q','dist/GoogleHome.zip','-d',tmp],check=True)
            root = next(Path(tmp).glob("*.sdPlugin"))
            manifest = json.loads((root/'manifest.json').read_text())
            venv = Path(tmp)/'.local/share/opendeck-google-home/venv'
            venv.parent.mkdir(parents=True)
            venv.symlink_to(sys.prefix)
            messages = []

            def handle(ws):
                messages.append(json.loads(ws.recv(timeout=5)))
                for event in ('willAppear','keyDown'):
                    ws.send(json.dumps(dict(context='key', action=manifest['Actions'][0]['UUID'],
                                            event=event,payload=dict(settings={'device':'Lamp'}))))
                for _ in range(3):
                    data = json.loads(ws.recv(timeout=5))['payload']['image']
                    messages.append(base64.b64decode(data.split(',')[1]).decode())

            with serve(handle,'127.0.0.1',0) as server:
                Thread(target=server.serve_forever,daemon=True).start()
                subprocess.run([root/manifest['CodePathLin'],'-port',str(server.socket.getsockname()[1]),
                                '-registerEvent','registerPlugin','-pluginUUID','test'],
                               check=True,timeout=10,env=dict(os.environ,HOME=tmp))
            self.assertEqual(messages[0],dict(event='registerPlugin',uuid='test'))
            self.assertEqual(len(messages),4)
            for msg, label in zip(messages[1:], ['Sign in','Sending','Sign in']):
                self.assertIn(label,msg)

class TestDiscovery(unittest.TestCase):
    def test_device_names(self):
        from discovery import Devices
        from unittest.mock import Mock
        zc = Mock()
        zc.get_service_info.return_value.properties = {b'fn': b'Desk speaker'}
        devices = Devices()
        kind = '_googlecast._tcp.local.'
        devices.add_service(zc, kind, 'id.' + kind)
        devices.update_service(zc, kind, 'id.' + kind)
        self.assertEqual(list(devices.items.values()), [dict(name='Desk speaker', source='Google Cast')])
        devices.remove_service(zc, kind, 'id.' + kind)
        self.assertFalse(devices.items)
        kind = '_hap._tcp.local.'
        devices.add_service(zc, kind, 'Office lamp.' + kind)
        self.assertEqual(devices.items[kind, 'Office lamp.' + kind]['name'], 'Office lamp')

    def test_scan_message(self):
        from unittest.mock import Mock
        from threading import Event
        done = Event()
        ws = Mock()
        ws.send.side_effect = lambda value: done.set()
        instance = plugin.Plugin(ws)
        devices = [dict(name='Lamp', source='HomeKit')]
        with patch.object(plugin, 'discover', return_value=devices), patch.object(plugin,'assist') as assist:
            instance.event(dict(action=plugin.ACTION, context='key', event='sendToPlugin',
                                payload={'type':'discover'}))
            self.assertTrue(done.wait(2))
            assist.assert_not_called()
        self.assertEqual(json.loads(ws.send.call_args.args[0]),
                         dict(context='key',action=plugin.ACTION,event='sendToPropertyInspector',
                              payload=dict(type='devices',devices=devices)))

    def test_govee_discovery(self):
        from discovery import announcement
        packet = b'{"msg":{"cmd":"scan","data":{"sku":"H6008","ip":"10.0.0.5"}}}'
        self.assertEqual(announcement(4002, packet, '192.168.1.3'),
                         dict(name='192.168.1.3', source='Govee H6008', hint=True))
        self.assertIsNone(announcement(4002, b'{"msg":{"cmd":"turn"}}', '192.168.1.3'))

    def test_tuya_announcement(self):
        from discovery import announcement
        from tinytuya.core.udp_helper import encrypt, udpkey
        packet = encrypt(b'{"gwId":"example"}', udpkey)
        self.assertEqual(announcement(6667, packet, '192.168.1.4'),
                         dict(name='192.168.1.4', source='Tuya Wi-Fi', hint=True))

    def test_tuya_discovery_request(self):
        from discovery import request_tuya
        from unittest.mock import Mock
        import socket
        import tinytuya
        listener = Mock()
        with patch("discovery.socket.socket") as route:
            route.return_value.__enter__.return_value.getsockname.return_value = ("192.168.1.5", 7000)
            request_tuya(listener)
        listener.setsockopt.assert_called_once_with(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        packet, destination = listener.sendto.call_args.args
        self.assertEqual(destination, ("255.255.255.255", 7000))
        self.assertEqual(json.loads(tinytuya.decrypt_udp(packet)), {"from":"app", "ip":"192.168.1.5"})
        listener.close.assert_not_called()

class TestIcons(unittest.TestCase):
    def test_key_art(self):
        from xml.etree import ElementTree
        self.assertEqual(len(plugin.ICONS), 16)
        for icon in plugin.ICONS:
            settings = dict(icon=icon, label="A & B", device="Lamp")
            svg = base64.b64decode(plugin.image(settings, 'Toggle').split(',')[1]).decode()
            ElementTree.fromstring(svg)
            self.assertIn(plugin.ICONS[icon], svg)
            self.assertIn('x="9" y="9" width="126"', svg)
            self.assertEqual(plugin.command(settings), 'Toggle Lamp')
        self.assertEqual(plugin.image({}, 'Set up'), plugin.image({'icon':'invalid'}, 'Set up'))
