import type { ProgramV1 } from "./generated/program-v1";

export type ProgramCapabilities = {
  program_versions?: number[];
  program_features?: string[];
  program_limits?: { nodes: number; depth: number };
};

export function prepareProgramForSer(program: ProgramV1, capabilities: ProgramCapabilities): ProgramV1 {
  if (program.module_resources?.length && !capabilities.program_features?.includes("module_mapping")) {
    throw Error("Atualize o SER para executar projetos com mapeamento de módulos.");
  }
  const versions = capabilities.program_versions ?? [1];
  if (!versions.includes(program.version)) {
    throw new Error(`O SER não aceita a versão ${program.version} do programa.`);
  }
  const limits = capabilities.program_limits ?? { nodes: 1000, depth: 40 };
  let nodes = 0;
  function inspect(value: unknown, depth: number): void {
    if (depth > limits.depth) throw new Error(`O programa excede a profundidade aceita pelo SER (${limits.depth}).`);
    if (Array.isArray(value)) {
      value.forEach(item => inspect(item, depth + 1));
    } else if (value && typeof value === "object") {
      const record = value as Record<string, unknown>;
      if ((record.operation === "audio.capture_while" || record.operation === "audio.play_recording") && !capabilities.program_features?.includes("temporary_audio")) {
        throw Error("Atualize o SER para gravar áudio por presença e reproduzir a gravação temporária.");
      }
      if ((record.operation === "stepper.read" || record.operation === "event.source" && record.resource === "stepper" && record.state === "changed") && !capabilities.program_features?.includes("stepper_telemetry")) {
        throw Error("Atualize o SER para consultar o estado do motor e receber suas mudanças.");
      }
      if (record.operation === "stepper.run" && !capabilities.program_features?.includes("motion_leases")) {
        throw Error("Atualize o SER e o firmware dos módulos para usar movimento contínuo ou por tempo.");
      }
      if ("operation" in record && ++nodes > limits.nodes) {
        throw new Error(`O programa excede o limite de ${limits.nodes} operações/valores do SER.`);
      }
      Object.values(record).forEach(item => inspect(item, depth + 1));
    }
  }
  inspect(program, 0);
  const keepBlockIds = capabilities.program_features?.includes("block_id");
  const keepTextLayers = capabilities.program_features?.includes("text_layers");
  if (keepBlockIds && keepTextLayers) return program;
  function removeBlockIds(value: unknown): unknown {
    if (Array.isArray(value)) return value.map(removeBlockIds);
    if (value && typeof value === "object") {
      const operation = (value as Record<string, unknown>).operation;
      return Object.fromEntries(Object.entries(value).filter(([key]) =>
        (keepBlockIds || key !== "block_id") &&
        (keepTextLayers || operation !== "display.show_text" || key !== "position"))
        .map(([key, item]) => [key, removeBlockIds(item)]));
    }
    return value;
  }
  return removeBlockIds(program) as ProgramV1;
}
