import unittest
from runtime.renewal_probe import RenewalProbe


class RenewalProbeTests(unittest.TestCase):
    def test_records_stall_with_pending_request_and_no_locals(self):
        now=[10.0]
        probe=RenewalProbe(clock=lambda:now[0])
        probe.begin()
        now[0]+=.3
        probe.requested()
        now[0]+=.3
        probe.sample()
        result=probe.snapshot()
        self.assertEqual(len(result),1)
        self.assertAlmostEqual(result[0]['renewal_age_ms'],600)
        self.assertAlmostEqual(result[0]['pending_requests'][0]['age_ms'],300)
        self.assertTrue(result[0]['threads'])
        self.assertEqual(set(result[0]['threads'][0]['stack'][0]),{'file','line','function'})
        probe.finished(True)
        probe.sample()
        self.assertEqual(len(probe.snapshot()),1)
        probe.end()
        self.assertFalse(probe.thread.is_alive())

    def test_measures_gc_without_disabling_it_or_leaving_callbacks(self):
        import gc
        now=[10.0]
        probe=RenewalProbe(clock=lambda:now[0])
        probe.begin()
        probe._gc_event('start',{'generation':2})
        now[0]+=1.1
        probe._gc_event('stop',{'generation':2,'collected':42})
        self.assertEqual(probe.gc_snapshot()[-1]['duration_ms'],1100)
        self.assertEqual(probe.gc_snapshot()[-1]['collected'],42)
        probe.end()
        self.assertNotIn(probe.gc_callback,gc.callbacks)
        self.assertTrue(gc.isenabled())

    def test_background_probe_captures_a_blocked_request(self):
        import threading
        import time
        probe=RenewalProbe()
        release=threading.Event()
        def blocked_request():
            probe.requested()
            release.wait(2)
            probe.finished(False)
        probe.begin()
        worker=threading.Thread(target=blocked_request,name='test-blocked-renewal')
        worker.start()
        try:
            deadline=time.monotonic()+1.5
            while not probe.snapshot() and time.monotonic()<deadline:
                time.sleep(.02)
            records=probe.snapshot()
            self.assertTrue(records)
            self.assertTrue(records[0]['pending_requests'])
            captured=next(t for t in records[0]['threads'] if t['name']=='test-blocked-renewal')
            self.assertIn('blocked_request',[f['function'] for f in captured['stack']])
        finally:
            release.set()
            worker.join()
            probe.end()
        self.assertFalse(probe.thread.is_alive())

    def test_probe_does_not_refresh_authority_or_grow_without_bound(self):
        now=[10.0]
        probe=RenewalProbe(clock=lambda:now[0])
        probe.begin()
        for _ in range(15):
            now[0]+=1
            probe.sample()
        self.assertEqual(probe.last_success,10)
        self.assertEqual(len(probe.snapshot()),8)
        self.assertEqual(probe.snapshot()[-1]['renewal_age_ms'],15000)
        probe.end()
        now[0]+=1
        probe.sample()
        self.assertEqual(probe.snapshot()[-1]['renewal_age_ms'],15000)
        probe.begin()
        self.assertEqual(probe.snapshot(),[])
        probe.end()
