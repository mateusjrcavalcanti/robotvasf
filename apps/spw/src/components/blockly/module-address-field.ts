import * as Blockly from "blockly/core";
import { workspaceResources } from "./resource-workspace";
import { moduleAddressOptions } from "./module-options";

/** Loading a project must preserve its address even before inventory arrives. */
export class ModuleAddressField extends Blockly.FieldDropdown {
  private validatingAddress?: string;

  constructor(kind: string) {
    super(function(this: Blockly.FieldDropdown) {
      const field = this as ModuleAddressField;
      const resources = workspaceResources(field.getSourceBlock()?.workspace);
      if (resources) {
        const options: [string, string][] = resources.filter(resource => resource.kind === (kind === "environment" ? "ambiental" : kind)).map(resource => [resource.name, resource.id]);
        const selected = field.validatingAddress ?? field.getValue();
        if (selected && selected !== "__add__" && !options.some(option => option[1] === selected)) options.push(["Recurso não cadastrado", selected]);
        if (!options.length) options.push(["Selecione um módulo", ""]);
        options.push(["Adicionar módulo…", "__add__"]);
        return options;
      }
      return moduleAddressOptions(kind, field.getSourceBlock()?.isInFlyout
        ? null : field.validatingAddress ?? field.getValue());
    });
  }

  static override fromJson(options: Blockly.FieldConfig) {
    return new ModuleAddressField(String((options as Blockly.FieldConfig & { moduleKind?: string }).moduleKind ?? ""));
  }

  protected override doClassValidation_(value?: string): string | null {
    if (value === "__add__") {
      if (typeof window !== "undefined") window.dispatchEvent(new CustomEvent("robotvasf:map-modules"));
      return null;
    }
    this.validatingAddress = value;
    try {
      // FieldDropdown otherwise validates against the previous selected address,
      // rejecting the incoming saved value when the device is disconnected.
      this.getOptions(false);
      return super.doClassValidation_(value);
    } finally {
      this.validatingAddress = undefined;
    }
  }
}
