from runtime.context import modules
from runtime.modules.catalog import module_at


def inventory():
    result = []
    for item in modules().inventory():
        definition = module_at(item["address"])
        result.append({"address": definition.address, "name": definition.name,
                       "capabilities": list(definition.capabilities)})
    return result
