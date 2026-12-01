from runtime.context import native


def read():
    return native().imu.read()


def get_value(sensor, axis=0):
    if sensor not in {"heading_deg", "roll_deg", "pitch_deg", "calibration", "acceleration_m_s2", "gyroscope_deg_s"}:
        raise ValueError("Leitura IMU inválida")
    if type(axis) is not int or not 0 <= axis <= 2:
        raise ValueError("Eixo IMU inválido")
    value = read()[sensor]
    return value[axis] if isinstance(value, list) else value
