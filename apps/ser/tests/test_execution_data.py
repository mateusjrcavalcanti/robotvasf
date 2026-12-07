import unittest

from runtime.data import RuntimeData
from runtime.executor import Executor
from runtime.native.display import WebDisplay
from runtime.program import Program


class ExecutionDataTests(unittest.TestCase):
    def setUp(self):
        self.data = RuntimeData()
        self.data.start(7)

    def test_typed_input_preserves_scalars_and_latest_value(self):
        for value, kind in ((1, 'number'), ('SER', 'string'), (False, 'boolean'), (None, 'null')):
            self.data.receive(7, 'entrada', kind, value)
            self.assertEqual(self.data.read('entrada'), value)
        self.assertEqual(self.data.read('ausente', 99), 99)

    def test_rejects_wrong_execution_or_type_and_non_scalar_values(self):
        for execution, channel, kind, value in ((8, 'a', 'number', 1), (True, 'a', 'number', 1),
                (7, 'a', 'number', True), (7, 'a', None, 1), (7, 'a', 'string', {}),
                (7, 'a', 'number', float('nan')), (7, '../canal', 'number', 1), (7, 'a', 'string', 'é' * 129)):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.data.receive(execution, channel, kind, value)

    def test_input_channel_bound_and_replacement(self):
        for index in range(32):
            self.data.receive(7, str(index), 'number', index)
        self.data.receive(7, '0', 'number', 42)
        with self.assertRaisesRegex(ValueError, '32 canais'):
            self.data.receive(7, 'extra', 'number', 0)

    def test_output_order_capacity_and_terminal_drain(self):
        for index in range(64):
            self.data.publish('saida', index)
        with self.assertRaisesRegex(ValueError, 'Fila'):
            self.data.publish('saida', 64)
        self.data.finish()
        self.assertEqual([item['sequence'] for item in self.data.drain()], list(range(1, 65)))
        with self.assertRaisesRegex(ValueError, 'ativa'):
            self.data.receive(7, 'entrada', 'number', 1)

    def test_new_run_discards_old_values_and_resets_sequence(self):
        self.data.receive(7, 'entrada', 'number', 1)
        self.data.publish('saida', 2)
        self.data.start(8)
        self.assertIsNone(self.data.read('entrada'))
        self.assertEqual(self.data.drain(), [])
        self.data.publish('saida', False)
        self.assertEqual(self.data.drain()[0]['sequence'], 1)

    def test_runtime_program_publishes_fallback_and_keeps_output_after_completion(self):
        executor = Executor(WebDisplay())
        program = Program.model_validate({'version': 1, 'operations': [
            {'operation': 'data.publish', 'channel': 'saida', 'value': {'operation': 'data.read', 'channel': 'entrada', 'default': 42}},
        ]})
        executor.start(executor.upload(program))
        item, = executor.data.drain()
        self.assertEqual(item['value'], 42)
        self.assertEqual(item['execution_id'], executor.status()['id'])
        self.assertEqual(executor.status()['status'], 'completed')

    def test_session_authorization_replay_and_disconnect_cleanup(self):
        import asyncio
        from test_protocol_regressions import command
        from transports.session import SerSession
        from transports.pairing import pairing
        async def verify():
            executor = Executor(WebDisplay())
            session = SerSession(executor, None)
            try:
                payload = {'execution_id': 1, 'channel': 'entrada', 'value_type': 'number', 'value': 42}
                self.assertEqual((await command(session, 1, 'execution.input', payload))['type'], 'error')
                await command(session, 2, 'hello', {})
                await command(session, 3, 'authorize', {'pin': pairing.status()['pin']})
                program = await command(session, 4, 'program.upload', {'version': 1, 'operations': [{'operation': 'system.wait', 'seconds': 10}]})
                started = await command(session, 5, 'program.start', {'program_id': program['program_id']})
                payload['execution_id'] = started['execution_id']
                first = await command(session, 6, 'execution.input', payload)
                self.assertEqual(first['type'], 'execution.input.accepted')
                self.assertEqual(await command(session, 6, 'execution.input', payload), first)
                self.assertEqual(executor.data.read('entrada'), 42)
                # Closing an unrelated session must not erase the owner's data.
                other = SerSession(executor, None)
                other.disconnect()
                self.assertEqual(executor.data.read('entrada'), 42)
                await session.close()
                self.assertEqual(executor.status()['status'], 'running')
                self.assertEqual(executor.data.read('entrada'), 42)
                executor.stop()
                await session.execution
                self.assertEqual(executor.data.inputs, {})
                self.assertEqual(executor.data.drain(), [])
                with self.assertRaises(ValueError):
                    executor.data.receive(started['execution_id'], 'entrada', 'number', 43)
            finally:
                await session.close()
        asyncio.run(verify())
