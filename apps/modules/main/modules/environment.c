#include "environment.h"
#include <math.h>
#include <stdlib.h>
#include "driver/gpio.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_rom_sys.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

static adc_oneshot_unit_handle_t adc;
static portMUX_TYPE sensor_lock = portMUX_INITIALIZER_UNLOCKED;
static float temperature = NAN, humidity = NAN;
static int64_t sample_time, light_time;
static float light = NAN;
static uint16_t light_raw;
static bool light_ok;

static bool wait_level(int level, int timeout_us)
{
    int elapsed = 0;
    while (gpio_get_level(25) != level) {
        if (++elapsed > timeout_us) return false;
        esp_rom_delay_us(1);
    }
    return true;
}

static void sample_dht(void)
{
    uint8_t bytes[5] = {0};
    gpio_set_direction(25, GPIO_MODE_OUTPUT_OD);
    gpio_set_level(25, 0);
    esp_rom_delay_us(1200);
    gpio_set_level(25, 1);
    gpio_set_direction(25, GPIO_MODE_INPUT);
    if (!wait_level(0, 100) || !wait_level(1, 100) || !wait_level(0, 100)) return;
    for (int bit = 0; bit < 40; ++bit) {
        if (!wait_level(1, 100)) return;
        int64_t start = esp_timer_get_time();
        if (!wait_level(0, 100)) return;
        bytes[bit / 8] = (bytes[bit / 8] << 1) | (esp_timer_get_time() - start > 45);
    }
    if ((uint8_t)(bytes[0] + bytes[1] + bytes[2] + bytes[3]) != bytes[4]) return;
    portENTER_CRITICAL(&sensor_lock);
    humidity = ((bytes[0] << 8) | bytes[1]) / 10.0f;
    temperature = (((bytes[2] & 0x7f) << 8) | bytes[3]) / 10.0f;
    if (bytes[2] & 0x80) temperature = -temperature;
    sample_time = esp_timer_get_time();
    portEXIT_CRITICAL(&sensor_lock);
}

static void sample_light(void)
{
    int sum = 0, raw = 0;
    bool valid = true;
    for (int i = 0; i < 4; ++i) {
        if (adc_oneshot_read(adc, ADC_CHANNEL_0, &raw) != ESP_OK) { valid = false; break; }
        sum += raw;
    }
    raw = sum / 4;
    float value = (raw - CONFIG_ROBOTVASF_LDR_MIN) * 100.0f /
        (CONFIG_ROBOTVASF_LDR_MAX - CONFIG_ROBOTVASF_LDR_MIN);
    portENTER_CRITICAL(&sensor_lock);
    light_raw = raw; light = valid ? fmaxf(0, fminf(100, value)) : NAN;
    light_ok = valid; light_time = esp_timer_get_time();
    portEXIT_CRITICAL(&sensor_lock);
}

static void sensor_task(void *argument)
{
    int64_t next_dht = 0;
    for (;;) {
        sample_light();
        int64_t now = esp_timer_get_time();
        if (now >= next_dht) {
            sample_dht();
            next_dht = esp_timer_get_time() + 2100000;
        }
        TickType_t ticks = pdMS_TO_TICKS(20);
        vTaskDelay(ticks ? ticks : 1);
    }
}

void robotvasf_environment_init(void)
{
    if (CONFIG_ROBOTVASF_LDR_MIN >= CONFIG_ROBOTVASF_LDR_MAX) abort();
    adc_oneshot_unit_init_cfg_t init = {.unit_id = ADC_UNIT_1};
    ESP_ERROR_CHECK(adc_oneshot_new_unit(&init, &adc));
    adc_oneshot_chan_cfg_t channel = {.atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_12};
    ESP_ERROR_CHECK(adc_oneshot_config_channel(adc, ADC_CHANNEL_0, &channel));
#ifdef CONFIG_FREERTOS_UNICORE
    const BaseType_t sensor_core = 0;
#else
    const BaseType_t sensor_core = 1;
#endif
    xTaskCreatePinnedToCore(sensor_task, "ser-environment", 2048, NULL, 3, NULL, sensor_core);
}

robotvasf_environment_reading robotvasf_environment_read(void)
{
    robotvasf_environment_reading reading = {.temperature = NAN, .humidity = NAN,
        .light = NAN, .sample_age = 65535};
    portENTER_CRITICAL(&sensor_lock);
    int64_t age = sample_time ? (esp_timer_get_time() - sample_time) / 1000000 : 65535;
    reading.dht_valid = sample_time && age < 6;
    reading.temperature = reading.dht_valid ? temperature : NAN;
    reading.humidity = reading.dht_valid ? humidity : NAN;
    reading.light_valid = light_ok && esp_timer_get_time() - light_time < 200000;
    reading.light = reading.light_valid ? light : NAN;
    reading.light_raw = light_raw;
    portEXIT_CRITICAL(&sensor_lock);
    reading.sample_age = age > 65535 ? 65535 : (uint16_t)age;
    return reading;
}
