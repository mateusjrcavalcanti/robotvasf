import cameraIcon from "./icons/camera.svg?url";
import dataIcon from "./icons/data.svg?url";
import displayIcon from "./icons/display.svg?url";
import environmentIcon from "./icons/environment.svg?url";
import gyroscopeIcon from "./icons/gyroscope.svg?url";
import infraredIcon from "./icons/infrared.svg?url";
import microphoneIcon from "./icons/microphone.svg?url";
import servoIcon from "./icons/servo.svg?url";
import speakerIcon from "./icons/speaker.svg?url";
import stepperIcon from "./icons/stepper.svg?url";

const RESOURCE_ICONS = {
  camera: cameraIcon,
  data: dataIcon,
  display: displayIcon,
  environment: environmentIcon,
  gyroscope: gyroscopeIcon,
  infrared: infraredIcon,
  microphone: microphoneIcon,
  servo: servoIcon,
  speaker: speakerIcon,
  stepper: stepperIcon,
} as const;

export type ResourceIconKind = keyof typeof RESOURCE_ICONS;

export function resourceIconUrl(kind: ResourceIconKind): string {
  return RESOURCE_ICONS[kind];
}

export function moduleIconUrl(capabilities: readonly string[]): string | undefined {
  if (capabilities.includes("ambiental")) return environmentIcon;
  if (capabilities.includes("infravermelho")) return infraredIcon;
  if (capabilities.includes("motor_de_passo")) return stepperIcon;
  if (capabilities.includes("servomotor")) return servoIcon;
}
