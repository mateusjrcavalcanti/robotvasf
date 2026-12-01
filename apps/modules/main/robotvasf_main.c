#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "driver/gpio.h"
#include "driver/ledc.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_rom_sys.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "nvs_flash.h"
#include "nvs.h"
#include "robotvasf_frame.h"
#include "robotvasf_module.h"
#include "esp_mac.h"
#include "esp_log.h"

/* Mode 0, 32-byte transactions, 20 ms inter-transaction gap.
 * The local buffer /OE must have an external pull-up for reset isolation. */
static const int coils[] = {13, 14, 32, 33};
static const uint8_t phases[] = {1, 3, 2, 6, 4, 12, 8, 9};
static QueueHandle_t requests;
static portMUX_TYPE bus_lock = portMUX_INITIALIZER_UNLOCKED;
static portMUX_TYPE motor_lock = portMUX_INITIALIZER_UNLOCKED;
static uint8_t rx[32], tx[32];
static volatile unsigned bit_count;
static volatile bool tx_ready;
static volatile int64_t last_edge;
static uint8_t address, uid[6], servo_position = 255;
static robotvasf_module_definition module;
static bool stepper_energized;
static portMUX_TYPE sensor_lock = portMUX_INITIALIZER_UNLOCKED;
static bool has(uint8_t capability) { return (module.capabilities & capability) != 0; }
static int32_t position, remaining;
static uint8_t phase;
static int64_t last_command;
static float temperature = NAN, humidity = NAN;
static int64_t sample_time;

static void IRAM_ATTR clock_edge(void *argument)
{
    int64_t now = esp_timer_get_time();
    portENTER_CRITICAL_ISR(&bus_lock);
    if (now - last_edge > 10000) {
        bit_count = 0;
        memset(rx, 0, sizeof rx);
    }
    last_edge = now;
    if (gpio_get_level(18)) {
        unsigned byte = bit_count / 8, shift = 7 - bit_count % 8;
        rx[byte] |= gpio_get_level(23) << shift;
        if (++bit_count == 256) {
            BaseType_t wake = pdFALSE;
            xQueueSendFromISR(requests, rx, &wake);
            bit_count = 0;
            memset(rx, 0, sizeof rx);
            tx_ready = false;
            gpio_set_level(CONFIG_ROBOTVASF_MISO_OE, 1);
        }
    } else if (tx_ready) {
        gpio_set_level(19, (tx[bit_count / 8] >> (7 - bit_count % 8)) & 1);
    }
    portEXIT_CRITICAL_ISR(&bus_lock);
}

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

static void sensor_task(void *argument)
{
    for (;;) {
        sample_dht();
        vTaskDelay(pdMS_TO_TICKS(2100));
    }
}

static void motor_task(void *argument)
{
    for (;;) {
        portENTER_CRITICAL(&bus_lock);
        if (tx_ready && esp_timer_get_time() - last_edge > 100000) {
            tx_ready = false;
            gpio_set_level(CONFIG_ROBOTVASF_MISO_OE, 1);
        }
        portEXIT_CRITICAL(&bus_lock);
        portENTER_CRITICAL(&motor_lock);
        if (esp_timer_get_time() - last_command > 2000000) remaining = 0;
        if (has(ROBOTVASF_CAP_STEPPER) && remaining) {
            int direction = remaining > 0 ? 1 : -1;
            remaining -= direction;
            position += direction;
            phase = (phase + direction + 8) % 8;
            stepper_energized = true;
            for (int i = 0; i < 4; ++i) gpio_set_level(coils[i], (phases[phase] >> i) & 1);
        } else if (has(ROBOTVASF_CAP_STEPPER)) {
            stepper_energized = false;
            for (int i = 0; i < 4; ++i) gpio_set_level(coils[i], 0);
        }
        portEXIT_CRITICAL(&motor_lock);
        vTaskDelay(pdMS_TO_TICKS(4));
    }
}

static void write_float(uint8_t *out, float value)
{
    uint32_t bits;
    memcpy(&bits, &value, 4);
    for (int i = 0; i < 4; ++i) out[i] = bits >> (24 - i * 8);
}

void app_main(void)
{
    ESP_ERROR_CHECK(nvs_flash_init());
    nvs_handle_t storage;
    ESP_ERROR_CHECK(nvs_open("robotvasf", NVS_READWRITE, &storage));
    address = CONFIG_ROBOTVASF_ADDRESS;
    if (nvs_get_u8(storage, "address", &address) == ESP_ERR_NVS_NOT_FOUND) {
        ESP_ERROR_CHECK(nvs_set_u8(storage, "address", address));
        ESP_ERROR_CHECK(nvs_commit(storage));
    }
    nvs_close(storage);
    uint8_t expected_type = 1;
#if CONFIG_ROBOTVASF_MODULE_AMBIENTAL
    expected_type = 2;
#elif CONFIG_ROBOTVASF_MODULE_INFRARED
    expected_type = 3;
#elif CONFIG_ROBOTVASF_MODULE_STEPPER
    expected_type = 4;
#elif CONFIG_ROBOTVASF_MODULE_SERVO
    expected_type = 5;
#endif
    if (!robotvasf_module_for_address(address, &module) || module.type != expected_type) {
        ESP_LOGE("SER", "Endereço NVS 0x%02x incompatível com tipo %u; prepare o módulo individualmente", address, expected_type);
        abort();
    }
    ESP_ERROR_CHECK(esp_read_mac(uid, ESP_MAC_WIFI_STA));
    ESP_LOGI("SER", "Tipo %u endereço 0x%02x protocolo %u UID %02x%02x%02x%02x%02x%02x",
             module.type, address, ROBOTVASF_SPI_VERSION, uid[0], uid[1], uid[2], uid[3], uid[4], uid[5]);
    gpio_set_direction(CONFIG_ROBOTVASF_MISO_OE, GPIO_MODE_OUTPUT);
    gpio_set_level(CONFIG_ROBOTVASF_MISO_OE, 1);
    gpio_set_direction(19, GPIO_MODE_OUTPUT);
    gpio_set_direction(23, GPIO_MODE_INPUT);
    gpio_set_direction(18, GPIO_MODE_INPUT);
    if (has(ROBOTVASF_CAP_INFRARED)) gpio_set_direction(34, GPIO_MODE_INPUT);
    if (module.infrared_channels > 1) gpio_set_direction(35, GPIO_MODE_INPUT);
    if (has(ROBOTVASF_CAP_STEPPER)) for (int i = 0; i < 4; ++i) gpio_set_direction(coils[i], GPIO_MODE_OUTPUT);
    if (has(ROBOTVASF_CAP_SERVO)) {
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
    adc_oneshot_unit_handle_t adc = NULL;
    if (has(ROBOTVASF_CAP_ENVIRONMENT)) {
    if (CONFIG_ROBOTVASF_LDR_MIN >= CONFIG_ROBOTVASF_LDR_MAX) abort();
    adc_oneshot_unit_init_cfg_t adc_init = {.unit_id = ADC_UNIT_1};
    ESP_ERROR_CHECK(adc_oneshot_new_unit(&adc_init, &adc));
    adc_oneshot_chan_cfg_t adc_channel = {.atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_12};
    ESP_ERROR_CHECK(adc_oneshot_config_channel(adc, ADC_CHANNEL_0, &adc_channel));
    }
    requests = xQueueCreate(4, 32);
    gpio_set_intr_type(18, GPIO_INTR_ANYEDGE);
    ESP_ERROR_CHECK(gpio_install_isr_service(0));
    ESP_ERROR_CHECK(gpio_isr_handler_add(18, clock_edge, NULL));
    if (has(ROBOTVASF_CAP_ENVIRONMENT)) xTaskCreate(sensor_task, "ser-dht22", 2048, NULL, 3, NULL);
    xTaskCreate(motor_task, "ser-stepper", 2048, NULL, 4, NULL);
    uint8_t request[32];
    while (xQueueReceive(requests, request, portMAX_DELAY)) {
        if (!robotvasf_frame_valid(request) || request[0] != address) continue;
        portENTER_CRITICAL(&motor_lock);
        last_command = esp_timer_get_time();
        portEXIT_CRITICAL(&motor_lock);
        uint8_t data[28] = {0}, length = 1;
        uint8_t function = request[1];
        if (function == 254 && request[2] == 0) {
            length = 10;
            data[0] = module.type;
            data[1] = ROBOTVASF_SPI_VERSION;
            data[2] = module.capabilities;
            data[3] = module.infrared_channels;
            memcpy(data + 4, uid, 6);
        } else if (function == 100 && request[2] == 0) {
            length = 22;
            float t = NAN, h = NAN, light = NAN;
            int64_t age = 65535;
            bool fresh = false, light_valid = false;
            if (has(ROBOTVASF_CAP_ENVIRONMENT)) {
                portENTER_CRITICAL(&sensor_lock);
                age = sample_time ? (esp_timer_get_time() - sample_time) / 1000000 : 65535;
                fresh = sample_time && age < 6;
                t = fresh ? temperature : NAN;
                h = fresh ? humidity : NAN;
                portEXIT_CRITICAL(&sensor_lock);
                int raw = 0;
                light_valid = adc_oneshot_read(adc, ADC_CHANNEL_0, &raw) == ESP_OK;
                if (light_valid) {
                    light = (raw - CONFIG_ROBOTVASF_LDR_MIN) * 100.0f / (CONFIG_ROBOTVASF_LDR_MAX - CONFIG_ROBOTVASF_LDR_MIN);
                    light = fmaxf(0, fminf(100, light));
                }
            }
            write_float(data, t);
            write_float(data + 4, h);
            write_float(data + 8, light);
            int active = 1;
#ifdef CONFIG_ROBOTVASF_IR_ACTIVE_LOW
            active = 0;
#endif
            if (has(ROBOTVASF_CAP_INFRARED)) data[12] = gpio_get_level(34) == active;
            if (module.infrared_channels > 1) data[12] |= (gpio_get_level(35) == active) << 1;
            portENTER_CRITICAL(&motor_lock);
            uint32_t pos = (uint32_t)position;
            for (int i = 0; i < 4; ++i) data[13 + i] = pos >> (24 - i * 8);
            data[17] = (remaining != 0 || stepper_energized) | (stepper_energized << 1);
            portEXIT_CRITICAL(&motor_lock);
            data[18] = servo_position;
            unsigned sample_age = age > 65535 ? 65535 : (unsigned)age;
            data[19] = sample_age >> 8;
            data[20] = sample_age & 255;
            data[21] = fresh | (light_valid << 1);
        } else if (function == 110 && has(ROBOTVASF_CAP_STEPPER) && request[2] == 4) {
            int32_t steps = (int32_t)((uint32_t)request[3] << 24 | (uint32_t)request[4] << 16 |
                                     (uint32_t)request[5] << 8 | request[6]);
            portENTER_CRITICAL(&motor_lock);
            if (remaining || steps < -100000 || steps > 100000 ||
                (int64_t)position + steps > INT32_MAX || (int64_t)position + steps < INT32_MIN) data[0] = 1;
            else remaining = steps;
            portEXIT_CRITICAL(&motor_lock);
        } else if (function == 111 && request[2] == 0 && has(ROBOTVASF_CAP_STEPPER)) {
            portENTER_CRITICAL(&motor_lock);
            remaining = 0;
            stepper_energized = false;
            for (int i = 0; i < 4; ++i) gpio_set_level(coils[i], 0);
            portEXIT_CRITICAL(&motor_lock);
        } else if (function == 112 && has(ROBOTVASF_CAP_SERVO) && request[2] == 1 && request[3] <= 180) {
            unsigned pulse = CONFIG_ROBOTVASF_SERVO_MIN_US +
                (CONFIG_ROBOTVASF_SERVO_MAX_US - CONFIG_ROBOTVASF_SERVO_MIN_US) * request[3] / 180;
            ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, pulse * 65535 / 20000);
            ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0);
            servo_position = request[3];
        } else {
            data[0] = 2;
        }
        portENTER_CRITICAL(&bus_lock);
        robotvasf_frame_encode(tx, address, function, data, length);
        gpio_set_level(19, tx[0] >> 7);
        tx_ready = true;
        gpio_set_level(CONFIG_ROBOTVASF_MISO_OE, 0);
        portEXIT_CRITICAL(&bus_lock);
    }
}
