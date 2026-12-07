from collections import deque
import math
import time
from dataclasses import asdict, replace
from threading import Event, Lock, Thread

from adapters.contracts import ModuleUnavailable
from runtime.modules.catalog import module_at


class SimulatedModules:
    """Mesmo catálogo, limites, estados e cancelamento dos módulos físicos."""

    motion_notifications = True

    def __init__(self, step_interval=.004):
        self._lock = Lock()
        self.cancel = Event()
        self.step_interval = step_interval
        self._modules = {}
        self._step_positions = {}
        self._stepper_energized = {}
        self._stepper_running = {}
        self._servo_positions = {}
        self._stop_flags = {}
        self._fixtures = {}
        self._faults = {}
        self._motions = {}
        self._scope = None
        self._scope_counter = 0
        self._motion_messages = deque(maxlen=128)
        self._command = 0
        self._sample_origin = time.monotonic()
        for address in (3, 8, 9, 16, 32):
            self.set_present(address, True)

    def inventory(self):
        with self._lock:
            return [asdict(self._modules[address]) for address in sorted(self._modules)]

    def set_present(self, address, present):
        definition = module_at(address)
        with self._lock:
            if present and address not in self._modules:
                self._modules[address] = replace(definition, uid=f"02000000{address:04x}")
                self._step_positions[address] = 0
                self._stepper_running[address] = False
                self._stepper_energized[address] = False
                self._servo_positions[address] = None
                self._stop_flags[address] = Event()
                self._fixtures.setdefault(address, {
                    "temperature_c": 23.5, "humidity_percent": 58.0, "light_percent": 65.0,
                    "infrared": [False, True][:definition.infrared_channels],
                })
            elif not present:
                self._modules.pop(address, None)
                self._stop_flags.get(address, Event()).set()
                self._stepper_running[address] = False
                self._stepper_energized[address] = False

    def _require(self, address, capability=None):
        module = self._modules.get(address)
        if module is None or capability and capability not in module.capabilities:
            raise ModuleUnavailable(f"Módulo 0x{address:02X} indisponível para {capability or 'leitura'}")
        if self._faults.get(address):
            raise ModuleUnavailable(self._faults[address])
        return module

    def configure(self, address, values):
        definition = module_at(address)
        allowed = {"temperature_c", "humidity_percent", "light_percent", "infrared", "fault"}
        if set(values) - allowed:
            raise ValueError("Campo de simulação desconhecido")
        for key, value in values.items():
            if key == "fault":
                if value is not None and (not isinstance(value, str) or len(value) > 160):
                    raise ValueError("Falha simulada inválida")
            elif key == "infrared":
                if not isinstance(value, list) or len(value) != definition.infrared_channels or any(type(item) is not bool for item in value):
                    raise ValueError("Quantidade/canais infravermelhos incompatíveis")
            else:
                if "ambiental" not in definition.capabilities:
                    raise ValueError("Módulo não oferece sensores ambientais")
                if value is not None and (type(value) not in (int, float) or not math.isfinite(value)):
                    raise ValueError("Leitura simulada inválida")
                if value is not None and not (-40 <= value <= 80 if key == "temperature_c" else 0 <= value <= 100):
                    raise ValueError("Leitura simulada fora da faixa")
        with self._lock:
            if address not in self._modules:
                raise ModuleUnavailable(address)
            for key, value in values.items():
                if key == "fault":
                    self._faults[address] = value
                else:
                    self._fixtures[address][key] = list(value) if isinstance(value, list) else value

    def configuration(self, address):
        with self._lock:
            if address not in self._modules:
                raise ModuleUnavailable(address)
            return {**self._fixtures[address], "fault": self._faults.get(address)}

    def readings(self, address):
        with self._lock:
            module = self._require(address)
            fixture = self._fixtures[address]
            environmental = "ambiental" in module.capabilities
            stepper = "motor_de_passo" in module.capabilities
            return {
                "temperature_c": fixture["temperature_c"] if environmental else None,
                "humidity_percent": fixture["humidity_percent"] if environmental else None,
                "light_percent": fixture["light_percent"] if environmental else None,
                "infrared": list(fixture["infrared"]),
                "step_position": self._step_positions[address] if stepper else None,
                "motion_command": self._motions.get(address,{}).get("command",0),
                "motion_reason": self._motions.get(address,{}).get("reason",0),
                "stepper_running": self._stepper_running[address] if stepper else False,
                "stepper_energized": self._stepper_energized[address] if stepper else False,
                "servo_degrees": self._servo_positions[address] if "servomotor" in module.capabilities else None,
                "sample_age_seconds": (time.monotonic() - self._sample_origin) % 2.1 if environmental else None,
            }

    def move_steps(self, address, steps, speed=250, acceleration=500):
        if type(steps) is not int or abs(steps) > 100000:
            raise ValueError("Passos fora de -100000 a 100000")
        with self._lock:
            self._require(address, "motor_de_passo")
            if self._stepper_running[address]: raise ValueError("Motor já está em movimento")
            if not -2147483648 <= self._step_positions[address] + steps <= 2147483647:
                raise ValueError("Posição do motor excede inteiro de 32 bits")
            stop = Event(); self._stop_flags[address] = stop
            self._stepper_running[address] = True; self._stepper_energized[address] = bool(steps)
            self._command=self._command%65535+1
            motion={'command':self._command,'owner':self._scope or 1,'reason':1,'deadline':time.monotonic()+1}
            self._motions[address]=motion
            self._motion_messages.append({'kind':'motion.started','address':address,'command':motion['command'],'owner':motion['owner']})
        completed=False
        try:
            direction = 1 if steps >= 0 else -1
            for _ in range(abs(steps)):
                if self.cancel.is_set(): raise ValueError("Motor interrompido")
                if stop.wait(self.step_interval): break  # Explicit stop completes the command without failing the program.
                with self._lock:
                    self._require(address, "motor_de_passo")
                    self._step_positions[address] += direction
                    motion['deadline']=time.monotonic()+1
            else: completed=True
            with self._lock: return self._step_positions[address]
        finally:
            with self._lock:
                if self._motions.get(address) is motion:
                    self._stepper_running[address] = False; self._stepper_energized[address] = False
                if not motion.get('notified'):
                    motion['reason']=2 if completed else 3; motion['notified']=True
                    self._motion_messages.append({'kind':'motion.completed' if completed else 'motion.stopped',
                                                 'address':address,'command':motion['command'],'owner':motion['owner']})

    def stop_stepper(self, address):
        with self._lock:
            module = self._modules.get(address)
            if module is None or "motor_de_passo" not in module.capabilities:
                raise ModuleUnavailable(address)
            self._stop_flags[address].set()
            self._stepper_energized[address] = False
            self._stepper_running[address] = False
            motion=self._motions.get(address)
            if motion is not None and motion['reason']==1:
                motion['reason']=3; motion['notified']=True
                self._motion_messages.append({'kind':'motion.stopped','address':address,'command':motion['command'],'owner':motion['owner']})

    def position_servo(self, address, degrees):
        if type(degrees) is not int or not 0 <= degrees <= 180:
            raise ValueError("Ângulo fora de 0 a 180 graus")
        with self._lock:
            self._require(address, "servomotor")
            self._servo_positions[address] = degrees


    def start_motion(self,address,*,mode,value=0,speed=250,acceleration=500,duration=0,owner=None,lease_ms=1000):
        owner=owner or self._scope or 1
        if mode not in ('steps','timed','continuous') or type(value) is not int or (mode=='steps' and abs(value)>100000) or (mode!='steps' and value not in (-1,1)):
            raise ValueError('Movimento inválido')
        if not 1<=speed<=1000 or not 0<=acceleration<=10000 or not 200<=lease_ms<=5000 or not owner:
            raise ValueError('Velocidade/aceleração/autorização inválida')
        if mode=='timed' and not .001<=duration<=1800: raise ValueError('Duração inválida')
        with self._lock:
            self._require(address,'motor_de_passo')
            if self._stepper_running[address]: raise ValueError('Motor já está em movimento')
            self._command=self._command%65535+1
            motion={'command':self._command,'owner':owner,'reason':1,'deadline':time.monotonic()+lease_ms/1000}
            self._motions[address]=motion; self._stepper_running[address]=True
            self._motion_messages.append({'kind':'motion.started','address':address,'command':motion['command'],'owner':owner})
        def run():
            started=last=time.monotonic(); done=0; velocity=min(50,speed) if acceleration else speed; accumulated=0
            try:
                while True:
                    now=time.monotonic(); elapsed=now-last; last=now
                    with self._lock:
                        if motion['reason']!=1: break
                        if now>=motion['deadline']: motion['reason']=4; break
                        if mode=='timed' and now-started>=duration: motion['reason']=2; break
                        velocity=min(speed,velocity+acceleration*elapsed); accumulated+=velocity*elapsed
                        count=int(accumulated); accumulated-=count
                        if mode=='steps': count=min(count,abs(value)-done)
                        done+=count; self._step_positions[address]+=count*(-1 if value<0 else 1)
                        self._stepper_energized[address]=bool(count) or self._stepper_energized[address]
                        if mode=='steps' and done>=abs(value): motion['reason']=2; break
                    if self.cancel.wait(.002): motion['reason']=3; break
            finally:
                with self._lock:
                    if self._motions.get(address) is motion:
                        self._stepper_running[address]=False; self._stepper_energized[address]=False
                    if not motion.get('notified'):
                        motion['notified']=True
                        self._motion_messages.append({'kind':'motion.'+{2:'completed',3:'stopped',4:'expired'}.get(motion['reason'],'stopped'),'address':address,'command':motion['command'],'owner':owner})
        Thread(target=run,daemon=True,name='simulated-motion').start()
        return motion['command']

    def renew_motion(self,address,owner,command,lease_ms=1000):
        with self._lock:
            m=self._motions.get(address)
            if not m or m['owner']!=owner or m['command']!=command or m['reason']!=1 or time.monotonic()>=m['deadline']:
                raise ValueError('Autorização do motor expirou')
            m['deadline']=time.monotonic()+lease_ms/1000


    def begin_execution(self,execution_id):
        with self._lock:
            self.cancel.clear(); self._scope_counter+=1; self._scope=self._scope_counter
            self._motion_messages.clear()

    def renew_execution(self):
        with self._lock:
            for motion in self._motions.values():
                if motion['owner']==self._scope and motion['reason']==1:
                    if time.monotonic()>=motion['deadline']: raise ValueError('Autorização do motor expirou')
                    motion['deadline']=time.monotonic()+1

    def end_execution(self):
        for address,motion in list(self._motions.items()):
            if motion['owner']==self._scope and motion['reason']==1: self.stop_stepper(address)
        self._scope=None

    def resource_events(self):
        with self._lock:
            messages=list(self._motion_messages); self._motion_messages.clear()
            return messages
