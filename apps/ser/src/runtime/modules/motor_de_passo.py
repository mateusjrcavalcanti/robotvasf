from runtime.context import modules


def move_steps(address: int, steps: int, speed=250, acceleration=500, *, adapter=None) -> int:
    if type(speed) is not int or not 1<=speed<=1000 or type(acceleration) is not int or not 0<=acceleration<=10000:
        raise ValueError("Velocidade/aceleração do motor inválida")
    return (adapter if adapter is not None else modules()).move_steps(address, steps, speed=speed, acceleration=acceleration)


def stop_stepper(address: int, *, adapter=None) -> None:
    (adapter if adapter is not None else modules()).stop_stepper(address)


def run_motion(address, mode="continuous", direction=1, duration=1, speed=250, acceleration=500, *, adapter=None):
    target=adapter if adapter is not None else modules()
    return target.start_motion(address,mode=mode,value=int(direction),duration=duration,speed=speed,acceleration=acceleration)


def read_motor(address,metric="state",*,adapter=None):
    target=adapter if adapter is not None else modules()
    return motor_metric(target.readings(address),metric)


def motor_metric(reading,metric):
    if metric=="running": return bool(reading['stepper_running'])
    if metric=="position":
        if reading['step_position'] is None: raise ValueError('Módulo sem posição do motor')
        return int(reading['step_position'])
    if metric!="state": raise ValueError('Métrica do motor inválida')
    if reading['stepper_running']: return 'girando'
    return {2:'concluído',4:'autorização expirada'}.get(reading.get('motion_reason'),'parado')
