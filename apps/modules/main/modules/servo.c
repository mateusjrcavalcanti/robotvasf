#include "servo.h"
#include <stdlib.h>
#include "driver/ledc.h"

static uint8_t position = 255;

void robotvasf_servo_init(void)
{
    if (CONFIG_ROBOTVASF_SERVO_MIN_US >= CONFIG_ROBOTVASF_SERVO_MAX_US) abort();
    ledc_timer_config_t timer = {
        .speed_mode = LEDC_LOW_SPEED_MODE, .duty_resolution = LEDC_TIMER_16_BIT,
        .timer_num = LEDC_TIMER_0, .freq_hz = 50, .clk_cfg = LEDC_AUTO_CLK,
    };
    ESP_ERROR_CHECK(ledc_timer_config(&timer));
    ledc_channel_config_t servo = {
        .gpio_num = 26, .speed_mode = LEDC_LOW_SPEED_MODE, .channel = LEDC_CHANNEL_0,
        .timer_sel = LEDC_TIMER_0, .duty = 0,
    };
    ESP_ERROR_CHECK(ledc_channel_config(&servo));
}

uint8_t robotvasf_servo_position(void) { return position; }

void robotvasf_servo_set_position(uint8_t angle)
{
    unsigned pulse = CONFIG_ROBOTVASF_SERVO_MIN_US +
        (CONFIG_ROBOTVASF_SERVO_MAX_US - CONFIG_ROBOTVASF_SERVO_MIN_US) * angle / 180;
    ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, pulse * 65535 / 20000);
    ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0);
    position = angle;
}
