from typing import Annotated, Literal, Union
from pydantic import BaseModel, ConfigDict, Field, model_validator


class SensorReading(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["module.read"]
    address: Annotated[int, Field(ge=1, le=47)]
    sensor: Literal["temperature_c", "humidity_percent", "light_percent", "infrared"]
    channel: Annotated[int, Field(ge=0, le=1)] = 0


class NativeReading(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["native.read"]
    sensor: Literal["heading_deg", "roll_deg", "pitch_deg", "calibration", "acceleration_m_s2", "gyroscope_deg_s", "microphone_peak"]
    axis: Annotated[int, Field(ge=0, le=2)] = 0


class Calculation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["operator"]
    function: Literal["ADD", "MINUS", "MULTIPLY", "DIVIDE", "POWER", "EQ", "NEQ",
                      "LT", "LTE", "GT", "GTE", "AND", "OR", "NOT", "BETWEEN", "JOIN",
                      "TERNARY", "RANDOM_INT", "ROUND", "ROUNDUP", "ROUNDDOWN", "MODULO",
                      "CONSTRAIN", "ROOT", "ABS", "NEG", "LN", "LOG10", "EXP", "POW10"]
    values: Annotated[list["Value"], Field(max_length=32)]


class VariableRead(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["variable.get"]
    name: Annotated[str, Field(min_length=1, max_length=64)]


class ProcedureValue(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["procedure.value"]
    name: Annotated[str, Field(min_length=1, max_length=64)]
    arguments: list["Value"] = Field(default_factory=list, max_length=16)


class DataRead(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["data.read"]
    channel: "Value"
    default: "Value" = None


Value = Union[str, int, float, bool, None, SensorReading, NativeReading, Calculation, VariableRead, ProcedureValue, DataRead]


class DataPublish(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["data.publish"]
    channel: Value
    value: Value


class ShowText(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    operation: Literal["display.show_text"]
    text: Value


class ModuleAction(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["stepper.move", "stepper.stop", "servo.position"]
    address: Annotated[int, Field(ge=1, le=47)]
    value: Value = 0


class ClearDisplay(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["display.clear"]


class DisplayMedia(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["display.show_image", "display.play_video"]
    file: Value
    loop: bool = False


class DisplayPosition(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["display.position"]
    position: Literal["center", "top_left", "top_center", "top_right", "middle_left", "middle_right", "bottom_left", "bottom_center", "bottom_right", "custom"]
    x: Value = 0
    y: Value = 0


class DisplaySize(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["display.size"]
    width: Value
    height: Value


class ProgramAsset(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(min_length=1, max_length=96)
    sha256: str = Field(pattern=r'^[0-9a-f]{64}$')


class AudioAction(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["audio.play", "audio.tone", "audio.capture"]
    file: Value = ""
    seconds: Value = 2


class Wait(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["system.wait"]
    seconds: Value


class Repeat(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["control.repeat"]
    times: Value
    body: list["Operation"]


class Forever(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["control.forever"]
    body: list["Operation"]


class Condition(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["control.if"]
    condition: Value
    body: list["Operation"]
    otherwise: list["Operation"] = Field(default_factory=list)


class WaitUntil(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["control.wait_until"]
    condition: Value


class Stop(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["system.stop"]


class VariableWrite(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["variable.set", "variable.change"]
    name: Annotated[str, Field(min_length=1, max_length=64)]
    value: Value


class ProcedureCall(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["procedure.call"]
    name: Annotated[str, Field(min_length=1, max_length=64)]
    arguments: list[Value] = Field(default_factory=list, max_length=16)


class ProcedureReturn(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: Literal["procedure.return"]
    condition: Value = True
    value: Value = None


Operation = Union[ShowText, ClearDisplay, DisplayMedia, DisplayPosition, DisplaySize, AudioAction, Wait, ModuleAction, Repeat, Forever, Condition,
                  WaitUntil, Stop, VariableWrite, ProcedureCall, ProcedureReturn, DataPublish]
for schema in (DataRead, DataPublish, Calculation, ProcedureValue, ShowText, DisplayMedia, DisplayPosition, DisplaySize, AudioAction, ModuleAction, Wait, Repeat, Forever, Condition, WaitUntil,
               VariableWrite, ProcedureCall, ProcedureReturn):
    schema.model_rebuild()


class Procedure(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: Annotated[str, Field(min_length=1, max_length=64)]
    parameters: list[str] = Field(default_factory=list, max_length=16)
    body: list[Operation] = Field(default_factory=list, max_length=100)
    returns: bool = False
    return_value: Value = None


class Program(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    version: Annotated[int, Field(ge=1, le=1)]
    operations: list[Operation] = Field(default_factory=list, max_length=100)
    variables: list[str] = Field(default_factory=list, max_length=128)
    procedures: list[Procedure] = Field(default_factory=list, max_length=32)
    events: list["ProgramEvent"] = Field(default_factory=list, max_length=16)
    assets: list[ProgramAsset] = Field(default_factory=list, max_length=32)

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


class ProgramEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    event: Literal["start", "timer"]
    seconds: Value = 0
    body: list[Operation] = Field(default_factory=list, max_length=100)


Program.model_rebuild()
