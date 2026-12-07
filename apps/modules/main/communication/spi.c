#include "spi.h"
#include "driver/gpio.h"
#include "esp_timer.h"
#include "esp_intr_alloc.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "hal/gpio_ll.h"

enum { MISO_GPIO = GPIO_NUM_19, MOSI_GPIO = GPIO_NUM_23, CLOCK_GPIO = GPIO_NUM_18 };
static QueueHandle_t requests;
static portMUX_TYPE bus_lock = portMUX_INITIALIZER_UNLOCKED;
static robotvasf_spi_state state;
static bool output_enabled, output_level;

static void IRAM_ATTR output(void)
{
    if (state.output_enabled) {
        if (!output_enabled || output_level != state.output_level) {
            gpio_ll_set_level(&GPIO, MISO_GPIO, state.output_level);
            output_level = state.output_level;
        }
        if (!output_enabled) gpio_ll_output_enable(&GPIO, MISO_GPIO);
    } else if (output_enabled) gpio_ll_output_disable(&GPIO, MISO_GPIO);
    output_enabled = state.output_enabled;
}

static void IRAM_ATTR clock_edge(void *argument)
{
    robotvasf_spi_request request;
    BaseType_t wake = pdFALSE;
    bool rising = gpio_ll_get_level(&GPIO, CLOCK_GPIO);
    portENTER_CRITICAL_ISR(&bus_lock);
    int64_t now = rising ? esp_timer_get_time() : state.last_rise_us;
    bool received = robotvasf_spi_clock(&state, rising,
                                       gpio_ll_get_level(&GPIO, MOSI_GPIO), now, &request);
    output();
    if (received) xQueueSendFromISR(requests, &request, &wake);
    portEXIT_CRITICAL_ISR(&bus_lock);
    if (wake) portYIELD_FROM_ISR();
}

static void spi_task(void *argument)
{
    for (;;) {
        int64_t now = esp_timer_get_time();
        if (state.output_enabled && now > state.reply_until_us) {
            portENTER_CRITICAL(&bus_lock);
            robotvasf_spi_expire(&state, now);
            output();
            portEXIT_CRITICAL(&bus_lock);
        }
        vTaskDelay(1);
    }
}

void robotvasf_spi_init(const uint8_t *addresses, size_t count)
{
    robotvasf_spi_addresses(&state, addresses, count);
    gpio_config_t miso = {.pin_bit_mask = 1ULL << MISO_GPIO, .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE, .pull_down_en = GPIO_PULLDOWN_DISABLE};
    ESP_ERROR_CHECK(gpio_config(&miso));
    gpio_ll_matrix_out_default(&GPIO, MISO_GPIO);
    gpio_ll_set_output_enable_ctrl(&GPIO, MISO_GPIO, false, false);
    gpio_set_direction(MOSI_GPIO, GPIO_MODE_INPUT);
    gpio_set_direction(CLOCK_GPIO, GPIO_MODE_INPUT);
    requests = xQueueCreate(4, sizeof(robotvasf_spi_request));
    ESP_ERROR_CHECK(requests ? ESP_OK : ESP_ERR_NO_MEM);
    gpio_set_intr_type(CLOCK_GPIO, GPIO_INTR_ANYEDGE);
    ESP_ERROR_CHECK(gpio_install_isr_service(ESP_INTR_FLAG_IRAM | ESP_INTR_FLAG_LEVEL3));
    ESP_ERROR_CHECK(gpio_isr_handler_add(CLOCK_GPIO, clock_edge, NULL));
    #ifdef CONFIG_FREERTOS_UNICORE
    const BaseType_t watchdog_core = 0;
#else
    const BaseType_t watchdog_core = 1;
#endif
    ESP_ERROR_CHECK(xTaskCreatePinnedToCore(spi_task, "ser-spi", 2048, NULL, 4, NULL, watchdog_core) == pdPASS ? ESP_OK : ESP_ERR_NO_MEM);
}

bool robotvasf_spi_receive(robotvasf_spi_request *request)
{
    return xQueueReceive(requests, request, portMAX_DELAY) == pdTRUE;
}

bool robotvasf_spi_request_current(const robotvasf_spi_request *request)
{
    portENTER_CRITICAL(&bus_lock);
    bool valid = robotvasf_spi_current(&state, request, esp_timer_get_time());
    portEXIT_CRITICAL(&bus_lock);
    return valid;
}

bool robotvasf_spi_reply(const robotvasf_spi_request *request, const uint8_t *frame, uint8_t length)
{
    portENTER_CRITICAL(&bus_lock);
    bool accepted = robotvasf_spi_prepare(&state, request, frame, length, esp_timer_get_time());
    output();
    portEXIT_CRITICAL(&bus_lock);
    return accepted;
}
