import catalog from "./block-catalog.json";

export type BlockArg =
  | { kind: "module_address"; name: string; moduleKind: string }
  | { kind: "infrared_channel"; name: string }
  | { kind: "checkbox"; name: string; checked: boolean }
  | { kind: "dropdown"; name: string; options: [string, string][] }
  | { kind: "value_number"; name: string }
  | { kind: "value_string"; name: string }
  | { kind: "value_boolean"; name: string }
  | { kind: "statement"; name: string };

export type BlockShape = "statement" | "value" | "hat";

export type BlockRuntime = {
  import: string;
  alias: string;
  call: string;
  boolFields?: string[];
};

export type BlockDefinition = {
  type: string;
  category: string | null;
  colour: string;
  message0: string;
  args: BlockArg[];
  shape: BlockShape;
  outputType?: string;
  nextStatement?: null;
  runtime: BlockRuntime | null;
};

export type BlockCategory = {
  id: string;
  name: string;
  colour: string;
};

export type BlockCatalog = {
  categories: BlockCategory[];
  blocks: BlockDefinition[];
};

const typedCatalog = catalog as BlockCatalog;

export { typedCatalog as catalog };
