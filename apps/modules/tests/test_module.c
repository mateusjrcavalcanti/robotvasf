#include <assert.h>
#include "../main/robotvasf_module.h"

int main(void)
{
    robotvasf_module_definition module;
    assert(robotvasf_module_for_address(1, &module) && module.type == 1 && module.capabilities == 15 && module.infrared_channels == 2);
    assert(robotvasf_module_for_address(6, &module) && module.type == 2 && module.capabilities == 1);
    assert(robotvasf_module_for_address(8, &module) && module.type == 3 && module.infrared_channels == 1);
    assert(robotvasf_module_for_address(31, &module) && module.type == 4 && module.capabilities == 4);
    assert(robotvasf_module_for_address(47, &module) && module.type == 5 && module.capabilities == 8);
    assert(!robotvasf_module_for_address(0, &module));
    assert(!robotvasf_module_for_address(7, &module));
    assert(!robotvasf_module_for_address(12, &module));
    assert(!robotvasf_module_for_address(48, &module));
    assert(ROBOTVASF_SPI_VERSION == 2);
    return 0;
}
