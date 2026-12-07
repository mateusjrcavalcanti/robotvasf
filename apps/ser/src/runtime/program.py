from typing import Annotated, Literal, Union
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PROGRAM_VERSION = 1
MAX_PROGRAM_NODES = 1000
MAX_PROGRAM_DEPTH = 40
ModuleAddress = Union[Annotated[int, Field(ge=1, le=47)], Annotated[str, Field(pattern=r"^[a-zA-Z][\w-]{0,63}$")]]
OptionalModuleAddress = Union[Annotated[int, Field(ge=0, le=47)], Annotated[str, Field(pattern=r"^[a-zA-Z][\w-]{0,63}$")]]


class IRNode(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    block_id: str | None = Field(default=None, min_length=1, max_length=64)
    sample_source: Literal["current", "event"] = "current"



class SensorReading(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["module.read"]
    address: ModuleAddress
    sensor: Literal["temperature_c", "humidity_percent", "light_percent", "infrared"]
    channel: Annotated[int, Field(ge=0, le=1)] = 0


class StepperReading(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["stepper.read"]
    address: ModuleAddress
    metric: Literal["state", "running", "position"] = "state"


class NativeReading(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["native.read"]
    sensor: Literal["roll_deg", "pitch_deg", "acceleration_m_s2", "gyroscope_deg_s", "microphone_peak"]
    axis: Annotated[int, Field(ge=0, le=2)] = 0


class OrientationQuestion(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["orientation.tilted", "orientation.turning", "orientation.turned"]
    side: Literal["left", "right", "forward", "backward"]
    angle: Literal[90, 180] = 90

    @model_validator(mode="after")
    def validate_side(self):
        if self.operation != "orientation.tilted" and self.side not in ("left", "right"):
            raise ValueError("Use esquerda ou direita para medir giro")
        return self


class CameraQuestion(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["camera.count", "camera.sees"]
    label: "Value"


class VisionObjectMetric(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["vision.object.metric"]
    label: "Value"
    selection: Literal["best", "largest", "center", "first"] = "best"
    metric: Literal["x", "y", "confidence", "area"]


class VisionObjectList(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["vision.object.list"]
    min_confidence: "Value" = 50


class VisionClassifyRegion(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["vision.classification.region"]
    x: "Value"
    y: "Value"
    width: "Value"
    height: "Value"


class VisionSegmentMetric(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["vision.segment.metric"]
    class_id: Annotated[int, Field(ge=1, le=20)]
    metric: Literal["present", "area_percent", "area_px", "x", "y"]
    x: "Value" = 0
    y: "Value" = 0
    width: "Value" = 100
    height: "Value" = 100


class VisionSegmentDominant(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["vision.segment.dominant"]


class VisionPoseMetric(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["vision.pose.metric"]
    metric: Literal["count", "x", "y", "confidence", "angle", "gesture", "movement_count"]
    point: Annotated[int, Field(ge=0, le=16)] = 0
    point_b: Annotated[int, Field(ge=0, le=16)] = 0
    point_c: Annotated[int, Field(ge=0, le=16)] = 0
    gesture: Literal["left_hand_up", "right_hand_up", "both_hands_up"] = "left_hand_up"


class VisionConventionalMetric(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["vision.conventional.metric"]
    algorithm: Literal["color", "line", "shape", "motion"]
    metric: Literal["present", "area", "x", "y", "offset", "count", "intensity"]
    target: str = Field(default="", max_length=24)
    threshold: "Value" = 90
    polarity: Literal["dark", "light"] = "dark"
    x: "Value" = 0
    y: "Value" = 0
    width: "Value" = 100
    height: "Value" = 100


class VisionCodeRead(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["vision.code.read"]
    kind: Literal["qr", "barcode", "aruco"]
    metric: Literal["text", "count", "x", "y"] = "text"


class VisionTrackMetric(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["vision.track.metric"]
    label: "Value"
    metric: Literal["id", "dx", "dy", "speed", "entered", "exited"]
    x: "Value" = 0
    y: "Value" = 0
    width: "Value" = 100
    height: "Value" = 100


class VisionClassificationMetric(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["vision.classification.metric"]
    metric: Literal["top_label", "top_confidence", "matches", "class_confidence", "top_labels"]
    target: "Value" = ""
    count: "Value" = 5
    x: "Value" = 25
    y: "Value" = 20
    width: "Value" = 50
    height: "Value" = 60


class ListCreate(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["list.create"]
    items: Annotated[list["Value"], Field(max_length=64)]


class ListLength(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["list.length"]
    list: "Value"


class ListGet(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["list.get"]
    list: "Value"
    index: "Value"


class ListContains(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["list.contains"]
    list: "Value"
    item: "Value"


class VisionConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    mode: Literal["conventional", "objects", "poses", "classification", "segmentation"]



class MarkHeading(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["orientation.mark"]


class Calculation(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["operator"]
    function: Literal["ADD", "MINUS", "MULTIPLY", "DIVIDE", "POWER", "EQ", "NEQ",
                      "LT", "LTE", "GT", "GTE", "AND", "OR", "NOT", "BETWEEN", "JOIN",
                      "TERNARY", "RANDOM_INT", "ROUND", "ROUNDUP", "ROUNDDOWN", "MODULO",
                      "CONSTRAIN", "ROOT", "ABS", "NEG", "LN", "LOG10", "EXP", "POW10"]
    values: Annotated[list["Value"], Field(max_length=32)]


class VariableRead(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["variable.get"]
    name: Annotated[str, Field(min_length=1, max_length=64)]


class ProcedureValue(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["procedure.value"]
    name: Annotated[str, Field(min_length=1, max_length=64)]
    arguments: list["Value"] = Field(default_factory=list, max_length=16)


class DataRead(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["data.read"]
    channel: "Value"
    default: "Value" = None


class EventSource(IRNode):
    operation: Literal["event.source"]
    resource: Literal["ir_pair", "stepper", "servo", "environment", "imu", "microphone", "speaker", "camera", "image", "video", "data"]
    address: OptionalModuleAddress = 0
    right_address: OptionalModuleAddress = 0
    left_channel: Annotated[int, Field(ge=0, le=1)] = 0
    right_channel: Annotated[int, Field(ge=0, le=1)] = 0
    state: Literal["", "completed", "stopped", "started", "changed", "ready", "available", "unavailable"] = ""
    channel: str = Field(default="", max_length=32)


Value = Union[EventSource,
    str, int, float, bool, None,
    SensorReading, StepperReading, NativeReading, OrientationQuestion, CameraQuestion,
    VisionObjectMetric, VisionObjectList, VisionClassifyRegion, VisionSegmentMetric, VisionSegmentDominant, VisionPoseMetric, VisionConventionalMetric, VisionCodeRead, VisionTrackMetric, VisionClassificationMetric,
    ListCreate, ListLength, ListGet, ListContains,
    Calculation, VariableRead, ProcedureValue, DataRead,
]


class DataPublish(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["data.publish"]
    channel: Value
    value: Value


class ShowText(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)

    operation: Literal["display.show_text"]
    text: Value
    position: Literal["center", "top_left", "top_center", "top_right", "middle_left", "middle_right", "bottom_left", "bottom_center", "bottom_right"] = "center"


class ModuleAction(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["stepper.move", "stepper.stop", "servo.position"]
    address: ModuleAddress
    value: Value = 0
    speed: Value = 250
    acceleration: Value = 500


class StepperRun(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["stepper.run"]
    address: ModuleAddress
    mode: Literal["timed", "continuous"] = "continuous"
    direction: Literal[-1, 1] = 1
    duration: Value = 1
    speed: Value = 250
    acceleration: Value = 500


class ClearDisplay(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["display.clear"]
    scope: Literal["all", "texts", "media", "text"] = "all"
    key: str = Field(default="", max_length=64)


class DisplayMedia(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["display.show_image", "display.play_video"]
    file: Value
    loop: bool = False


class DisplayCamera(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["display.show_camera", "display.hide_camera"]
    overlay: bool = True
    min_confidence: "Value" = 50


class DisplayPosition(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["display.position"]
    position: Literal["center", "top_left", "top_center", "top_right", "middle_left", "middle_right", "bottom_left", "bottom_center", "bottom_right", "custom"]
    x: Value = 0
    y: Value = 0


class DisplaySize(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["display.size"]
    width: Value
    height: Value


class ProgramAsset(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(min_length=1, max_length=96)
    sha256: str = Field(pattern=r'^[0-9a-f]{64}$')


class AudioAction(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["audio.capture_while", "audio.play_recording", "audio.play", "audio.tone", "audio.capture", "audio.note", "audio.stop"]
    loop: bool = False
    file: Value = ""
    seconds: Value = 2
    note: Literal["C", "D", "E", "F", "G", "A", "B"] = "C"
    condition: Value = True


class Wait(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["system.wait"]
    seconds: Value


class StepperTurn(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["stepper.turn"]
    address: ModuleAddress
    value: Value
    sense: Literal["clockwise", "counterclockwise"]
    steps_per_turn: Annotated[int, Field(ge=1, le=20000)] = 4096


class Repeat(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["control.repeat"]
    times: Value
    body: list["Operation"]


class Forever(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["control.forever"]
    body: list["Operation"]


class ForEach(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["control.for_each"]
    variable: Annotated[str, Field(min_length=1, max_length=64)]
    list: Value
    body: list["Operation"]


class Condition(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["control.if"]
    condition: Value
    body: list["Operation"]
    otherwise: list["Operation"] = Field(default_factory=list)


class WaitUntil(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["control.wait_until"]
    condition: Value


class Stop(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["system.stop"]


class VariableWrite(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["variable.set", "variable.change"]
    name: Annotated[str, Field(min_length=1, max_length=64)]
    value: Value


class ProcedureCall(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["procedure.call"]
    name: Annotated[str, Field(min_length=1, max_length=64)]
    arguments: list[Value] = Field(default_factory=list, max_length=16)


class ProcedureReturn(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["procedure.return"]
    condition: Value = True
    value: Value = None


Operation = Union[MarkHeading, ShowText, ClearDisplay, DisplayMedia, DisplayCamera, DisplayPosition, DisplaySize, AudioAction, Wait, ModuleAction, StepperRun, StepperTurn, Repeat, Forever, ForEach, Condition,
                  WaitUntil, Stop, VariableWrite, ProcedureCall, ProcedureReturn, DataPublish]
for schema in (DataRead, DataPublish, Calculation, CameraQuestion, VisionObjectMetric, VisionObjectList, VisionSegmentMetric, VisionSegmentDominant, VisionPoseMetric, VisionConventionalMetric, VisionCodeRead, VisionTrackMetric, VisionClassificationMetric, ListCreate, ListLength, ListGet, ListContains, ProcedureValue, ShowText, DisplayMedia, DisplayCamera, DisplayPosition, DisplaySize, AudioAction, ModuleAction, StepperRun, Wait, Repeat, Forever, ForEach, Condition, WaitUntil,
               VariableWrite, ProcedureCall, ProcedureReturn):
    schema.model_rebuild()


class Procedure(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: Annotated[str, Field(min_length=1, max_length=64)]
    parameters: list[str] = Field(default_factory=list, max_length=16)
    body: list[Operation] = Field(default_factory=list, max_length=100)
    returns: bool = False
    return_value: Value = None


class ModuleResource(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(pattern=r"^[a-zA-Z][\w-]{0,63}$")
    name: str = Field(min_length=1, max_length=64)
    kind: Literal["infravermelho", "ambiental", "servomotor", "motor_de_passo"]


class ModuleBinding(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    address: Annotated[int, Field(ge=1, le=47)]
    channel: Annotated[int, Field(ge=0, le=1)] = 0


class Program(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    version: Literal[1]
    module_resources: list[ModuleResource] = Field(default_factory=list, max_length=32)
    module_bindings: dict[str, ModuleBinding] = Field(default_factory=dict, max_length=32)
    module_mapping_key: str | None = Field(default=None, min_length=1, max_length=96)
    module_inventory: str | None = Field(default=None, max_length=8192)
    operations: list[Operation] = Field(default_factory=list, max_length=100)
    variables: list[str] = Field(default_factory=list, max_length=128)
    procedures: list[Procedure] = Field(default_factory=list, max_length=32)
    events: list["ProgramEvent"] = Field(default_factory=list, max_length=16)
    assets: list[ProgramAsset] = Field(default_factory=list, max_length=32)
    vision: VisionConfig | None = None

    @field_validator("version", mode="before")
    @classmethod
    def validate_version_type(cls, value):
        if type(value) is not int:
            raise ValueError("Versão do programa deve ser um número inteiro")
        return value

    @model_validator(mode="before")
    @classmethod
    def validate_tree_limits(cls, data):
        if not isinstance(data, dict):
            return data
        pending = [(data, 0)]
        nodes = 0
        while pending:
            item, depth = pending.pop()
            if depth > MAX_PROGRAM_DEPTH:
                raise ValueError("Programa excede a profundidade suportada")
            if isinstance(item, dict):
                if "operation" in item:
                    nodes += 1
                    if nodes > MAX_PROGRAM_NODES:
                        raise ValueError("Programa excede 1000 operações/valores")
                pending.extend((child, depth + 1) for child in item.values())
            elif isinstance(item, list):
                pending.extend((child, depth + 1) for child in item)
        return data

    @model_validator(mode="after")
    def validate_structure(self):
        from runtime.assets import asset_name
        for asset in self.assets:
            asset_name(asset.name)
        if len({asset.name for asset in self.assets}) != len(self.assets):
            raise ValueError("Nomes de arquivo duplicados")
        if bool(self.operations) == bool(self.events):
            raise ValueError("Use operações ou eventos, exclusivamente")
        names = [procedure.name for procedure in self.procedures]
        if len(set(names)) != len(names):
            raise ValueError("Procedimentos duplicados")
        for procedure in self.procedures:
            if len(set(procedure.parameters)) != len(procedure.parameters):
                raise ValueError("Parâmetros duplicados")
        if any(not name or len(name) > 64 for name in self.variables + [name for procedure in self.procedures for name in procedure.parameters]):
            raise ValueError("Nome de variável inválido")
        return self


class ProgramEvent(IRNode):
    model_config = ConfigDict(extra="forbid", strict=True)
    event: Literal["start", "timer", "periodic", "change", "detect", "sound", "condition"]
    transition: Literal["rising", "falling", "change"] = "rising"
    interval: Annotated[float, Field(ge=.05, le=86400)] = .1
    tolerance: Annotated[float, Field(ge=0, le=1e12)] = 0.0
    hysteresis: Annotated[float, Field(ge=0, le=1e12)] = 0.0
    stable_seconds: Annotated[float, Field(ge=0, le=60)] = .05
    initial: bool = True
    sensor: SensorReading | None = None
    condition: Value = None
    seconds: Value = 0
    body: list[Operation] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def validate_sensor(self):
        if self.event == "detect" and (self.sensor is None or self.sensor.sensor != "infrared"):
            raise ValueError("Selecione um sensor infravermelho para o evento de detecção")
        if self.event in ("condition", "change") and self.condition is None:
            raise ValueError("Informe uma condição válida para o evento")
        return self


Program.model_rebuild()
