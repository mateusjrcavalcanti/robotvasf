#include <stdio.h>
#include "robotvasf_frame.h"
#include "robotvasf_module.h"

int main(void)
{
    uint8_t frame[32];
    const uint8_t steps[] = {255, 255, 255, 224};
    robotvasf_frame_encode(frame, 1, 110, steps, sizeof steps);
    fwrite(frame, 1, sizeof frame, stdout);
    robotvasf_frame_encode(frame, 3, 254, NULL, 0);
    fwrite(frame, 1, sizeof frame, stdout);
    const uint8_t response[] = {2, ROBOTVASF_SPI_VERSION, ROBOTVASF_CAP_ENVIRONMENT, 0, 1, 2, 3, 4, 5, 6};
    robotvasf_frame_encode(frame, 3, 254, response, sizeof response);
    fwrite(frame, 1, sizeof frame, stdout);
    for (unsigned address = 0; address <= 48; ++address) {
        robotvasf_module_definition module;
        const bool valid = robotvasf_module_for_address(address, &module);
        putchar(valid ? module.type : 0);
        putchar(valid ? module.capabilities : 0);
        putchar(valid ? module.infrared_channels : 0);
    }
    return ferror(stdout) ? 1 : 0;
}
