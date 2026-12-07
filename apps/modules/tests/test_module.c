#include <assert.h>
#include "../main/modules/catalog.h"

int main(void)
{
    robotvasf_module_definition module;
    assert(!robotvasf_module_for_address(1, &module));
    assert(robotvasf_module_for_address(6, &module) && module.type == 2 && module.capabilities == 1);
    assert(robotvasf_module_for_address(8, &module) && module.type == 3 && module.infrared_channels == 1);
    assert(robotvasf_module_for_address(31, &module) && module.type == 4 && module.capabilities == 4);
    assert(robotvasf_module_for_address(47, &module) && module.type == 5 && module.capabilities == 8);
    assert(!robotvasf_module_for_address(0, &module));
    assert(!robotvasf_module_for_address(7, &module));
    assert(!robotvasf_module_for_address(12, &module));
    assert(!robotvasf_module_for_address(48, &module));
    assert(ROBOTVASF_SPI_VERSION == 4);
    robotvasf_module_instance instances[ROBOTVASF_MAX_LOGICAL_MODULES];
    assert(robotvasf_module_layout_parse("ambiental:3", instances, 4) == 1);
    assert(instances[0].address == 3 && instances[0].definition.type == 2);
    assert(robotvasf_module_layout_parse("ambiental:3,infravermelho:8,motor_de_passo:16,servomotor:32", instances, 4) == 4);
    assert(instances[0].definition.type == 2 && instances[3].definition.type == 5);
    assert(robotvasf_module_layout_parse("ambiental:3,infravermelho:8,infravermelho:9,motor_de_passo:16,servomotor:32", instances, 5) == 5);
    assert(instances[1].resource_index == 0 && instances[2].resource_index == 1);
    assert(robotvasf_module_layout_parse("ambiental:3,ambiental:4", instances, 5) == 0);
    assert(robotvasf_module_layout_parse("padrao:1", instances, 4) == 0);
    assert(robotvasf_module_layout_parse("infravermelho:8,infravermelho:9,infravermelho:10", instances, 5) == 0);
    assert(robotvasf_module_layout_parse("servo:32", instances, 4) == 0);
    return 0;
}
