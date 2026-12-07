import catalog from "./block-catalog.json";

export type BlockArg =
  | { kind: "text_slot"; name: string }
  | { kind: "module_address"; name: string; moduleKind: string }
  | { kind: "infrared_channel"; name: string }
  | { kind: "checkbox"; name: string; checked: boolean }
  | { kind: "dropdown"; name: string; options: [string, string][] }
  | { kind: "vision_class"; name: string }
  | { kind: "voc_class"; name: string }
  | { kind: "pose_point"; name: string }
  | { kind: "imagenet_search"; name: string }
  | { kind: "imagenet_class"; name: string }
  | { kind: "asset_file"; name: string; assetKind: "images" | "videos" | "audio" }
  | { kind: "value_number"; name: string }
  | { kind: "value_string"; name: string }
  | { kind: "value_boolean"; name: string }
  | { kind: "value_list"; name: string }
  | { kind: "value_any"; name: string }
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
  legacy?: boolean;
  colour: string;
  icon?: "servo" | "stepper" | "environment" | "infrared" | "display" | "microphone" | "speaker" | "gyroscope" | "camera" | "data";
  message0: string;
  args: BlockArg[];
  inputsInline?: boolean;
  shape: BlockShape;
  outputType?: string;
  nextStatement?: null;
  visionCapability?: string;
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
