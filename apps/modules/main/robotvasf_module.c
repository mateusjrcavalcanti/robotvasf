#include "robotvasf_module.h"

bool robotvasf_module_for_address(uint8_t address, robotvasf_module_definition *out)
{
    static const robotvasf_module_definition definitions[] = {
        {1, 1, 2, 15, 2},
        {2, 3, 6, ROBOTVASF_CAP_ENVIRONMENT, 0},
        {3, 8, 11, ROBOTVASF_CAP_INFRARED, 1},
        {4, 16, 31, ROBOTVASF_CAP_STEPPER, 0},
        {5, 32, 47, ROBOTVASF_CAP_SERVO, 0},
    };
    for (unsigned i = 0; i < sizeof definitions / sizeof definitions[0]; ++i) {
        if (address >= definitions[i].first && address <= definitions[i].last) {
            *out = definitions[i];
            return true;
        }
    }
    return false;
}
