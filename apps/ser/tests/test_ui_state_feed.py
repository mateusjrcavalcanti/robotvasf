import asyncio
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from fastapi import HTTPException
from runtime.core_ipc import CoreStateService
from runtime.ipc import UnixClient
from runtime.assets import AssetStore
from runtime.local_api import create_local_router


class UiStateFeedTests(unittest.IsolatedAsyncioTestCase):
    async def test_wait_is_woken_by_data_without_resampling_on_each_request(self):
        state = {'metrics': {'cpu': 10}, 'pairing': {'accepting': True}}
        calls = []
        def provider(): calls.append(1); return dict(state)
        with tempfile.TemporaryDirectory() as directory:
            service = await CoreStateService(Path(directory)/'core.sock', provider).open()
            client = UnixClient('core', service.ipc.path)
            try:
                first = await client.call('state.wait')
                count = len(calls)
                task = asyncio.create_task(client.call('state.wait', {'after':first['state_revision'], 'generation':first['generation']}, deadline_ms=2000))
                await asyncio.sleep(.03)
                self.assertFalse(task.done())
                self.assertEqual(len(calls), count)
                state['pairing'] = {'accepting': False}
                await service._sample()
                result = await asyncio.wait_for(task, .5)
                self.assertFalse(result['state']['pairing']['accepting'])
                self.assertGreater(result['state_revision'], first['state_revision'])
                self.assertGreater(result['sampled_at_ns'], 0)
            finally:
                await service.close()

    async def test_timeout_returns_cached_state_without_forcing_device_read(self):
        with tempfile.TemporaryDirectory() as directory:
            service = await CoreStateService(Path(directory)/'core.sock', lambda:{'modules':[]}).open()
            try:
                first = await service.state_wait(SimpleNamespace(body={}, deadline_ms=250))
                result = await service.state_wait(SimpleNamespace(body={'after':first['state_revision'],'generation':first['generation']}, deadline_ms=150))
                self.assertEqual(result['state_revision'], first['state_revision'])
                with self.assertRaises(ValueError):
                    await service.state_wait(SimpleNamespace(body={'after':True}, deadline_ms=150))
            finally:
                await service.close()

    async def test_module_stream_reports_unavailable_instead_of_zero(self):
        with tempfile.TemporaryDirectory() as directory:
            executor = Mock()
            executor.assets = AssetStore(directory)
            executor._modules.readings.side_effect = ValueError('Módulo removido')
            with patch('runtime.local_api.context.display', return_value=Mock()):
                router = create_local_router(executor, 'simulation')
            endpoint = next(route.endpoint for route in router.routes if route.path == '/api/local/module-readings/{address}/events')
            response = endpoint(8)
            iterator = response.body_iterator
            try:
                event = await anext(iterator)
                payload = json.loads(event.removeprefix('data: '))
                self.assertEqual(payload, {'error':'Módulo removido'})
            finally:
                await iterator.aclose()
            with self.assertRaises(HTTPException): endpoint(0)
