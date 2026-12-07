import * as Blockly from "blockly/core";
import * as En from "blockly/msg/en";
import "blockly/blocks";
import { beforeAll, describe, expect, it } from "vitest";

import { registerBlocks } from "../../../src/components/blockly/blocks";
import { registerPythonGenerators } from "../../../src/components/blockly/generators";
import { serProgram } from "../../../src/components/blockly/ser-program";
import { buildToolbox } from "../../../src/components/blockly/toolbox";
import { HELLO_WORLD_WORKSPACE_JSON } from "../../../src/components/blockly/workspace-templates";
import { newDocument, projectSchema } from "../../../src/lib/project";
import {
  analyzeWorkspaceVision,
  visionBlockWarning,
  visionModeLabel,
} from "../../../src/lib/vision";

beforeAll(() => {
  const locale = En as unknown as Record<string, unknown>;
  Blockly.setLocale((locale.default ?? locale) as Record<string, string>);
  registerBlocks();
  registerPythonGenerators();
});

describe("Vision toolbox, compatibility, persistence and 1D lists", () => {
  it("groups vision blocks by function and compatible mode", () => {
    const conventional = buildToolbox("conventional");
    const objects = buildToolbox("objects");
    const conventionalVision = conventional.contents.find((c) => c.name === "Visão");
    const objectsVision = objects.contents.find((c) => c.name === "Visão");
    expect(conventionalVision).toBeDefined();
    expect(objectsVision).toBeDefined();
    const convContents = "contents" in conventionalVision! ? (conventionalVision.contents ?? []) : [];
    expect(convContents.some((item) => "type" in item && item.type === "vision_color_region")).toBe(true);
    expect(convContents.some((item) => "type" in item && item.type === "vision_object_sees")).toBe(false);
    const objectTypes = "contents" in objectsVision!
      ? (objectsVision.contents ?? []).map((item) => ("type" in item ? item.type : ""))
      : [];
    expect(objectTypes).toContain("vision_object_sees");
    expect(objectTypes).toContain("vision_object_list");
    expect(objectTypes).not.toContain("learning_camera_sees");
    expect(objectTypes).not.toContain("learning_camera_count");
    expect(newDocument().visionMode).toBe("objects");

    const objectsEvents = objects.contents.find((c) => c.name === "Eventos");
    const convEvents = conventional.contents.find((c) => c.name === "Eventos");
    const objectEventTypes = "contents" in objectsEvents!
      ? (objectsEvents.contents ?? []).map((item) => ("type" in item ? item.type : ""))
      : [];
    const convEventTypes = "contents" in convEvents!
      ? (convEvents.contents ?? []).map((item) => ("type" in item ? item.type : ""))
      : [];
    expect(objectEventTypes).toContain("event_when_vision_object");
    expect(objectEventTypes).toContain("event_when_light");
    expect(objectEventTypes).toContain("event_when_tilted");
    expect(convEventTypes).not.toContain("event_when_vision_object");
  });

  it("shows and serializes region classification only in classification mode", () => {
    const classification = buildToolbox("classification");
    const category = classification.contents.find((c) => c.name === "Visão");
    const types = "contents" in category!
      ? (category.contents ?? []).map((item) => ("type" in item ? item.type : "")) : [];
    expect(types).toContain("vision_classify_region");
    expect(types).not.toContain("vision_object_list");
    const workspace = new Blockly.Workspace();
    try {
      const start = workspace.newBlock("event_when_program_starts");
      const show = workspace.newBlock("display_show_text");
      const classify = workspace.newBlock("vision_classify_region");
      for (const [name, amount] of [["X", 25], ["Y", 20], ["WIDTH", 50], ["HEIGHT", 60]] as const) {
        const number = workspace.newBlock("math_number");
        number.setFieldValue(String(amount), "NUM");
        classify.getInput(name)!.connection!.connect(number.outputConnection!);
      }
      show.getInput("TEXT")!.connection!.connect(classify.outputConnection!);
      start.nextConnection!.connect(show.previousConnection!);
      const program = serProgram(Blockly.serialization.workspaces.save(workspace), "classification");
      expect(program.vision).toEqual({ mode: "classification" });
      expect(program.operations).toMatchObject([{ operation: "display.show_text", text: {
        operation: "vision.classification.region", x: 25, y: 20, width: 50, height: 60,
      } }]);
    } finally {
      workspace.dispose();
    }
  });

  it("serializes sensor and vision condition events cleanly", () => {
    const workspace = new Blockly.Workspace();
    try {
      const event = workspace.newBlock("event_when_vision_object");
      event.setFieldValue("person", "CLASS");
      const show = workspace.newBlock("display_show_text");
      const text = workspace.newBlock("text");
      text.setFieldValue("Pessoa!", "TEXT");
      show.getInput("TEXT")!.connection!.connect(text.outputConnection!);
      event.getInput("DO")!.connection!.connect(show.previousConnection!);

      const json = Blockly.serialization.workspaces.save(workspace);
      const program = serProgram(json, "objects");
      expect(program.vision).toEqual({ mode: "objects" });
      expect(program.events).toMatchObject([
        {
          event: "condition",
          condition: { operation: "camera.sees", label: "person" },
          body: [{ operation: "display.show_text", text: "Pessoa!" }],
        },
      ]);
      expect(() => serProgram(json, "poses")).toThrow(/modo/i);
    } finally {
      workspace.dispose();
    }
  });

  it("serializes pose angle and gesture with stable COCO point IDs", () => {
    const workspace = new Blockly.Workspace();
    try {
      const start = workspace.newBlock("event_when_program_starts");
      const showAngle = workspace.newBlock("display_show_text");
      const angle = workspace.newBlock("vision_pose_angle");
      angle.setFieldValue("5", "POINT");
      angle.setFieldValue("7", "POINT_B");
      angle.setFieldValue("9", "POINT_C");
      showAngle.getInput("TEXT")!.connection!.connect(angle.outputConnection!);
      start.nextConnection!.connect(showAngle.previousConnection!);
      const showGesture = workspace.newBlock("display_show_text");
      const gesture = workspace.newBlock("vision_pose_gesture");
      gesture.setFieldValue("both_hands_up", "GESTURE");
      showGesture.getInput("TEXT")!.connection!.connect(gesture.outputConnection!);
      showAngle.nextConnection!.connect(showGesture.previousConnection!);
      const program = serProgram(Blockly.serialization.workspaces.save(workspace), "poses");
      expect(program.operations).toMatchObject([
        { operation: "display.show_text", text: { operation: "vision.pose.metric", metric: "angle",
          point: 5, point_b: 7, point_c: 9 } },
        { operation: "display.show_text", text: { operation: "vision.pose.metric", metric: "gesture",
          gesture: "both_hands_up" } },
      ]);
    } finally {
      workspace.dispose();
    }
  });

  it("serializes gesture event and movement counter in pose mode", () => {
    const workspace = new Blockly.Workspace();
    try {
      const event = workspace.newBlock("event_when_gesture");
      event.setFieldValue("right_hand_up", "GESTURE");
      const show = workspace.newBlock("display_show_text");
      const count = workspace.newBlock("vision_pose_movement_count");
      count.setFieldValue("right_hand_up", "GESTURE");
      show.getInput("TEXT")!.connection!.connect(count.outputConnection!);
      event.getInput("DO")!.connection!.connect(show.previousConnection!);
      const program = serProgram(Blockly.serialization.workspaces.save(workspace), "poses");
      expect(program.events).toMatchObject([{ event: "condition", condition: {
        operation: "vision.pose.metric", metric: "gesture", gesture: "right_hand_up",
      }, body: [{ operation: "display.show_text", text: {
        operation: "vision.pose.metric", metric: "movement_count", gesture: "right_hand_up",
      } }] }]);
    } finally {
      workspace.dispose();
    }
  });

  it("serializes QR and ArUco readers without requiring a neural model", () => {
    const workspace = new Blockly.Workspace();
    try {
      const start = workspace.newBlock("event_when_program_starts");
      const show = workspace.newBlock("display_show_text");
      const reader = workspace.newBlock("vision_code_text");
      reader.setFieldValue("aruco", "KIND");
      show.getInput("TEXT")!.connection!.connect(reader.outputConnection!);
      start.nextConnection!.connect(show.previousConnection!);
      const program = serProgram(Blockly.serialization.workspaces.save(workspace), "conventional");
      expect(program.operations).toMatchObject([{ operation: "display.show_text", text: {
        operation: "vision.code.read", kind: "aruco", metric: "text",
      } }]);
    } finally {
      workspace.dispose();
    }
  });

  it("preserves configurable line polarity, threshold and region", () => {
    const workspace = new Blockly.Workspace();
    try {
      const start = workspace.newBlock("event_when_program_starts");
      const show = workspace.newBlock("display_show_text");
      const line = workspace.newBlock("vision_line_region");
      line.setFieldValue("light", "POLARITY");
      for (const [name, amount] of Object.entries({ THRESHOLD: 140, X: 10, Y: 60, WIDTH: 80, HEIGHT: 35 })) {
        const number = workspace.newBlock("math_number");
        number.setFieldValue(String(amount), "NUM");
        line.getInput(name)!.connection!.connect(number.outputConnection!);
      }
      show.getInput("TEXT")!.connection!.connect(line.outputConnection!);
      start.nextConnection!.connect(show.previousConnection!);
      const program = serProgram(Blockly.serialization.workspaces.save(workspace), "conventional");
      expect(program.operations).toMatchObject([{ operation: "display.show_text", text: {
        operation: "vision.conventional.metric", algorithm: "line", metric: "offset",
        threshold: 140, polarity: "light", x: 10, y: 60, width: 80, height: 35,
      } }]);
    } finally {
      workspace.dispose();
    }
  });

  it("serializes segment coverage inside a selected region", () => {
    const workspace = new Blockly.Workspace();
    try {
      const start = workspace.newBlock("event_when_program_starts");
      const show = workspace.newBlock("display_show_text");
      const region = workspace.newBlock("vision_segment_region");
      region.setFieldValue("8", "CLASS");
      for (const [name, amount] of Object.entries({ X: 0, Y: 0, WIDTH: 50, HEIGHT: 50 })) {
        const number = workspace.newBlock("math_number");
        number.setFieldValue(String(amount), "NUM");
        region.getInput(name)!.connection!.connect(number.outputConnection!);
      }
      show.getInput("TEXT")!.connection!.connect(region.outputConnection!);
      start.nextConnection!.connect(show.previousConnection!);
      const program = serProgram(Blockly.serialization.workspaces.save(workspace), "segmentation");
      expect(program.operations).toMatchObject([{ operation: "display.show_text", text: {
        operation: "vision.segment.metric", class_id: 8, metric: "area_percent",
        x: 0, y: 0, width: 50, height: 50,
      } }]);
    } finally {
      workspace.dispose();
    }
  });

  it("serializes object entry into a region as an event", () => {
    const workspace = new Blockly.Workspace();
    try {
      const event = workspace.newBlock("event_when_track_region");
      event.setFieldValue("person", "CLASS");
      event.setFieldValue("entered", "METRIC");
      for (const [name, amount] of Object.entries({ X: 25, Y: 25, WIDTH: 50, HEIGHT: 50 })) {
        const number = workspace.newBlock("math_number");
        number.setFieldValue(String(amount), "NUM");
        event.getInput(name)!.connection!.connect(number.outputConnection!);
      }
      const show = workspace.newBlock("display_show_text");
      const message = workspace.newBlock("text");
      message.setFieldValue("Entrou", "TEXT");
      show.getInput("TEXT")!.connection!.connect(message.outputConnection!);
      event.getInput("DO")!.connection!.connect(show.previousConnection!);
      const program = serProgram(Blockly.serialization.workspaces.save(workspace), "objects");
      expect(program.events).toMatchObject([{ event: "condition", condition: {
        operation: "vision.track.metric", label: "person", metric: "entered",
        x: 25, y: 25, width: 50, height: 50,
      }, body: [{ operation: "display.show_text", text: "Entrou" }] }]);
    } finally {
      workspace.dispose();
    }
  });

  it("serializes segmentation and motion events with their required mode", () => {
    const workspace = new Blockly.Workspace();
    try {
      const event = workspace.newBlock("event_when_segment_area");
      event.setFieldValue("15", "CLASS");
      const limit = workspace.newBlock("math_number");
      limit.setFieldValue("20", "NUM");
      event.getInput("LIMIT")!.connection!.connect(limit.outputConnection!);
      const show = workspace.newBlock("display_show_text");
      const text = workspace.newBlock("text");
      text.setFieldValue("Pessoa", "TEXT");
      show.getInput("TEXT")!.connection!.connect(text.outputConnection!);
      event.getInput("DO")!.connection!.connect(show.previousConnection!);
      const program = serProgram(Blockly.serialization.workspaces.save(workspace), "segmentation");
      expect(program.events).toMatchObject([{ event: "condition", condition: {
        operation: "operator", function: "GT", values: [
          { operation: "vision.segment.metric", class_id: 15, metric: "area_percent" }, 20,
        ],
      } }]);
    } finally {
      workspace.dispose();
    }
  });

  it("preserves workspace blocks and emits ser-vision warnings when switching modes", () => {
    const workspace = new Blockly.Workspace();
    try {
      const start = workspace.newBlock("event_when_program_starts");
      const sees = workspace.newBlock("vision_object_sees");
      const cond = workspace.newBlock("control_if");
      cond.getInput("COND")!.connection!.connect(sees.outputConnection!);
      start.nextConnection!.connect(cond.previousConnection!);

      const json = Blockly.serialization.workspaces.save(workspace);
      const analysisMismatch = analyzeWorkspaceVision(json, "poses");
      expect(analysisMismatch.usesVision).toBe(true);
      expect(analysisMismatch.incompatibleTypes).toEqual(["vision_object_sees"]);
      expect(analysisMismatch.suggestedMode).toBe("objects");
      expect(visionBlockWarning("vision_object_sees", "poses")).toContain(visionModeLabel("objects"));
      expect(visionBlockWarning("vision_object_sees", "objects")).toBeNull();
      expect(() => serProgram(json, "poses")).toThrow(/modo/i);
    } finally {
      workspace.dispose();
    }
  });

  it("omits vision in serProgram for programs without vision blocks", () => {
    const program = serProgram(HELLO_WORLD_WORKSPACE_JSON, "objects");
    expect(program.vision).toBeUndefined();
  });

  it("serializes object vision blocks and native 1D lists cleanly", () => {
    const workspace = new Blockly.Workspace();
    try {
      const variable = workspace.getVariableMap().createVariable("item", "");
      const start = workspace.newBlock("event_when_program_starts");
      const loop = workspace.newBlock("controls_forEach");
      loop.setFieldValue(variable.getId(), "VAR");
      const listBlock = workspace.newBlock("vision_object_list");
      const conf = workspace.newBlock("math_number");
      conf.setFieldValue("60", "NUM");
      listBlock.getInput("MIN_CONF")!.connection!.connect(conf.outputConnection!);
      loop.getInput("LIST")!.connection!.connect(listBlock.outputConnection!);
      const show = workspace.newBlock("display_show_text");
      const varGet = workspace.newBlock("variables_get");
      varGet.setFieldValue(variable.getId(), "VAR");
      show.getInput("TEXT")!.connection!.connect(varGet.outputConnection!);
      loop.getInput("DO")!.connection!.connect(show.previousConnection!);
      start.nextConnection!.connect(loop.previousConnection!);

      const json = Blockly.serialization.workspaces.save(workspace);
      const program = serProgram(json, "objects");
      expect(program.vision).toEqual({ mode: "objects" });
      expect(program.operations).toMatchObject([
        {
          operation: "control.for_each",
          variable: "item",
          list: { operation: "vision.object.list", min_confidence: 60 },
          body: [{ operation: "display.show_text", text: { operation: "variable.get", name: "item" } }],
        },
      ]);
    } finally {
      workspace.dispose();
    }
  });

  it("keeps backward compatibility for v1 projects without visionMode and infers objects for legacy camera blocks", () => {
    const legacy = projectSchema.parse({
      schemaVersion: 1,
      id: "4b169f32-c741-4cee-b69d-afc288f89a9f",
      name: "Legado Câmera",
      createdAt: "2026-11-30T00:00:00.000Z",
      updatedAt: "2026-11-30T00:00:00.000Z",
      workspace: {
        blocks: {
          blocks: [{ type: "event_when_program_starts", next: { block: { type: "control_if", inputs: { COND: { block: { type: "learning_camera_sees" } } } } } }],
        },
      },
      generatedPython: "",
    });
    const doc = newDocument(legacy);
    expect(doc.visionMode).toBe("objects");
  });
});
