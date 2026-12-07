// Gerado por apps/ser/scripts/generate_program_types.py. Não edite manualmente.

export type ValueV1 = EventSource | string | number | boolean | SensorReading | StepperReading | NativeReading | OrientationQuestion | CameraQuestion | VisionObjectMetric | VisionObjectList | VisionClassifyRegion | VisionSegmentMetric | VisionSegmentDominant | VisionPoseMetric | VisionConventionalMetric | VisionCodeRead | VisionTrackMetric | VisionClassificationMetric | ListCreate | ListLength | ListGet | ListContains | Calculation | VariableRead | ProcedureValue | DataRead | null;
export type OperationV1 = MarkHeading | ShowText | ClearDisplay | DisplayMedia | DisplayCamera | DisplayPosition | DisplaySize | AudioAction | Wait | ModuleAction | StepperRun | StepperTurn | Repeat | Forever | ForEach | Condition | WaitUntil | Stop | VariableWrite | ProcedureCall | ProcedureReturn | DataPublish;

export type AudioAction = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "audio.capture_while" | "audio.play_recording" | "audio.play" | "audio.tone" | "audio.capture" | "audio.note" | "audio.stop";
  loop?: boolean;
  file?: ValueV1;
  seconds?: ValueV1;
  note?: "C" | "D" | "E" | "F" | "G" | "A" | "B";
  condition?: ValueV1;
};
export type Calculation = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "operator";
  function: "ADD" | "MINUS" | "MULTIPLY" | "DIVIDE" | "POWER" | "EQ" | "NEQ" | "LT" | "LTE" | "GT" | "GTE" | "AND" | "OR" | "NOT" | "BETWEEN" | "JOIN" | "TERNARY" | "RANDOM_INT" | "ROUND" | "ROUNDUP" | "ROUNDDOWN" | "MODULO" | "CONSTRAIN" | "ROOT" | "ABS" | "NEG" | "LN" | "LOG10" | "EXP" | "POW10";
  values: Array<ValueV1>;
};
export type CameraQuestion = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "camera.count" | "camera.sees";
  label: ValueV1;
};
export type ClearDisplay = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "display.clear";
  scope?: "all" | "texts" | "media" | "text";
  key?: string;
};
export type Condition = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "control.if";
  condition: ValueV1;
  body: Array<OperationV1>;
  otherwise?: Array<OperationV1>;
};
export type DataPublish = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "data.publish";
  channel: ValueV1;
  value: ValueV1;
};
export type DataRead = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "data.read";
  channel: ValueV1;
  default?: ValueV1;
};
export type DisplayCamera = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "display.show_camera" | "display.hide_camera";
  overlay?: boolean;
  min_confidence?: ValueV1;
};
export type DisplayMedia = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "display.show_image" | "display.play_video";
  file: ValueV1;
  loop?: boolean;
};
export type DisplayPosition = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "display.position";
  position: "center" | "top_left" | "top_center" | "top_right" | "middle_left" | "middle_right" | "bottom_left" | "bottom_center" | "bottom_right" | "custom";
  x?: ValueV1;
  y?: ValueV1;
};
export type DisplaySize = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "display.size";
  width: ValueV1;
  height: ValueV1;
};
export type EventSource = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "event.source";
  resource: "ir_pair" | "stepper" | "servo" | "environment" | "imu" | "microphone" | "speaker" | "camera" | "image" | "video" | "data";
  address?: number | string;
  right_address?: number | string;
  left_channel?: number;
  right_channel?: number;
  state?: "" | "completed" | "stopped" | "started" | "changed" | "ready" | "available" | "unavailable";
  channel?: string;
};
export type ForEach = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "control.for_each";
  variable: string;
  list: ValueV1;
  body: Array<OperationV1>;
};
export type Forever = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "control.forever";
  body: Array<OperationV1>;
};
export type ListContains = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "list.contains";
  list: ValueV1;
  item: ValueV1;
};
export type ListCreate = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "list.create";
  items: Array<ValueV1>;
};
export type ListGet = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "list.get";
  list: ValueV1;
  index: ValueV1;
};
export type ListLength = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "list.length";
  list: ValueV1;
};
export type MarkHeading = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "orientation.mark";
};
export type ModuleAction = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "stepper.move" | "stepper.stop" | "servo.position";
  address: number | string;
  value?: ValueV1;
  speed?: ValueV1;
  acceleration?: ValueV1;
};
export type ModuleBinding = {
  address: number;
  channel?: number;
};
export type ModuleResource = {
  id: string;
  name: string;
  kind: "infravermelho" | "ambiental" | "servomotor" | "motor_de_passo";
};
export type NativeReading = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "native.read";
  sensor: "roll_deg" | "pitch_deg" | "acceleration_m_s2" | "gyroscope_deg_s" | "microphone_peak";
  axis?: number;
};
export type OrientationQuestion = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "orientation.tilted" | "orientation.turning" | "orientation.turned";
  side: "left" | "right" | "forward" | "backward";
  angle?: 90 | 180;
};
export type Procedure = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  name: string;
  parameters?: Array<string>;
  body?: Array<OperationV1>;
  returns?: boolean;
  return_value?: ValueV1;
};
export type ProcedureCall = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "procedure.call";
  name: string;
  arguments?: Array<ValueV1>;
};
export type ProcedureReturn = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "procedure.return";
  condition?: ValueV1;
  value?: ValueV1;
};
export type ProcedureValue = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "procedure.value";
  name: string;
  arguments?: Array<ValueV1>;
};
export type ProgramAsset = {
  name: string;
  sha256: string;
};
export type ProgramEvent = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  event: "start" | "timer" | "periodic" | "change" | "detect" | "sound" | "condition";
  transition?: "rising" | "falling" | "change";
  interval?: number;
  tolerance?: number;
  hysteresis?: number;
  stable_seconds?: number;
  initial?: boolean;
  sensor?: SensorReading | null;
  condition?: ValueV1;
  seconds?: ValueV1;
  body?: Array<OperationV1>;
};
export type Repeat = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "control.repeat";
  times: ValueV1;
  body: Array<OperationV1>;
};
export type SensorReading = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "module.read";
  address: number | string;
  sensor: "temperature_c" | "humidity_percent" | "light_percent" | "infrared";
  channel?: number;
};
export type ShowText = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "display.show_text";
  text: ValueV1;
  position?: "center" | "top_left" | "top_center" | "top_right" | "middle_left" | "middle_right" | "bottom_left" | "bottom_center" | "bottom_right";
};
export type StepperReading = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "stepper.read";
  address: number | string;
  metric?: "state" | "running" | "position";
};
export type StepperRun = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "stepper.run";
  address: number | string;
  mode?: "timed" | "continuous";
  direction?: -1 | 1;
  duration?: ValueV1;
  speed?: ValueV1;
  acceleration?: ValueV1;
};
export type StepperTurn = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "stepper.turn";
  address: number | string;
  value: ValueV1;
  sense: "clockwise" | "counterclockwise";
  steps_per_turn?: number;
};
export type Stop = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "system.stop";
};
export type VariableRead = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "variable.get";
  name: string;
};
export type VariableWrite = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "variable.set" | "variable.change";
  name: string;
  value: ValueV1;
};
export type VisionClassificationMetric = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "vision.classification.metric";
  metric: "top_label" | "top_confidence" | "matches" | "class_confidence" | "top_labels";
  target?: ValueV1;
  count?: ValueV1;
  x?: ValueV1;
  y?: ValueV1;
  width?: ValueV1;
  height?: ValueV1;
};
export type VisionClassifyRegion = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "vision.classification.region";
  x: ValueV1;
  y: ValueV1;
  width: ValueV1;
  height: ValueV1;
};
export type VisionCodeRead = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "vision.code.read";
  kind: "qr" | "barcode" | "aruco";
  metric?: "text" | "count" | "x" | "y";
};
export type VisionConfig = {
  mode: "conventional" | "objects" | "poses" | "classification" | "segmentation";
};
export type VisionConventionalMetric = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "vision.conventional.metric";
  algorithm: "color" | "line" | "shape" | "motion";
  metric: "present" | "area" | "x" | "y" | "offset" | "count" | "intensity";
  target?: string;
  threshold?: ValueV1;
  polarity?: "dark" | "light";
  x?: ValueV1;
  y?: ValueV1;
  width?: ValueV1;
  height?: ValueV1;
};
export type VisionObjectList = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "vision.object.list";
  min_confidence?: ValueV1;
};
export type VisionObjectMetric = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "vision.object.metric";
  label: ValueV1;
  selection?: "best" | "largest" | "center" | "first";
  metric: "x" | "y" | "confidence" | "area";
};
export type VisionPoseMetric = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "vision.pose.metric";
  metric: "count" | "x" | "y" | "confidence" | "angle" | "gesture" | "movement_count";
  point?: number;
  point_b?: number;
  point_c?: number;
  gesture?: "left_hand_up" | "right_hand_up" | "both_hands_up";
};
export type VisionSegmentDominant = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "vision.segment.dominant";
};
export type VisionSegmentMetric = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "vision.segment.metric";
  class_id: number;
  metric: "present" | "area_percent" | "area_px" | "x" | "y";
  x?: ValueV1;
  y?: ValueV1;
  width?: ValueV1;
  height?: ValueV1;
};
export type VisionTrackMetric = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "vision.track.metric";
  label: ValueV1;
  metric: "id" | "dx" | "dy" | "speed" | "entered" | "exited";
  x?: ValueV1;
  y?: ValueV1;
  width?: ValueV1;
  height?: ValueV1;
};
export type Wait = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "system.wait";
  seconds: ValueV1;
};
export type WaitUntil = {
  block_id?: string | null;
  sample_source?: "current" | "event";
  operation: "control.wait_until";
  condition: ValueV1;
};

export type ProgramV1 = {
  version: 1;
  module_resources?: Array<ModuleResource>;
  module_bindings?: {

};
  module_mapping_key?: string | null;
  module_inventory?: string | null;
  operations?: Array<OperationV1>;
  variables?: Array<string>;
  procedures?: Array<Procedure>;
  events?: Array<ProgramEvent>;
  assets?: Array<ProgramAsset>;
  vision?: VisionConfig | null;
};
