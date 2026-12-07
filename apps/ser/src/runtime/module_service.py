"""Independent owner for the five-wire SPI bus, shared by local SER processes."""
import asyncio
import fcntl
import os
from pathlib import Path
import signal
import sys
import time
from runtime.ipc import UnixService
from runtime.module_hub import ModuleHub


class ModuleService:
    def __init__(self,path,adapter):
        self.path=Path(path); self.adapter=adapter; self.hub=None; self.owner=None
        methods=('ping','client.open','client.close','inventory','readings','diagnostics','subscribe','unsubscribe','events',
                 'execution.begin','execution.renew','execution.end','motion.start','motion.status','motion.stop','servo.position')
        self.server=UnixService('modules',self.path,{m:self.handle for m in methods})

    async def start(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.owner=open(self.path.with_suffix('.owner.lock'),'a+b')
        fcntl.flock(self.owner,fcntl.LOCK_EX|fcntl.LOCK_NB)
        self.loop=asyncio.get_running_loop(); self.changed=asyncio.Event()
        self.hub=ModuleHub(self.adapter,lambda:self.loop.call_soon_threadsafe(self.changed.set))
        await self.server.start(); return self

    async def handle(self,request):
        body=request.body; method=request.method; h=self.hub
        if method=='ping': return {'ready':True,'generation':self.server.generation}
        client=body.get('client')
        if method=='client.open':
            await asyncio.to_thread(h.client,client,body['pid']); return {'generation':self.server.generation}
        await asyncio.to_thread(h.client,client)
        if method=='events':
            deadline=time.monotonic()+min(2,request.deadline_ms/1000-.1)
            while True:
                self.changed.clear(); result=await asyncio.to_thread(h.events,client,body.get('after',0))
                if result['events'] or time.monotonic()>=deadline: return result
                try: await asyncio.wait_for(self.changed.wait(),max(.001,deadline-time.monotonic()))
                except asyncio.TimeoutError: return await asyncio.to_thread(h.events,client,body.get('after',0))
        return await asyncio.to_thread(self.dispatch,method,client,body)

    def dispatch(self,m,c,b):
        h=self.hub
        if m=='client.close': h.close_client(c); return {}
        if m=='inventory': return {'modules':h.inventory()}
        if m=='readings': return {'reading':h.readings(b['address'])}
        if m=='diagnostics': return h.diagnostics()
        if m=='subscribe': return {'token':h.subscribe(c,b['token'],b['address'],b['rule'])}
        if m=='unsubscribe': h.unsubscribe(c,b['token']); return {}
        if m=='execution.begin':
            owner=h.begin(c,b['execution_id'])
            return {'owner':owner,'cursor':h.client(c)['cursor']}
        if m=='execution.renew': h.renew(c,b['owner']); return {}
        if m=='execution.end': h.end(c,b['owner']); return {}
        if m=='motion.start': return {'command':h.start_motion(c,**{k:v for k,v in b.items() if k!='client'})}
        if m=='motion.status': return h.status(c,b['address'],b['command'])
        if m=='motion.stop': h.stop(c,b['address']); return {}
        if m=='servo.position': h.servo(c,b['address'],b['degrees']); return {}
        raise ValueError('Método indisponível')

    async def close(self):
        self.changed.set()
        await self.server.close()
        await asyncio.to_thread(self.hub.close)
        self.owner.close()


async def main(path):
    # Acquire ownership before importing/creating a driver which opens spidev.
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    lock=open(path.with_suffix('.launcher.lock'),'a+b')
    try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError: return
    from adapters.raspberry_pi.spi_modules import SpiModules
    service=await ModuleService(path,SpiModules()).start()
    stopped=asyncio.Event(); loop=asyncio.get_running_loop()
    for sig in (signal.SIGTERM,signal.SIGINT): loop.add_signal_handler(sig,stopped.set)
    try:
        while not stopped.is_set():
            try: await asyncio.wait_for(stopped.wait(),1)
            except asyncio.TimeoutError: pass
            if service.hub.had_client and not service.hub.clients or not service.hub.had_client and time.monotonic()-service.hub.started>15: break
    finally: await service.close(); lock.close()

if __name__=='__main__': asyncio.run(main(sys.argv[1]))
