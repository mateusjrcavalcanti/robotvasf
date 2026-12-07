import { describe, expect, it } from "vitest";
import { prepareProgramForSer } from "../../src/lib/program-compat";
import type { ProgramV1 } from "../../src/lib/generated/program-v1";

const program: ProgramV1 = { version: 1, operations: [
  { operation: "display.show_text", block_id: "statement", text: {
    operation: "variable.get", block_id: "expression", name: "item",
  } },
] };

describe("compatibilidade da IR com o SER", () => {
  it.each(["audio.capture_while", "audio.play_recording"] as const)("checks temporary audio support before sending %s", operation => {
    const audio: ProgramV1 = { version: 1, events: [{ event: "start", body: [
      operation === "audio.capture_while" ? { operation, condition: true } : { operation },
    ] }] };
    expect(() => prepareProgramForSer(audio, {})).toThrow("Atualize o SER para gravar áudio");
    expect(prepareProgramForSer(audio, { program_features: ["temporary_audio", "block_id", "text_layers"] })).toBe(audio);
  });
  it("preserva a origem quando o SER anuncia suporte", () => {
    expect(prepareProgramForSer(program, { program_versions: [1], program_features: ["block_id", "text_layers"] }))
      .toBe(program);
  });

  it("retira a posição do texto ao enviar para um SER sem camadas de texto", () => {
    const positioned: ProgramV1 = { version: 1, operations: [
      { operation: "display.show_text", block_id: "texto", text: "Olá", position: "top_right" },
    ] };
    expect(prepareProgramForSer(positioned, { program_features: ["block_id"] })).toEqual({
      version: 1, operations: [{ operation: "display.show_text", block_id: "texto", text: "Olá" }],
    });
    expect(positioned.operations?.[0]).toHaveProperty("position", "top_right");
  });

  it("retira IDs somente na transferência para um SER antigo", () => {
    expect(prepareProgramForSer(program, {})).toEqual({ version: 1, operations: [
      { operation: "display.show_text", text: { operation: "variable.get", name: "item" } },
    ] });
    expect(program.operations?.[0].block_id).toBe("statement");
  });

  it("recusa uma versão que o SER não anunciou", () => {
    expect(() => prepareProgramForSer(program, { program_versions: [2] }))
      .toThrow("não aceita a versão 1");
  });

  it("aplica os limites anunciados antes do envio BLE", () => {
    expect(() => prepareProgramForSer(program, { program_limits: { nodes: 1, depth: 40 } }))
      .toThrow("limite de 1 operações/valores");
    expect(() => prepareProgramForSer(program, { program_limits: { nodes: 1000, depth: 2 } }))
      .toThrow("profundidade aceita pelo SER");
  });
  it("requires the motion contract for continuous and timed commands", () => {
    const motion:ProgramV1={version:1,operations:[{operation:"stepper.run",address:16,mode:"continuous",direction:1}]};
    expect(()=>prepareProgramForSer(motion,{})).toThrow("Atualize o SER e o firmware");
    expect(prepareProgramForSer(motion,{program_features:["motion_leases","block_id","text_layers"]})).toBe(motion);
  });

  it("requires motor telemetry support for readings and change events", () => {
    const telemetry:ProgramV1={version:1,operations:[{operation:"display.show_text",text:{operation:"stepper.read",address:16,metric:"state"}}]};
    expect(()=>prepareProgramForSer(telemetry,{})).toThrow("Atualize o SER");
    expect(prepareProgramForSer(telemetry,{program_features:["stepper_telemetry","block_id","text_layers"]})).toBe(telemetry);
  });

});
