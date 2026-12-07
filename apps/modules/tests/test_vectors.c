#include <stdio.h>
#include "frame.h"
#include "catalog.h"
static void emit(uint8_t address, uint8_t function, const void *data, uint8_t size, bool response)
{
    uint8_t frame[ROBOTVASF_FRAME_SIZE];
    size_t length = robotvasf_frame_encode(frame, address, function, 0, 1, data, size, response);
    putchar(length); fwrite(frame, 1, length, stdout);
}
int main(void)
{
    const uint8_t steps[] = {255, 255, 255, 224};
    emit(16, 110, steps, sizeof steps, false);
    emit(3, 254, NULL, 0, false);
    const uint8_t response[] = {2, ROBOTVASF_SPI_VERSION, ROBOTVASF_CAP_AMBIENTAL, 0, 1, 2, 3, 4, 5, 6};
    emit(3, 254, response, sizeof response, true);
    for (unsigned address = 0; address <= 48; ++address) {
        robotvasf_module_definition module;
        const bool valid = robotvasf_module_for_address(address, &module);
        putchar(valid ? module.type : 0); putchar(valid ? module.capabilities : 0); putchar(valid ? module.infrared_channels : 0);
    }
    return ferror(stdout) ? 1 : 0;
}
