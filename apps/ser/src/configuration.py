import os
from dataclasses import dataclass

from adapters.contracts import ModuleAdapter, ConnectivityAdapter
from platforms.profile import PlatformProfile
from runtime.native import NativeDevices
from runtime.native.display import WebDisplay


@dataclass
class SerServices:
    mode: str
    platform: PlatformProfile
    modules: ModuleAdapter | None
    connectivity: ConnectivityAdapter
    display: WebDisplay
    native: NativeDevices
    hardware_error: str | None = None


def create_services() -> SerServices:
    mode = os.environ.get("ROBOTVASF_SER_MODE", "raspberry-pi")
    if mode not in {"simulation", "raspberry-pi"}:
        raise ValueError("Modo SER inválido")
    platform_name = os.environ.get("ROBOTVASF_SER_PLATFORM", "raspberry_pi_zero_2w")
    if platform_name == "raspberry_pi_zero_2w":
        from platforms.raspberry_pi_zero_2w import PROFILE
    elif platform_name == "raspberry_pi_5":
        from platforms.raspberry_pi_5 import PROFILE
    else:
        raise ValueError("Plataforma SER inválida")
    error = None
    modules = None
    if mode == "simulation":
        from adapters.simulated.modules import SimulatedModules
        from adapters.simulated.connectivity import SimulatedConnectivity
        from adapters.simulated.imu import SimulatedImu
        from adapters.simulated.audio import SimulatedAudio
        from adapters.simulated.camera import SimulatedCamera
        modules = SimulatedModules()
        connectivity = SimulatedConnectivity()
        native = NativeDevices(SimulatedImu(), SimulatedAudio(), SimulatedCamera(PROFILE.camera))
    else:
        from adapters.raspberry_pi.alsa_audio import AlsaAudio
        from adapters.raspberry_pi.connectivity import LinuxConnectivity
        from adapters.raspberry_pi.bno055 import Bno055
        imu = Bno055()
        if os.environ.get("ROBOTVASF_SER_SPI") == "1":
            try:
                from runtime.module_client import ModuleClient
                modules = ModuleClient()
            except (ImportError, OSError) as failure:
                error = f"SPI indisponível: {failure}"
        if PROFILE.camera == "imx500":
            from adapters.raspberry_pi.imx500_camera import Imx500Camera
            camera = Imx500Camera()
        else:
            from adapters.raspberry_pi.usb_yolo_camera import UsbYoloCamera
            camera = UsbYoloCamera()
        connectivity = LinuxConnectivity()
        native = NativeDevices(imu, AlsaAudio(), camera)
    native_camera = native.camera if mode == "raspberry-pi" and os.environ.get("ROBOTVASF_SER_NATIVE_PREVIEW") == "1" else None
    return SerServices(mode, PROFILE, modules, connectivity, WebDisplay(native_camera), native, error)
