import * as Blockly from "blockly/core";
import "blockly/blocks";
import { beforeAll, expect, it } from "vitest";
import { VISION_MODE_IDS, requiredModeForCapability } from "../../../src/lib/vision";
import { catalog } from "../../../src/components/blockly/block-catalog";
import { registerBlockly, generatePythonFromWorkspaceJson } from "../../../src/components/blockly/workspace";
import { serProgram } from "../../../src/components/blockly/ser-program";
import { buildToolbox } from "../../../src/components/blockly/toolbox";
import { setSerAssets } from "../../../src/components/blockly/asset-options";
import { setHubModules } from "../../../src/components/blockly/module-options";
beforeAll(() => { registerBlockly(); setHubModules([{ address: 8, kind: "infravermelho", available: true }, { address: 9, kind: "infravermelho", available: true }]); });
it("keeps 104 active types and a unique color for every catalog category", () => {
  expect(catalog.blocks.filter(b => !b.legacy)).toHaveLength(104);
  expect(new Set(catalog.categories.map(c => c.colour)).size).toBe(catalog.categories.length);
  for (const block of catalog.blocks.filter(b => b.category)) {
    expect(block.colour).toBe(catalog.categories.find(c => c.id === block.category)?.colour);
  }
  const toolbox = buildToolbox("objects");
  const names = toolbox.contents.map(c => c.name);
  expect(names).toContain("Visão"); expect(names).not.toContain("Classes");
  expect(names).not.toContain("Listas"); expect(names).toContain("Dados");
  const types: string[] = [];
  for (const c of toolbox.contents) if ("contents" in c) {
    for (const b of c.contents ?? []) if ("type" in b) types.push(b.type);
  }
  expect(new Set(types).size).toBe(types.length);
  expect(types).not.toContain("vision_object_area");
});
it("serializes periodic events and exports the same interpreter", () => {
  const json = { blocks: { languageVersion: 0, blocks: [{ type: "event_every_interval", inputs: {
    INTERVAL: { block: { type: "math_number", fields: { NUM: 2 } } },
    DO: { block: { type: "display_show_text", inputs: { TEXT: { block: { type: "text", fields: { TEXT: "tick" } } } } } },
  } }] } };
  expect(serProgram(json).events).toMatchObject([{ event: "periodic", interval: 2, body: [{ operation: "display.show_text", text: "tick" }] }]);
  expect(generatePythonFromWorkspaceJson(json)).toContain("system.execute_program");
});
it("preserves visible region inputs and their connections", () => {
  const workspace = new Blockly.Workspace();
  try {
    const block = workspace.newBlock("vision_color_region");
    const num = workspace.newBlock("math_number"); num.setFieldValue(15, "NUM");
    block.getInput("X")!.connection!.connect(num.outputConnection!);
    const json = Blockly.serialization.workspaces.save(workspace);
    const restored = new Blockly.Workspace();
    try { Blockly.serialization.workspaces.load(json, restored);
      expect(restored.getBlocksByType("vision_color_region")[0].getInputTargetBlock("X")?.getFieldValue("NUM")).toBe(15);
    } finally { restored.dispose(); }
  } finally { workspace.dispose(); }
});
it("shows camera trigger settings directly and preserves them", () => {
  const workspace = new Blockly.Workspace();
  const restored = new Blockly.Workspace();
  try {
    const block = workspace.newBlock("event_when_vision_object");
    expect(block.getInputsInline()).toBe(false);
    expect(block.getField("EXPANDED")).toBeNull();
    expect(block.getInput("EVENT_OPTIONS")?.isVisible()).toBe(true);
    expect(block.getInput("EVENT_TRANSITION")?.isVisible()).toBe(true);
    block.setFieldValue("falling", "TRANSITION");
    block.setFieldValue(.3, "STABLE_SECONDS");
    Blockly.serialization.workspaces.load(Blockly.serialization.workspaces.save(workspace), restored);
    const copy = restored.getBlocksByType("event_when_vision_object")[0];
    expect(copy.getFieldValue("TRANSITION")).toBe("falling");
    expect(copy.getFieldValue("STABLE_SECONDS")).toBe(.3);
    expect(copy.getInput("EVENT_OPTIONS")?.isVisible()).toBe(true);
  } finally { workspace.dispose(); restored.dispose(); }
});
it("keeps event bodies and technical settings visible", () => {
  const workspace = new Blockly.Workspace();
  try {
    for (const definition of catalog.blocks.filter(block => block.type.startsWith("event_") && block.args.some(arg => arg.name === "DO"))) {
      const block = workspace.newBlock(definition.type);
      expect(block.getInput("DO")?.isVisible(), definition.type).toBe(true);
      if (block.getInput("EVENT_OPTIONS")) expect(block.getInput("EVENT_OPTIONS")?.isVisible(), definition.type).toBe(true);
    }
  } finally { workspace.dispose(); }
});
it("shows only the inputs used by servo, classification and positioning modes", () => {
  const workspace = new Blockly.Workspace();
  try {
    const servo = workspace.newBlock("module_servo_position");
    const sideRow = () => servo.inputList.find(input => input.fieldRow.includes(servo.getField("SIDE")!))!;
    expect(servo.getInput("VALUE")?.isVisible()).toBe(true);
    expect(sideRow().isVisible()).toBe(false);
    servo.setFieldValue("preset", "MODE");
    expect(servo.getInput("VALUE")?.isVisible()).toBe(false);
    expect(sideRow().isVisible()).toBe(true);
    const classify = workspace.newBlock("vision_class_top");
    expect(classify.getInput("TARGET")?.isVisible()).toBe(false);
    expect(classify.getInput("COUNT")?.isVisible()).toBe(false);
    classify.setFieldValue("top_labels", "METRIC");
    expect(classify.getInput("COUNT")?.isVisible()).toBe(true);
    classify.setFieldValue("class_confidence", "METRIC");
    expect(classify.getInput("TARGET")?.isVisible()).toBe(true);
    expect(classify.getInput("COUNT")?.isVisible()).toBe(false);
    const position = workspace.newBlock("display_set_position_preset");
    expect(position.getInput("X")?.isVisible()).toBe(false);
    position.setFieldValue("livre", "POS");
    expect(position.getInput("X")?.isVisible()).toBe(true);
    expect(position.getInput("Y")?.isVisible()).toBe(true);
  } finally { workspace.dispose(); }
});
it("keeps connected inactive mode values and abbreviates only the closed label", () => {
  const workspace = new Blockly.Workspace();
  const restored = new Blockly.Workspace();
  try {
    const block = workspace.newBlock("vision_class_top");
    const target = workspace.newBlock("text"); target.setFieldValue("Egyptian cat", "TEXT");
    block.getInput("TARGET")!.connection!.connect(target.outputConnection!);
    block.setFieldValue("class_confidence", "METRIC");
    block.setFieldValue("top_label", "METRIC");
    Blockly.serialization.workspaces.load(Blockly.serialization.workspaces.save(workspace), restored);
    const copy = restored.getBlocksByType("vision_class_top")[0];
    copy.setFieldValue("class_confidence", "METRIC");
    expect(copy.getInputTargetBlock("TARGET")?.getFieldValue("TEXT")).toBe("Egyptian cat");
    const classes = workspace.newBlock("vision_imagenet_class");
    const field = classes.getField("CLASS") as Blockly.FieldDropdown;
    field.setValue("0");
    const option = field.getOptions(false).find(option => Array.isArray(option) && option[1] === "0");
    expect(option).toBeDefined();
    expect(field.getText().length).toBeLessThanOrEqual(24);
    expect(field.getValue()).toBe("0");
  } finally { workspace.dispose(); restored.dispose(); }
});

it("keeps full filenames and unavailable status when abbreviating labels", () => {
  const workspace = new Blockly.Workspace();
  try {
    const name = "video_com_um_nome_muito_longo_para_testar_a_interface.mp4";
    setSerAssets([{ name, sha256: "a".repeat(64), size: 1, kind: "videos" }]);
    const block = workspace.newBlock("display_play_video");
    const field = block.getField("FILE") as Blockly.FieldDropdown;
    field.setValue(name);
    expect(field.getText().length).toBeLessThanOrEqual(24);
    expect(field.getValue()).toBe(name);
    expect(field.getOptions(false)).toContainEqual([name, name]);
    setSerAssets([]);
    // Refresh the dynamic options after the file disappears.
    field.getOptions(false);
    expect(field.getText()).toContain("ausente");
    expect(field.getValue()).toBe(name);
  } finally { setSerAssets([]); workspace.dispose(); }
});
it("keeps short values and units inline while preserving explicit option rows", () => {
  const workspace = new Blockly.Workspace();
  try {
    for (const type of ["module_stepper_move", "module_servo_position", "learning_temperature", "learning_humidity", "vision_color_region", "display_set_position_preset"]) {
      const block = workspace.newBlock(type);
      expect(block.getInputsInline(), type).toBe(true);
    }
    const motor = workspace.newBlock("module_stepper_move");
    expect(motor.getInput("VALUE")?.fieldRow).toContain(motor.getField("ADDRESS"));
    for (const type of ["event_when_stepper_state", "event_when_servo_state", "event_when_environment_state"]) {
      const block = workspace.newBlock(type);
      const header = block.inputList.find(input => input.fieldRow.includes(block.getField("ADDRESS")!));
      expect(header?.fieldRow, type).toContain(block.getField("STATE"));
      expect(block.getInput("DO")?.isVisible(), type).toBe(true);
    }
  } finally { workspace.dispose(); }
});

it("keeps the same nine categories and filters individual blocks for every vision mode", () => {
  const names = buildToolbox("objects").contents.map(category => category.name);
  expect(names).toHaveLength(9);
  for (const mode of VISION_MODE_IDS) {
    const toolbox = buildToolbox(mode);
    expect(toolbox.contents.map(category => category.name)).toEqual(names);
    const types = toolbox.contents.flatMap(category => "contents" in category
      ? (category.contents ?? []).flatMap(item => "type" in item ? [item.type] : []) : []);
    for (const block of catalog.blocks.filter(block => block.category && !block.legacy)) {
      const required = requiredModeForCapability(block.visionCapability ?? null);
      expect(types.includes(block.type), `${mode}: ${block.type}`).toBe(required === null || required === mode);
    }
    for (const type of ["lists_create_with", "lists_length", "controls_forEach", "list_get_item", "list_contains", "ser_data_read", "ser_data_publish"]) {
      const data = toolbox.contents.find(category => category.name === "Dados");
      expect(data && "contents" in data && data.contents?.some(item => "type" in item && item.type === type)).toBe(true);
    }
  }
});
it("shows a lone reading selector inline without an expansion toggle", () => {
  const workspace = new Blockly.Workspace();
  const restored = new Blockly.Workspace();
  try {
    for (const type of ["module_temperature", "module_humidity", "module_light", "native_imu_orientation", "vision_object_list", "vision_class_top", "vision_pose_count", "vision_code_text"]) {
      const block = workspace.newBlock(type);
      expect(block.getField("EXPANDED"), type).toBeNull();
      expect(block.getInput("OPTIONS"), type).toBeNull();
      expect(block.getInput("SAMPLE_SOURCE"), type).toBeNull();
      expect(block.inputList[0].fieldRow, type).toContain(block.getField("SAMPLE_SOURCE"));
      block.setFieldValue("event", "SAMPLE_SOURCE");
    }
    const saved = Blockly.serialization.workspaces.save(workspace);
    for (const block of saved.blocks?.blocks ?? []) block.extraState = { expanded: false };
    Blockly.serialization.workspaces.load(saved, restored);
    for (const block of restored.getAllBlocks(false)) {
      expect(block.getFieldValue("SAMPLE_SOURCE"), block.type).toBe("event");
      expect(block.getField("SAMPLE_SOURCE")?.isVisible(), block.type).toBe(true);
      expect(block.getField("EXPANDED"), block.type).toBeNull();
    }
    const region = workspace.newBlock("vision_color_region");
    expect(region.getField("EXPANDED")).toBeNull();
    expect(region.getInput("X")?.isVisible()).toBe(true);
  } finally { workspace.dispose(); restored.dispose(); }
});
it("exposes the infrared channel directly when the module supports it", () => {
  setHubModules([{ address: 1, kind: "infravermelho", available: true }, { address: 8, kind: "infravermelho", available: true }]);
  const workspace = new Blockly.Workspace();
  try {
    const block = workspace.newBlock("module_infrared");
    block.setFieldValue("8", "ADDRESS");
    const channel = block.inputList.find(input => input.fieldRow.includes(block.getField("CHANNEL")!));
    expect(block.getField("EXPANDED")).toBeNull();
    expect(channel?.isVisible()).toBe(false);
    block.setFieldValue("1", "ADDRESS");
    expect(channel?.isVisible()).toBe(true);
  } finally { workspace.dispose(); }
});

it("never adds expansion checkboxes and exposes all region coordinates", () => {
  const workspace = new Blockly.Workspace();
  try {
    for (const definition of catalog.blocks.filter(block => !block.legacy)) {
      const block = workspace.newBlock(definition.type);
      expect(block.getField("EXPANDED"), definition.type).toBeNull();
      expect(block.getInput("OPTIONS"), definition.type).toBeNull();
    }
    for (const type of ["vision_color_region", "vision_line_region", "vision_segment_region", "vision_track_region", "vision_classify_region", "event_when_track_region"]) {
      const block = workspace.newBlock(type);
      for (const name of ["X", "Y", "WIDTH", "HEIGHT"]) expect(block.getInput(name)?.isVisible(), `${type}: ${name}`).toBe(true);
    }
    const camera = workspace.newBlock("display_show_camera");
    camera.setFieldValue("TRUE", "OVERLAY");
    expect(camera.getInput("MIN_CONF")?.isVisible()).toBe(true);
    camera.setFieldValue("FALSE", "OVERLAY");
    expect(camera.getInput("MIN_CONF")?.isVisible()).toBe(false);
  } finally { workspace.dispose(); }
});

it("groups color and line coordinates in explicit paired rows", () => {
  const workspace = new Blockly.Workspace();
  const restored = new Blockly.Workspace();
  try {
    for (const type of ["vision_color_region", "vision_line_region"]) {
      const block = workspace.newBlock(type);
      const rows: string[][] = [[]];
      for (const input of block.inputList) {
        if (input.name) rows.at(-1)!.push(input.name);
        if (input.type === Blockly.inputs.inputTypes.END_ROW) rows.push([]);
      }
      expect(rows.some(row => row.includes("X") && row.includes("Y") && !row.includes("WIDTH")), type).toBe(true);
      expect(rows.some(row => row.includes("WIDTH") && row.includes("HEIGHT") && !row.includes("X")), type).toBe(true);
      if (type === "vision_line_region") expect(rows.some(row => row.includes("THRESHOLD") && !row.includes("X"))).toBe(true);
      for (const [name, value] of [["X", 10], ["Y", 20], ["WIDTH", 30], ["HEIGHT", 40]] as const) {
        const number = workspace.newBlock("math_number");
        number.setFieldValue(value, "NUM");
        block.getInput(name)!.connection!.connect(number.outputConnection!);
      }
    }
    Blockly.serialization.workspaces.load(Blockly.serialization.workspaces.save(workspace), restored);
    for (const type of ["vision_color_region", "vision_line_region"]) {
      const block = restored.getBlocksByType(type)[0];
      for (const [name, value] of [["X", 10], ["Y", 20], ["WIDTH", 30], ["HEIGHT", 40]] as const)
        expect(block.getInputTargetBlock(name)?.getFieldValue("NUM")).toBe(value);
    }
  } finally { workspace.dispose(); restored.dispose(); }
});
it("preserves saved module addresses when loading before connection and after inventory arrives", () => {
  setHubModules([]);
  const workspace = new Blockly.Workspace();
  const restored = new Blockly.Workspace();
  const definitions = [
    { type: "module_servo_position", fields: { ADDRESS: "32" } },
    { type: "module_stepper_move", fields: { ADDRESS: "16" } },
    { type: "module_temperature", fields: { ADDRESS: "3" } },
    { type: "event_when_ir_pair_changed", fields: { LEFT: "8", RIGHT: "9" } },
  ];
  try {
    Blockly.serialization.workspaces.load({ blocks: { languageVersion: 0, blocks: definitions } }, workspace);
    for (const definition of definitions) {
      const block = workspace.getBlocksByType(definition.type)[0];
      for (const [name, value] of Object.entries(definition.fields)) {
        expect(block.getFieldValue(name), `${definition.type}.${name}`).toBe(value);
        expect(block.getField(name)?.getText()).toContain("indisponível");
      }
    }
    Blockly.serialization.workspaces.load(Blockly.serialization.workspaces.save(workspace), restored);
    setHubModules([{ address: 3, kind: "environment", available: true }, { address: 8, kind: "infravermelho", available: true }, { address: 9, kind: "infravermelho", available: true },
      { address: 16, kind: "motor_de_passo", available: true }, { address: 32, kind: "servomotor", available: true }]);
    for (const definition of definitions) {
      const block = restored.getBlocksByType(definition.type)[0];
      for (const [name, value] of Object.entries(definition.fields)) {
        const field = block.getField(name) as Blockly.FieldDropdown;
        const options = field.getOptions(false);
        expect(field.getValue()).toBe(value);
        expect(options.some(option => Array.isArray(option) && option[1] === value && !String(option[0]).includes("indisponível"))).toBe(true);
      }
    }
  } finally { workspace.dispose(); restored.dispose(); }
});

it("serializes continuous and timed motor modes with explicit units", () => {
  const number=(NUM:number)=>({block:{type:"math_number",fields:{NUM}}});
  const motion={type:"module_stepper_run",fields:{ADDRESS:"16",MODE:"timed",DIRECTION:"-1"},
    inputs:{SECONDS:number(2),SPEED:number(300),ACCELERATION:number(500)}};
  const json={blocks:{languageVersion:0,blocks:[{type:"event_when_program_starts",next:{block:motion}}]}};
  const program=serProgram(json);
  expect(program.operations).toMatchObject([{operation:"stepper.run",mode:"timed",direction:-1,duration:2,speed:300,acceleration:500}]);
  expect(generatePythonFromWorkspaceJson(json)).toContain('stepper.run');
});

it("exposes motion telemetry and lifecycle states without impossible servo stop", () => {
  const workspace=new Blockly.Workspace();
  try {
    const motor=workspace.newBlock("event_when_stepper_state");
    const values=(motor.getField("STATE") as Blockly.FieldDropdown).getOptions(false).map(option=>option[1]);
    expect(values).toEqual(["changed","started","completed","stopped","available","unavailable"]);
    const servo=workspace.newBlock("event_when_servo_state");
    const servoValues=(servo.getField("STATE") as Blockly.FieldDropdown).getOptions(false);
    expect(servoValues).toContainEqual(["comando aceito","completed"]);
    expect(servoValues.some(option=>option[1]==="stopped")).toBe(false);
    const telemetry=workspace.newBlock("module_stepper_read");
    expect((telemetry.getField("METRIC") as Blockly.FieldDropdown).getOptions(false).map(option=>option[1])).toEqual(["state","running","position"]);
  } finally { workspace.dispose(); }
});
it("serializes motor telemetry in a state-change event and preserves event sampling", () => {
  const workspace={blocks:{languageVersion:0,blocks:[{type:"event_when_stepper_state",fields:{ADDRESS:"16",STATE:"changed"},inputs:{
    DO:{block:{type:"display_show_text",inputs:{TEXT:{block:{type:"module_stepper_read",fields:{ADDRESS:"16",METRIC:"position",SAMPLE_SOURCE:"event"}}}}}}
  }}]}};
  expect(serProgram(workspace).events).toMatchObject([{event:"change",condition:{operation:"event.source",resource:"stepper",state:"changed"},
    body:[{operation:"display.show_text",text:{operation:"stepper.read",metric:"position",sample_source:"event"}}]}]);
  expect(generatePythonFromWorkspaceJson(workspace)).toContain('system.execute_program');
});
it("shows edge and hysteresis controls only for sensor threshold mode", () => {
  const workspace=new Blockly.Workspace();
  try {
    for(const [type,field] of [["event_when_temperature","COMPARE"],["event_when_humidity","COMPARE"],["event_when_light","LEVEL"]]) {
      const event=workspace.newBlock(type);
      const row=event.inputList.find(input=>input.fieldRow.includes(event.getField("TRANSITION")!))!;
      expect(row.isVisible()).toBe(true);
      event.setFieldValue("change",field);
      expect(row.isVisible()).toBe(false);
      expect(event.getInput("EVENT_HYSTERESIS")?.isVisible()).toBe(false);
    }
  } finally { workspace.dispose(); }
});
