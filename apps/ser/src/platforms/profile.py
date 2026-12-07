from dataclasses import dataclass


@dataclass(frozen=True)
class PlatformProfile:
    name: str
    camera: str
