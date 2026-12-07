import asyncio
from pathlib import Path
import tempfile
import time
import unittest

from adapters.simulated.modules import SimulatedModules
from runtime.module_service import ModuleService
from runtime.module_client import ModuleClient
from runtime.module_hub import Filter,validate_rule
from runtime.timing import Timings,RevisionSignal

class ModuleServiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory=tempfile.TemporaryDirectory(); self.path=Path(self.directory.name)/'modules.sock'
        self.adapter=SimulatedModules(step_interval=.0001)
        self.service=await ModuleService(self.path,self.adapter).start()
        self.a=await asyncio.to_thread(ModuleClient,self.path,start=False)
        self.b=await asyncio.to_thread(ModuleClient,self.path,start=False)
    async def asyncTearDown(self):
        await asyncio.to_thread(self.a.close); await asyncio.to_thread(self.b.close)
        await self.service.close(); self.directory.cleanup()
    async def wait_event(self,client,token):
        deadline=time.monotonic()+2
        while time.monotonic()<deadline:
            event=client.next_event(token)
            if event: return event
            await asyncio.sleep(.01)
        self.fail('Evento não entregue')
    async def test_idle_live_backend_keeps_owner_without_renewing_motor_authority(self):
        client=self.service.hub.client(self.a.client_id)
        client['seen']=time.monotonic()-20
        self.service.hub._next_reap=0; self.service.hub.reap_clients()
        self.assertIn(self.a.client_id,self.service.hub.clients)
        await asyncio.to_thread(self.a.begin_execution,1)
        client['renewed']=time.monotonic()-2
        with self.assertRaisesRegex(ValueError,'expirou'):
            await asyncio.to_thread(self.a.start_motion,16,mode='continuous',value=1)
        await asyncio.to_thread(self.a.end_execution)

    async def test_hub_lock_wait_does_not_block_service_event_loop(self):
        import threading
        from types import SimpleNamespace
        entered=threading.Event(); release=threading.Event()
        def occupy_hub():
            with self.service.hub.lock:
                entered.set(); release.wait(1.5)
        thread=threading.Thread(target=occupy_hub)
        thread.start()
        await asyncio.to_thread(entered.wait,1)
        request=SimpleNamespace(method='diagnostics',body={'client':self.a.client_id})
        started=time.monotonic()
        task=asyncio.create_task(self.service.handle(request))
        try:
            await asyncio.sleep(.03)
            self.assertLess(time.monotonic()-started,.3)
        finally:
            release.set()
            await task
            await asyncio.to_thread(thread.join)

    async def test_separate_process_uses_the_same_owner(self):
        import json,os,subprocess,sys
        source="from runtime.module_client import ModuleClient; import json,sys; c=ModuleClient(sys.argv[1],start=False); print(json.dumps(c.inventory())); c.close()"
        result=await asyncio.to_thread(subprocess.run,[sys.executable,'-c',source,str(self.path)],capture_output=True,text=True,timeout=5,env=os.environ.copy())
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual([m['address'] for m in json.loads(result.stdout)],[3,8,9,16,32])
        self.assertEqual(self.service.hub.diagnostics()['clients'],2)

    async def test_motor_reserves_state_subscription_after_acceptance_and_removes_it(self):
        calls=[]
        self.adapter.configure_subscription=lambda address,sid,rule:calls.append(('subscribe',self.adapter.readings(address)['motion_command']))
        self.adapter.remove_subscription=lambda address,sid:calls.append(('remove',sid))
        self.adapter.poll_event=lambda address,ack=0:{'active':True}
        await asyncio.to_thread(self.a.begin_execution,1)
        position=await asyncio.to_thread(self.a.move_steps,16,5,speed=100,acceleration=0)
        self.assertEqual(position,5)
        self.assertEqual(calls[0],('subscribe',self.adapter.readings(16)['motion_command']))
        self.assertEqual(calls[-1][0],'remove')
        self.assertFalse(self.service.hub.subscriptions)
        await asyncio.to_thread(self.a.end_execution)

    async def test_removal_while_collector_waits_does_not_report_module_restart(self):
        from contextlib import contextmanager
        import threading
        hub=self.service.hub
        self.adapter.configure_subscription=lambda *args:None
        self.adapter.remove_subscription=lambda *args:None
        polls=[]
        self.adapter.poll_event=lambda address,ack=0:polls.append(address) or {'active':False}
        original=hub.io.hold
        removed=threading.Event()
        token='removed-before-poll'
        @contextmanager
        def remove_before_acquiring(priority):
            if threading.current_thread() is hub.thread and not removed.is_set():
                removed.set()
                hub.unsubscribe(self.a.client_id,token)
            with original(priority): yield
        with original(1):
            hub.subscribe(self.a.client_id,token,16,{'sensor':4})
            hub.io.hold=remove_before_acquiring
        await asyncio.to_thread(removed.wait,2)
        await asyncio.sleep(.1)
        self.assertTrue(removed.is_set())
        self.assertNotIn(token,hub.subscriptions)
        self.assertEqual(polls,[])
        self.assertFalse(hub.failures)
        self.assertIsNone(hub.client(self.a.client_id)['error'])

    async def test_lost_active_subscription_still_reports_failure(self):
        self.adapter.configure_subscription=lambda *args:None
        self.adapter.remove_subscription=lambda *args:None
        self.adapter.poll_event=lambda address,ack=0:{'active':False}
        await asyncio.to_thread(self.a.subscribe,16,{'sensor':4})
        deadline=time.monotonic()+2
        while not self.service.hub.failures and time.monotonic()<deadline:
            await asyncio.sleep(.01)
        self.assertIn('assinaturas perdidas',self.service.hub.failures.get('collector',''))

    async def test_motor_without_subscription_capacity_is_rejected_before_motion(self):
        self.adapter.configure_subscription=lambda *args:None
        self.adapter.remove_subscription=lambda *args:None
        self.adapter.poll_event=lambda address,ack=0:{'active':True}
        for i in range(8): await asyncio.to_thread(self.a.subscribe,16,{'sensor':4})
        await asyncio.to_thread(self.a.begin_execution,1)
        with self.assertRaisesRegex(ValueError,'assinatura'):
            await asyncio.to_thread(self.a.start_motion,16,mode='continuous',value=1)
        self.assertFalse(self.adapter.readings(16)['stepper_running'])
        self.assertEqual(self.adapter.readings(16)['step_position'],0)
        await asyncio.to_thread(self.a.end_execution)

    async def test_sensor_program_survives_subscription_setup_longer_than_motor_lease(self):
        from unittest.mock import patch
        from runtime.executor import Executor
        from runtime.native.display import WebDisplay
        from runtime.program import Program
        executor=Executor(WebDisplay(),self.a)
        source={'operation':'module.read','address':3,'sensor':'light_percent'}
        program=Program.model_validate({'version':1,'events':[
            {'event':'change','condition':source,'initial':True,'tolerance':1,'stable_seconds':0,'interval':.1,
             'body':[{'operation':'display.show_text','text':{**source,'sample_source':'event'}}]},
            {'event':'timer','seconds':2,'body':[{'operation':'system.stop'}]}]})
        identifier=await asyncio.to_thread(executor.upload,program)
        original=self.a.subscribe
        def delayed(address,rule):
            time.sleep(1.15)
            return original(address,rule)
        with patch.object(self.a,'subscribe',side_effect=delayed):
            await asyncio.wait_for(asyncio.to_thread(executor.start,identifier),4)
        self.assertEqual(executor.status()['status'],'cancelled')
        self.assertIsNone(executor.status()['error'])
        self.assertEqual(float(executor._display.snapshot()['text']),65)
        self.assertGreater(executor._event_metrics['module_idle_skipped'],10)
        self.assertLess(executor._event_metrics['sensor_jobs_submitted'],10)
        self.assertFalse(self.service.hub.motions)
        self.assertFalse(self.service.hub.subscriptions)

    async def test_idle_execution_can_resume_after_progress_gap_without_motion(self):
        await asyncio.to_thread(self.a.begin_execution,7)
        client=self.service.hub.client(self.a.client_id)
        client['renewed']=time.monotonic()-3
        # Stale requests cannot start a motor. Explicit interpreter progress may resume an idle scope.
        with self.assertRaisesRegex(ValueError,'expirou'):
            await asyncio.to_thread(self.a.start_motion,16,mode='continuous',value=1)
        await asyncio.to_thread(self.a.renew_execution)
        self.assertEqual(self.adapter.readings(16)['step_position'],0)
        self.assertFalse(self.adapter.readings(16)['stepper_running'])
        self.assertGreater(self.service.hub.timings.snapshot()['execution.progress_gap']['max_ms'],2900)
        await asyncio.to_thread(self.a.end_execution)

    async def test_expired_motion_cannot_be_revived_by_late_progress(self):
        await asyncio.to_thread(self.a.begin_execution,8)
        await asyncio.to_thread(self.a.start_motion,16,mode='continuous',value=1,speed=80,acceleration=0)
        await asyncio.sleep(1.3)
        with self.assertRaisesRegex(ValueError,'expirou'):
            await asyncio.to_thread(self.a.renew_execution)
        with self.assertRaisesRegex(ValueError,'expirou'):
            await asyncio.to_thread(self.a.start_motion,16,mode='continuous',value=1)
        self.assertFalse(self.adapter.readings(16)['stepper_running'])
        self.assertFalse(self.adapter.readings(16)['stepper_energized'])
        failure=self.service.hub.diagnostics()['last_motion_failure']
        self.assertEqual(failure['address'],16)
        self.assertEqual(failure['observed_state']['motion_reason'],4)
        self.assertGreaterEqual(failure['renewal_age_ms'],1000)
        with self.assertRaisesRegex(ValueError,'módulo 0x10; última renovação há'):
            await asyncio.to_thread(self.a.renew_execution)
        with self.assertRaisesRegex(ValueError,'módulo 0x10; última renovação há'):
            await asyncio.to_thread(self.a.start_motion,16,mode='continuous',value=1)
        await asyncio.to_thread(self.a.end_execution)

    async def test_shared_sample_independent_filters_and_snapshots(self):
        t1=await asyncio.to_thread(self.a.subscribe,3,{'sensor':2,'threshold':2,'interval_ms':10})
        t2=await asyncio.to_thread(self.b.subscribe,3,{'sensor':2,'threshold':10,'interval_ms':10})
        await self.wait_event(self.a,t1); await self.wait_event(self.b,t2)
        self.adapter.configure(3,{'light_percent':68})
        first=await self.wait_event(self.a,t1)
        self.assertEqual(first['reading']['light_percent'],68)
        self.assertIsNone(self.b.next_event(t2))
        self.adapter.configure(3,{'light_percent':76})
        second=await self.wait_event(self.b,t2)
        self.assertEqual(second['reading']['light_percent'],76)
        self.assertEqual(first['reading']['light_percent'],68)
    async def test_reading_and_discovery_never_renew_motion(self):
        await asyncio.to_thread(self.a.begin_execution,1)
        command=await asyncio.to_thread(self.a.start_motion,16,mode='continuous',value=1,speed=100,acceleration=0)
        deadline=time.monotonic()+1.3
        while time.monotonic()<deadline:
            await asyncio.to_thread(self.b.readings,16)
            await asyncio.to_thread(self.b.inventory)
            await asyncio.sleep(.02)
        status=await asyncio.to_thread(self.a._call,'motion.status',{'address':16,'command':command})
        self.assertTrue(status['completed']); self.assertIn('expirou',status['error'])
        reading=self.adapter.readings(16); self.assertFalse(reading['stepper_running']); self.assertFalse(reading['stepper_energized'])
    async def test_finite_completion_and_scope_cleanup(self):
        await asyncio.to_thread(self.a.begin_execution,2)
        position=await asyncio.to_thread(self.a.move_steps,16,6,speed=200,acceleration=0)
        self.assertEqual(position,6)
        await asyncio.to_thread(self.a.start_motion,16,mode='continuous',value=-1,speed=100)
        await asyncio.to_thread(self.a.end_execution)
        self.assertFalse(self.adapter.readings(16)['stepper_running'])
    async def test_other_client_cannot_stop_or_renew_motion(self):
        await asyncio.to_thread(self.a.begin_execution,1)
        await asyncio.to_thread(self.a.start_motion,16,mode='continuous',value=1)
        with self.assertRaises(ValueError): await asyncio.to_thread(self.b.stop_stepper,16)
        with self.assertRaises(ValueError): await asyncio.to_thread(self.b._call,'execution.renew',{'owner':self.a._execution})
        await asyncio.to_thread(self.a.end_execution)
    async def test_queue_overflow_is_explicit(self):
        for i in range(129): self.service.hub.publish(self.b.client_id,{'test':i})
        with self.assertRaisesRegex(ValueError,'saturada'):
            await asyncio.to_thread(self.b._call,'events',{'after':0})
    async def test_timed_motion_can_be_renewed_only_by_owner(self):
        await asyncio.to_thread(self.a.begin_execution,1)
        command=await asyncio.to_thread(self.a.start_motion,16,mode='timed',value=1,duration=1.1,speed=80)
        for i in range(6):
            await asyncio.sleep(.2); await asyncio.to_thread(self.a.renew_execution)
        result=await asyncio.to_thread(self.a._call,'motion.status',{'address':16,'command':command})
        self.assertTrue(result['completed']); self.assertIsNone(result['error'])

    async def test_executor_uses_captured_module_event_and_cleans_subscriptions(self):
        from runtime.executor import Executor
        from runtime.native.display import WebDisplay
        from runtime.program import Program
        display=WebDisplay(); executor=Executor(display,self.a)
        reading={'operation':'module.read','address':3,'sensor':'light_percent'}
        document={'version':1,'events':[
            {'event':'change','condition':reading,'tolerance':2,'initial':True,'interval':.05,
             'body':[{'operation':'display.show_text','text':{**reading,'sample_source':'event'}}]},
            {'event':'timer','seconds':3,'body':[{'operation':'system.stop'}]}]}
        identifier=await asyncio.to_thread(executor.upload,Program.model_validate(document))
        running=asyncio.create_task(asyncio.to_thread(executor.start,identifier))
        try:
            deadline=time.monotonic()+2
            while display.snapshot()['text'] is None and time.monotonic()<deadline: await asyncio.sleep(.01)
            self.adapter.configure(3,{'light_percent':77})
            deadline=time.monotonic()+2
            while float(display.snapshot()['text'] or 0)!=77 and time.monotonic()<deadline: await asyncio.sleep(.01)
            self.assertEqual(float(display.snapshot()['text']),77)
        finally:
            executor.stop(); await asyncio.wait_for(running,2)
        self.assertFalse(self.service.hub.subscriptions)
        self.assertIn('event.receive_to_action',executor.timings.snapshot())

    async def test_executor_continuous_mode_survives_while_active_and_stops_at_end(self):
        from runtime.executor import Executor
        from runtime.native.display import WebDisplay
        from runtime.program import Program
        executor=Executor(WebDisplay(),self.a)
        document={'version':1,'operations':[
            {'operation':'stepper.run','address':16,'mode':'continuous','direction':1,'speed':80,'acceleration':0},
            {'operation':'system.wait','seconds':1.3}]}
        identifier=await asyncio.to_thread(executor.upload,Program.model_validate(document))
        running=asyncio.create_task(asyncio.to_thread(executor.start,identifier))
        await asyncio.sleep(1.1)
        self.assertTrue(self.adapter.readings(16)['stepper_running'])
        await asyncio.wait_for(running,2)
        self.assertFalse(self.adapter.readings(16)['stepper_running'])
        self.assertEqual(executor.status()['status'],'completed')


    async def test_ir_pair_settles_after_one_event_without_more_device_notifications(self):
        from unittest.mock import patch
        from runtime.executor import Executor
        from runtime.native.display import WebDisplay
        from runtime.program import Program
        self.adapter.configure(8,{'infrared':[False]}); self.adapter.configure(9,{'infrared':[False]})
        source={'operation':'event.source','resource':'ir_pair','address':8,'right_address':9}
        program=Program.model_validate({'version':1,'variables':['presence','edges'],'events':[
            {'event':'start','body':[{'operation':'variable.set','name':'edges','value':0}]},
            {'event':'change','condition':source,'initial':True,'stable_seconds':.05,'interval':.05,'body':[
                {'operation':'variable.set','name':'presence','value':{**source,'sample_source':'event'}},
                {'operation':'variable.change','name':'edges','value':1}]}
        ]})
        executor=Executor(WebDisplay(),self.a); identifier=await asyncio.to_thread(executor.upload,program)
        async def until(value,edges):
            deadline=time.monotonic()+2
            while (executor.variable('presence')!=value or executor.variable('edges')!=edges) and time.monotonic()<deadline: await asyncio.sleep(.01)
            self.assertEqual(executor.variable('presence'),value)
            self.assertEqual(executor.variable('edges'),edges)
        with patch.object(self.a,'readings',wraps=self.a.readings) as fetch:
            running=asyncio.create_task(asyncio.to_thread(executor.start,identifier))
            try:
                await until('nenhum',1)
                self.adapter.configure(8,{'infrared':[True]}); await until('esquerda',2)
                self.assertEqual(executor.variable('edges'),2)
                await asyncio.sleep(.15); self.assertEqual(executor.variable('edges'),2)
                self.adapter.configure(8,{'infrared':[False]}); await until('nenhum',3)
                self.assertEqual(executor.variable('edges'),3)
                fetch.assert_not_called()  # Re-evaluation uses the event snapshot, never another SPI reading.
            finally:
                executor.stop(); await asyncio.wait_for(running,2)

    async def test_motor_events_capture_telemetry_and_distinguish_stop_from_completion(self):
        from runtime.executor import Executor
        from runtime.native.display import WebDisplay
        from runtime.program import Program
        events=[{'event':'start','body':[
            *[{'operation':'variable.set','name':name,'value':0} for name in ('starts','stops','completions')],
            {'operation':'stepper.run','address':16,'mode':'continuous','direction':1,'speed':100,'acceleration':0},
            {'operation':'system.wait','seconds':.2},{'operation':'stepper.stop','address':16}]}]
        for state,name in [('started','starts'),('stopped','stops'),('completed','completions')]:
            events.append({'event':'change','condition':{'operation':'event.source','resource':'stepper','address':16,'state':state},
                           'initial':False,'stable_seconds':0,'body':[{'operation':'variable.change','name':name,'value':1}]})
        events.append({'event':'change','condition':{'operation':'event.source','resource':'stepper','address':16,'state':'changed'},
                       'initial':False,'stable_seconds':0,'body':[{'operation':'display.show_text','text':{
                           'operation':'stepper.read','address':16,'metric':'state','sample_source':'event'}}]})
        events.append({'event':'timer','seconds':.8,'body':[{'operation':'system.stop'}]})
        display=WebDisplay(); executor=Executor(display,self.a)
        identifier=await asyncio.to_thread(executor.upload,Program.model_validate({'version':1,'variables':['starts','stops','completions'],'events':events}))
        await asyncio.wait_for(asyncio.to_thread(executor.start,identifier),3)
        self.assertEqual([executor.variable(k) for k in ('starts','stops','completions')],[1,1,0])
        self.assertEqual(display.snapshot()['text'],'parado')
        self.assertFalse(self.adapter.readings(16)['stepper_running'])


    async def test_wait_until_motor_finishes_renews_only_from_interpreter_progress(self):
        from runtime.executor import Executor
        from runtime.native.display import WebDisplay
        from runtime.program import Program
        executor=Executor(WebDisplay(),self.a)
        program=Program.model_validate({'version':1,'operations':[
            {'operation':'stepper.run','address':16,'mode':'timed','direction':1,'duration':1.2,'speed':80,'acceleration':0},
            {'operation':'control.wait_until','condition':{'operation':'operator','function':'NOT','values':[
                {'operation':'stepper.read','address':16,'metric':'running'}]}},
            {'operation':'display.show_text','text':{'operation':'stepper.read','address':16,'metric':'position'}}]})
        identifier=await asyncio.to_thread(executor.upload,program)
        await asyncio.wait_for(asyncio.to_thread(executor.start,identifier),4)
        self.assertEqual(executor.status()['status'],'completed')
        self.assertIsNone(self.service.hub.motions[16]['error'])
        self.assertGreater(int(executor._display.snapshot()['text']),80)
        self.assertFalse(self.adapter.readings(16)['stepper_running'])


    async def test_client_close_wakes_pending_events_and_preserves_other_client(self):
        import threading
        from types import SimpleNamespace
        from unittest.mock import patch
        entered = threading.Event()
        original = self.service.hub.events
        def observed(*args):
            result = original(*args)
            entered.set()
            return result
        request = SimpleNamespace(method='events', body={'client': self.a.client_id, 'after': 0}, deadline_ms=2900)
        with patch.object(self.service.hub, 'events', side_effect=observed):
            waiting = asyncio.create_task(self.service.handle(request))
            try:
                self.assertTrue(await asyncio.to_thread(entered.wait, 1))
                await asyncio.wait_for(asyncio.to_thread(self.a.close), 1)
                with self.assertRaisesRegex(ValueError, 'expirou'):
                    await asyncio.wait_for(waiting, 1)
                self.assertNotIn(self.a.client_id, self.service.hub.clients)
                self.assertTrue(await asyncio.to_thread(self.b.inventory))
            finally:
                if not waiting.done():
                    waiting.cancel()
                    from contextlib import suppress
                    with suppress(asyncio.CancelledError):
                        await waiting

class FilterTimingTests(unittest.TestCase):
    def test_cli_and_service_choose_the_same_socket_without_xdg(self):
        from unittest.mock import patch
        from runtime.module_client import module_socket
        import os
        with patch.dict(os.environ,{},clear=True),patch('pathlib.Path.is_dir',return_value=True),patch('pathlib.Path.mkdir'):
            self.assertEqual(module_socket(),Path(f'/run/user/{os.getuid()}/robotvasf-ser-modules.sock'))

    def test_hysteresis_and_stability(self):
        f=Filter(validate_rule({'compare':1,'threshold':10,'hysteresis':2,'stable_ms':100,'initial':False}))
        self.assertFalse(f.observe(5,0)); self.assertFalse(f.observe(11,.01)); self.assertTrue(f.observe(11,.12))
        self.assertFalse(f.observe(9,.13)); self.assertFalse(f.observe(7,.14)); self.assertTrue(f.observe(7,.25))
    def test_bounded_timings_and_revision_wakeup(self):
        t=Timings(window=4)
        for i in range(10): t.observe('stage',i)
        stats=t.snapshot()['stage']; self.assertEqual(stats['count'],10); self.assertEqual(stats['window'],4)
        signal=RevisionSignal(); signal.notify(); self.assertEqual(signal.wait(0,.01)[0],1)
