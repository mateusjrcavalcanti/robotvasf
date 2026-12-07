"""Bounded stack diagnostics for late renewals; never authorizes motion."""
from collections import deque
import gc
import resource
import sys
import threading
import time


class RenewalProbe:
    def __init__(self, *, clock=time.monotonic):
        self.clock=clock
        self.lock=threading.Lock()
        self.active=False
        self.last_success=0
        self.last_sample=0
        self.pending={}
        self.records=deque(maxlen=8)
        self.stop=threading.Event()
        self.thread=None
        self.gc_records=deque(maxlen=8)
        self.gc_started=None
        self.gc_callback=self._gc_event
        self.major_faults=0

    def begin(self):
        self.end()
        with self.lock:
            self.last_success=self.clock()
            self.last_sample=0
            self.pending.clear()
            self.records.clear()
            self.active=True
        self.gc_records.clear()
        self.gc_started=None
        self.major_faults=resource.getrusage(resource.RUSAGE_SELF).ru_majflt
        gc.callbacks.append(self.gc_callback)
        self.stop.clear()
        self.thread=threading.Thread(target=self._watch,daemon=True,name='ser-renewal-probe')
        self.thread.start()

    def _watch(self):
        while not self.stop.wait(.1):
            self.sample()

    def end(self):
        with self.lock:
            self.active=False
        if self.gc_callback in gc.callbacks:
            gc.callbacks.remove(self.gc_callback)
        self.stop.set()
        if self.thread is not None and self.thread is not threading.current_thread():
            self.thread.join(.5)

    def requested(self):
        with self.lock:
            self.pending[threading.get_ident()]=self.clock()

    def finished(self, success):
        with self.lock:
            self.pending.pop(threading.get_ident(),None)
            if success:
                self.last_success=self.clock()

    def sample(self):
        with self.lock:
            now=self.clock()
            if not self.active or now-self.last_success<.5 or now-self.last_sample<.25:
                return
            self.last_sample=now
            record={'major_faults_since_begin':resource.getrusage(resource.RUSAGE_SELF).ru_majflt-self.major_faults,
                    'gc_active':self.gc_started is not None,'gc_pauses':list(self.gc_records),
                    'renewal_age_ms':round((now-self.last_success)*1000,3),
                    'pending_requests':[{'thread_id':ident,'age_ms':round((now-started)*1000,3)}
                                        for ident,started in self.pending.items()]}
        names={thread.ident:thread.name for thread in threading.enumerate()}
        frames=sys._current_frames()
        record['threads']=[{'thread_id':ident,'name':names.get(ident,'unknown'),
                           'stack':self._stack(stack)}
                          for ident,stack in list(frames.items())[:24]]
        del frames
        with self.lock:
            self.records.append(record)

    def _gc_event(self,phase,info):
        # GC can run inside another probe method: never acquire locks here.
        if phase=='start':
            self.gc_started=(self.clock(),threading.get_ident(),info['generation'])
        elif self.gc_started is not None:
            started,ident,generation=self.gc_started
            self.gc_records.append({'duration_ms':round((self.clock()-started)*1000,3),
                                    'thread_id':ident,'generation':generation,'collected':info.get('collected',0)})
            self.gc_started=None

    def gc_snapshot(self):
        return list(self.gc_records)

    @staticmethod
    def _stack(frame):
        frames=[]
        while frame is not None and len(frames)<12:
            frames.append({'file':frame.f_code.co_filename,'line':frame.f_lineno,'function':frame.f_code.co_name})
            frame=frame.f_back
        return list(reversed(frames))

    def snapshot(self):
        from copy import deepcopy
        with self.lock:
            return deepcopy(list(self.records))
