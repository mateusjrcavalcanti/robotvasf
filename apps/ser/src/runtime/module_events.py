"""Compile module-only event conditions to device subscriptions, preserving snapshots."""
import time

from runtime.program import SensorReading, Calculation, EventSource
from runtime.module_hub import SENSORS

class ModuleEvents:
    def __init__(self, executor, events):
        self.executor=executor; self.adapter=executor._modules; self.entries={}; self.tokens=[]
        if not hasattr(self.adapter,'subscribe'): return
        try:
            for index,event in enumerate(events):
                condition=event.sensor if event.event=='detect' else event.condition
                if event.event not in ('detect','condition','change'): continue
                sources={}; pair=isinstance(condition,EventSource) and condition.resource=='ir_pair'
                def scan(value):
                    if isinstance(value,SensorReading): sources[(value.address,value.sensor)]=value; return True
                    if pair and value is condition:
                        for address in (value.address,value.right_address): sources[(address,'infrared')]=SensorReading(operation='module.read',address=address,sensor='infrared')
                        return True
                    if isinstance(value,Calculation): return all(scan(v) for v in value.values)
                    return not hasattr(value,'model_dump')
                if not scan(condition) or not sources: continue
                simple=isinstance(condition,SensorReading) or isinstance(condition,Calculation) and len(condition.values)==2 and isinstance(condition.values[0],SensorReading) and type(condition.values[1]) in (int,float) and condition.function in ('GT','GTE','LT','LTE')
                filtered=bool(simple and len(sources)==1)
                entry={'tokens':[],'snapshots':{},'filtered':filtered,'addresses':{a for a,_ in sources},'settling':False,'received_ns':0}
                for (address,sensor),value in sources.items():
                    rule={'sensor':SENSORS.index(sensor),'compare':0,'threshold':0,'initial':True,
                          'interval_ms':max(1,min(60000,int(event.interval*1000))) if event.event=='change' else 20}
                    if filtered:
                        rule.update(stable_ms=int(event.stable_seconds*1000),hysteresis=event.hysteresis,initial=event.initial)
                        if isinstance(condition,Calculation):
                            rule.update(compare={'GT':1,'GTE':2,'LT':3,'LTE':4}[condition.function],threshold=condition.values[1],edge={'rising':1,'falling':2}.get(event.transition,0))
                        elif event.event=='change': rule['threshold']=event.tolerance
                        else: rule.update(compare=5,edge={'rising':1,'falling':2}.get(event.transition,0))
                    token=self.adapter.subscribe(address,rule); self.tokens.append(token); entry['tokens'].append((token,address))
                self.entries[index]=entry
        except Exception:
            self.close(); raise

    def ready(self,index,transition=None):
        """Schedule work only for queued notifications or a debounce deadline."""
        entry=self.entries[index]
        check=getattr(self.adapter,'has_event',None)
        if check is None:
            return True
        if any(check(token) for token,_ in entry['tokens']):
            return True
        return bool(entry['settling'] and transition is not None and transition.since is not None
                    and time.monotonic()-transition.since>=transition.stable_seconds)

    def acquire(self,index,transition=None):
        entry=self.entries.get(index)
        if entry is None: return None
        changed=False; received=0
        for token,address in entry['tokens']:
            event=self.adapter.next_event(token)
            if event is None: continue
            if event['reading'] is None: raise ValueError('Evento de módulo sem leitura')
            entry['snapshots'][address]=event['reading']; changed=True; received=max(received,event['received_ns'])
        if set(entry['snapshots'])!=entry['addresses']: return False
        if changed:
            entry['received_ns']=received
            entry['settling']=not entry['filtered']
        elif entry['settling'] and transition is not None and transition.since is not None:
            if time.monotonic()-transition.since < transition.stable_seconds: return False
            entry['settling']=False
        else:
            return False
        received=entry['received_ns']
        self.executor._locals.capture['_event_received_ns']=received
        self.executor.timings.observe('event.receive_to_evaluate',max(0,(time.monotonic_ns()-received)/1e6))
        return dict(entry['snapshots']),entry['filtered']

    def close(self):
        for token in self.tokens:
            try: self.adapter.unsubscribe(token)
            except (OSError,ValueError): pass
        self.tokens=[]
