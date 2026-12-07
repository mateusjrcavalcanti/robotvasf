"""Single hardware owner, shared samples, bounded event delivery and motion scopes."""
from collections import deque
import math
import os
from pathlib import Path
import secrets
import threading
import time
from contextlib import contextmanager
from adapters.raspberry_pi.spi_priority import SpiPriority

from runtime.timing import Timings

SENSORS = ('temperature_c', 'humidity_percent', 'light_percent', 'infrared', 'stepper_running', 'servo_degrees')


def validate_rule(rule):
    rule = {'sensor': 0, 'compare': 0, 'edge': 0, 'initial': True, 'threshold': 0,
            'hysteresis': 0, 'stable_ms': 0, 'interval_ms': 50, **rule}
    if set(rule) - {'sensor','compare','edge','initial','threshold','hysteresis','stable_ms','interval_ms'}:
        raise ValueError('Atributo de assinatura desconhecido')
    for key, lo, hi in [('sensor',0,5),('compare',0,5),('edge',0,2),('stable_ms',0,65535),('interval_ms',1,60000)]:
        if type(rule[key]) is not int or not lo <= rule[key] <= hi:
            raise ValueError(f'Assinatura inválida: {key}')
    for key in ('threshold','hysteresis'):
        if type(rule[key]) not in (float,int) or not math.isfinite(rule[key]):
            raise ValueError('Limite de assinatura inválido')
    if rule['hysteresis'] < 0 or rule['compare']==0 and rule['threshold'] < 0 or type(rule['initial']) is not bool:
        raise ValueError('Variação/histerese inválida')
    return rule


class Filter:
    """Simulation of the firmware rules, with an independent baseline per subscriber."""
    def __init__(self, rule):
        self.rule=rule; self.quality=None; self.previous=None; self.candidate=None; self.since=0
    def observe(self, value, now):
        r=self.rule
        valid=value is not None
        previous_quality,self.quality=self.quality,valid
        if not valid: return previous_quality is True or previous_quality is None and r["initial"]
        if previous_quality is False: self.previous=None
        initial=self.previous is None
        if r['compare']==0:
            if initial: self.previous=value; return r['initial']
            changed=value!=self.previous if not r['threshold'] else abs(value-self.previous)>=r['threshold']
            state=value if changed else None
        else:
            threshold=r['threshold']
            if self.previous:
                threshold += -r['hysteresis'] if r['compare'] in (1,2) else r['hysteresis']
            state={1:lambda:value>threshold,2:lambda:value>=threshold,3:lambda:value<threshold,
                   4:lambda:value<=threshold,5:lambda:bool(value)}[r['compare']]()
            if initial:
                self.previous=state
                return r['initial'] and (not r['edge'] or (r['edge']==1)==state)
            changed=state!=self.previous
        if not changed: self.candidate=None; return False
        if state!=self.candidate: self.candidate=state; self.since=now
        if now-self.since < r['stable_ms']/1000: return False
        self.previous=state; self.candidate=None
        return r['compare']==0 or not r['edge'] or (r['edge']==1)==state


class HardwareGate:
    def __init__(self,timings):
        self.queue=SpiPriority(); self.local=threading.local(); self.timings=timings
    @contextmanager
    def hold(self,priority):
        if getattr(self.local,'depth',0):
            self.local.depth+=1
            try: yield
            finally: self.local.depth-=1
            return
        started=time.monotonic()
        with self.queue.hold(priority):
            self.timings.observe('owner.queue',(time.monotonic()-started)*1000)
            self.local.depth=1
            try: yield
            finally: self.local.depth=0


def process_identity(pid):
    if type(pid) is not int or pid<1: return None
    try:
        path=Path(f'/proc/{pid}/stat')
        if path.stat().st_uid!=os.getuid(): return None
        return path.read_text().rsplit(') ',1)[1].split()[19]
    except (OSError,IndexError): return None


class ModuleHub:
    def __init__(self, adapter, notify=lambda:None):
        self.adapter=adapter; self.notify=notify; self.timings=Timings()
        self.lock=threading.RLock(); self.io=HardwareGate(self.timings); self.clients={}; self.subscriptions={}
        self.last_motion_failure=None
        self.cache={}; self.motions={}; self.acks={}; self.expected={}; self.boots={}; self.failures={}
        self.closed=threading.Event(); self.started=time.monotonic(); self.had_client=False; self._next_reap=0
        self.thread=threading.Thread(target=self._collect,daemon=True,name='module-collector'); self.thread.start()

    def client(self, identifier, pid=None):
        if not isinstance(identifier,str) or not 1<=len(identifier)<=64: raise ValueError('Cliente inválido')
        with self.lock:
            if identifier not in self.clients:
                if pid is None: raise ValueError('Cliente de módulos expirou; reconecte')
                if len(self.clients)>=16: raise ValueError('Limite de clientes de módulos')
                identity=process_identity(pid)
                if identity is None: raise ValueError('Processo cliente indisponível')
                self.clients[identifier]={'identity':identity,'pid':pid,'seen':time.monotonic(),'events':deque(maxlen=128),'cursor':0,'owner':None,'renewed':0,'error':None}
                self.had_client=True
            client=self.clients[identifier]; client['seen']=time.monotonic(); return client

    def inventory(self):
        return self.adapter.inventory()

    def readings(self, address):
        # One acquisition even when several IPC consumers request the same source.
        with self.io.hold(2):
            now=time.monotonic(); cached=self.cache.get(address)
            if cached and now-cached[0]<.15: return dict(cached[1])
            with self.timings.measure('module.acquire'):
                reading=self.adapter.readings(address)
            self.cache[address]=(time.monotonic(),reading); return dict(reading)

    def subscribe(self, client, token, address, rule):
        rule=validate_rule(rule)
        capability=('ambiental','ambiental','ambiental','infravermelho','motor_de_passo','servomotor')[rule['sensor']]
        if not any(m['address']==address and capability in m['capabilities'] for m in self.inventory()):
            raise ValueError('Sensor/endereço indisponível')
        with self.io.hold(1), self.lock:
            self.client(client)
            if token in self.subscriptions: raise ValueError('Assinatura duplicada')
            used={s['sid'] for s in self.subscriptions.values() if s['address']==address}
            sid=next((n for n in range(1,9) if n not in used),None)
            if sid is None: raise ValueError('Máximo de 8 assinaturas por módulo')
            if hasattr(self.adapter,'configure_subscription'):
                self.adapter.configure_subscription(address,sid,rule)
            self.subscriptions[token]={'client':client,'address':address,'sid':sid,'rule':rule,'filter':Filter(rule),'next':0}
        return token

    def unsubscribe(self,client,token):
        with self.io.hold(1), self.lock:
            sub=self.subscriptions.get(token)
            if sub and sub['client']==client:
                if hasattr(self.adapter,'remove_subscription'): self.adapter.remove_subscription(sub['address'],sub['sid'])
                self.subscriptions.pop(token,None)
                self.expected.pop(sub['address'],None)

    def publish(self, identifier, event):
        with self.lock:
            c=self.clients.get(identifier)
            if c is None: return
            if len(c['events'])==128: c['error']='Fila de eventos do cliente saturada'; self.notify(); return
            c['cursor']+=1; c['events'].append({'cursor':c['cursor'],**event})
        self.notify()

    def events(self,identifier,after):
        with self.lock:
            c=self.client(identifier)
            if c['error']: raise ValueError(c['error'])
            q=c['events']
            if q and after < q[0]['cursor']-1: raise ValueError('Eventos perdidos; reinicie a execução')
            result=[dict(e) for e in q if e['cursor']>after]
            while q and q[0]['cursor']<=after: q.popleft()
            return {'cursor':c['cursor'],'events':result}

    def begin(self,client,execution_id):
        with self.lock:
            c=self.client(client)
            if c['owner'] is not None: raise ValueError('Execução já possui autorização')
            c['error']=None; c['events'].clear()
            c['owner']=secrets.randbits(32) or 1; c['renewed']=time.monotonic()
            c['execution']=execution_id; c['expired']=False; c['expired_error']=None; return c['owner']

    def _owner(self,client,owner,*,require_fresh=True):
        c=self.client(client)
        if owner and c['owner']==owner and c.get('expired',False):
            raise ValueError(c.get('expired_error') or 'Autorização de movimento expirou')
        if not owner or c['owner']!=owner or (require_fresh and time.monotonic()-c['renewed']>1):
            raise ValueError('Autorização de movimento expirou')
        return c

    def renew(self,client,owner):
        with self.io.hold(0), self.lock:
            c=self._owner(client,owner,require_fresh=False)
            self.timings.observe('execution.progress_gap',(time.monotonic()-c['renewed'])*1000)
            for address,m in self.motions.items():
                if m['client']==client and m['owner']==owner and not m['completed']:
                    if hasattr(self.adapter,'renew_motion'):
                        try:
                            with self.timings.measure('motion.renew_transaction'):
                                self.adapter.renew_motion(address,owner,m['command'])
                        except (OSError,ValueError) as error:
                            self.cache.pop(address,None); reading=self.readings(address)
                            if reading.get('motion_command')==m['command'] and reading.get('motion_reason') in (2,3):
                                m['position']=reading['step_position']; self._finish(address,m,'completed' if reading['motion_reason']==2 else 'stopped')
                            else:
                                if reading.get('motion_command')==m['command'] and reading.get('motion_reason')==4:
                                    m['observed_state']=reading
                                    self._finish(address,m,'expired')
                                    raise ValueError(m['error']) from error
                                raise
                    renewed=time.monotonic()
                    self.timings.observe('motion.renew_gap',(renewed-m['renewed'])*1000)
                    m['renewed']=renewed
                    m['deadline']=renewed+1
            c['renewed']=time.monotonic()

    def end(self,client,owner):
        with self.io.hold(0), self.lock:
            c=self.client(client)
            if c['owner']!=owner: return
            for address,m in self.motions.items():
                if m['client']==client and m['owner']==owner and not m['completed']: self.stop(client,address)
            c['owner']=None

    def start_motion(self,client,address,owner,mode,value=0,speed=250,acceleration=500,duration=0):
        if mode not in ('steps','timed','continuous') or type(value) is not int or (mode=='steps' and abs(value)>100000) or (mode!='steps' and value not in (-1,1)):
            raise ValueError('Modo/direção/passos inválidos')
        if type(speed) is not int or not 1<=speed<=1000 or type(acceleration) is not int or not 0<=acceleration<=10000:
            raise ValueError('Velocidade/aceleração inválida')
        if type(duration) not in (int,float) or not math.isfinite(duration) or mode=='timed' and not .001<=duration<=1800:
            raise ValueError('Duração fora de 0,001 a 1800 segundos')
        with self.io.hold(0), self.lock:
            self._owner(client,owner)
            if address in self.motions and not self.motions[address]['completed']: raise ValueError('Motor já está em movimento')
            if not any(m['address']==address and 'motor_de_passo' in m['capabilities'] for m in self.inventory()): raise ValueError('Motor indisponível')
            token=None
            if hasattr(self.adapter,'configure_subscription'):
                if sum(s['address']==address for s in self.subscriptions.values())>=8:
                    raise ValueError('Reserve uma assinatura para acompanhar o motor')
                token='motion-'+secrets.token_hex(12)
            command=self.adapter.start_motion(address,mode=mode,value=value,speed=speed,acceleration=acceleration,duration=duration,owner=owner)
            if token is not None:
                try: self.subscribe(client,token,address,{'sensor':4,'compare':5,'initial':True,'interval_ms':10})
                except Exception:
                    self.adapter.stop_stepper(address)
                    raise
            self.cache.pop(address,None)
            now=time.monotonic()
            m={'command':command,'client':client,'owner':owner,'completed':False,'position':self.readings(address)['step_position'],
               'subscription':token,'error':None,'started':now,'renewed':now,'deadline':now+1,'mode':mode,'value':value,'speed':speed,'duration':duration}
            self.motions[address]=m
            self.publish(client,{'kind':'motion.started','address':address,'command':command,'owner':owner})
            return command

    def status(self,client,address,command):
        with self.lock:
            m=self.motions.get(address)
            if not m or m['client']!=client or m['command']!=command: raise ValueError('Comando de motor substituído')
            return {k:m[k] for k in ('command','completed','position','error')}

    def stop(self,client,address):
        with self.io.hold(0), self.lock:
            m=self.motions.get(address)
            if m and m['client']!=client and not m['completed']: raise ValueError('Motor pertence a outro executor')
            self.adapter.stop_stepper(address)
            self.cache.pop(address,None)
            if m and not m['completed']: self._finish(address,m,'stopped')

    def servo(self,client,address,degrees):
        if type(degrees) is not int or not 0<=degrees<=180: raise ValueError('Ângulo inválido')
        with self.io.hold(0):
            self.adapter.position_servo(address,degrees); self.cache.pop(address,None)

    def _finish(self,address,m,reason):
        m['completed']=True
        if reason=='expired':
            age_ms=round((time.monotonic()-m['renewed'])*1000,3)
            self.last_motion_failure={'address':address,'command':m['command'],'reason':reason,
                                      'renewal_age_ms':age_ms,'observed_state':dict(m.get('observed_state',{}))}
            m['error']=f'Autorização do motor expirou (módulo 0x{address:02X}; última renovação há {age_ms:.0f} ms)'
            client=self.clients.get(m['client'])
            if client and client['owner']==m['owner']:
                client['expired']=True
                client['expired_error']=m['error']
        self.timings.observe('motion.accepted_to_finish',(time.monotonic()-m['started'])*1000)
        if m.get('subscription') is not None:
            self.unsubscribe(m['client'],m.pop('subscription'))
        self.publish(m['client'],{'kind':'motion.'+reason,'address':address,'command':m['command'],'position':m['position'],'owner':m['owner'],'error':m['error']})

    def _collect(self):
        while not self.closed.is_set():
            try:
                with self.lock: subscriptions=list(self.subscriptions.items()); motions=list(self.motions.items())
                addresses=sorted({s['address'] for _,s in subscriptions})
                for address in addresses:
                    with self.io.hold(1), self.lock:
                        # Subscriptions may have been removed while waiting for I/O.
                        # Keep validation, polling and routing in the same lifetime.
                        subscriptions=[(t,s) for t,s in self.subscriptions.items() if s['address']==address]
                        if not subscriptions: continue
                        now=time.monotonic()
                        if hasattr(self.adapter,'poll_event'):
                            event=self.adapter.poll_event(address,self.acks.get(address,0))
                            if 'sequence' not in event:
                                if not event['active']: raise ValueError(f'Módulo 0x{address:02X} reiniciou; assinaturas perdidas')
                                continue
                            expected=self.expected.get(address)
                            if expected is not None and event['sequence']!=expected: raise ValueError('Sequência de eventos do módulo divergente')
                            boot=event['boot']
                            if address in self.boots and self.boots[address]!=boot: raise ValueError('Módulo reiniciou durante a execução')
                            self.boots[address]=boot
                            self.cache[address]=(now,event['reading'])
                            for token,s in subscriptions:
                                if s['address']==address and s['sid']==event['subscription']:
                                    self.publish(s['client'],{'token':token,'reading':event['reading'],'captured_ms':event['captured_ms'],
                                                             'received_ns':time.monotonic_ns(),'boot':boot,'sequence':event['sequence']})
                            self.acks[address]=event['sequence']
                            self.expected[address]=event['sequence']%65535+1
                        else:
                            reading=self.readings(address)
                            for token,s in subscriptions:
                                if s['address']!=address or now<s['next']: continue
                                s['next']=now+s['rule']['interval_ms']/1000
                                value=reading[SENSORS[s['rule']['sensor']]]
                                if isinstance(value,list): value=any(value)
                                if s['filter'].observe(value,now): self.publish(s['client'],{'token':token,'reading':reading,'received_ns':time.monotonic_ns()})
                for address,m in motions:
                    if m['completed']: continue
                    with self.io.hold(1), self.lock:
                        if m['completed']: continue
                        now=time.monotonic()
                        reading=self.readings(address); m['position']=reading['step_position']
                        if reading.get('motion_command')!=m['command']: raise ValueError('Motor reiniciou ou comando foi substituído')
                        if not reading['stepper_running']:
                            reason={2:'completed',3:'stopped',4:'expired'}.get(reading.get('motion_reason'))
                            if reason is None:
                                raise ValueError('Estado de parada do motor inválido')
                            m['observed_state']=reading
                            self._finish(address,m,reason)
                self.reap_clients()
            except (OSError,ValueError,LookupError) as error:
                with self.lock:
                    self.failures['collector']=str(error)
                    for c in self.clients.values(): c['error']=str(error)
                self.notify()
                self.closed.wait(.1)
            self.closed.wait(.02)

    def reap_clients(self):
        now=time.monotonic()
        if now<self._next_reap: return
        self._next_reap=now+1
        with self.lock: candidates=[(c,v['pid'],v['identity']) for c,v in self.clients.items()]
        for client,pid,identity in candidates:
            if process_identity(pid)!=identity: self.close_client(client)

    def close_client(self,client):
        with self.lock:
            c=self.clients.get(client)
            if c is None: return
            owner=c['owner']; tokens=[t for t,s in self.subscriptions.items() if s['client']==client]
        if owner: self.end(client,owner)
        for token in tokens:
            try: self.unsubscribe(client,token)
            except (OSError,ValueError):
                with self.lock: self.subscriptions.pop(token,None)
        with self.lock: self.clients.pop(client,None)
        # Wake outstanding event requests so closing a client never waits for
        # the long-poll timeout before its reader thread can exit.
        self.notify()

    def diagnostics(self):
        return {'errors':{**self.adapter.diagnostics(),**self.failures} if hasattr(self.adapter,'diagnostics') else dict(self.failures),
                'timing':self.timings.snapshot(),'spi_timing':getattr(self.adapter,'timings',Timings()).snapshot(),
                'transport':dict(getattr(self.adapter,'transport_metrics',{})),
                'clients':len(self.clients),'subscriptions':len(self.subscriptions),
                'last_motion_failure':self.last_motion_failure}

    def close(self):
        self.closed.set(); self.thread.join(3)
        for client in list(self.clients): self.close_client(client)
        if hasattr(self.adapter,'close'): self.adapter.close()
