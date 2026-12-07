#include "infrared.h"
#include "driver/gpio.h"

void robotvasf_infrared_init(uint8_t channels)
{
    if (channels) gpio_set_direction(34, GPIO_MODE_INPUT);
    if (channels > 1) gpio_set_direction(35, GPIO_MODE_INPUT);
}

uint8_t robotvasf_infrared_read(uint8_t channels)
{
    int active = 1;
#ifdef CONFIG_ROBOTVASF_IR_ACTIVE_LOW
    active = 0;
#endif
    uint8_t value = channels && gpio_get_level(34) == active;
    if (channels > 1) value |= (gpio_get_level(35) == active) << 1;
    return value;
}
