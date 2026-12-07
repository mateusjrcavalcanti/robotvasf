#include "stepper.h"
#include "driver/gpio.h"
#include "driver/gptimer.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/semphr.h"
#include "hal/gpio_ll.h"
#include "soc/gpio_struct.h"
static portMUX_TYPE motor_lock=portMUX_INITIALIZER_UNLOCKED;
static rv_motion motion;
static SemaphoreHandle_t ready;
static void outputs(uint8_t mask) {
    static uint8_t previous=255; if(previous==mask) return; previous=mask;
    gpio_ll_set_level(&GPIO,13,mask&1); gpio_ll_set_level(&GPIO,14,(mask>>1)&1);
    gpio_ll_set_level(&GPIO,32,(mask>>2)&1); gpio_ll_set_level(&GPIO,33,(mask>>3)&1);
}
static bool tick(gptimer_handle_t timer, const gptimer_alarm_event_data_t *event, void *context) {
    (void)timer; (void)event; (void)context;
    portENTER_CRITICAL_ISR(&motor_lock);
    outputs(rv_motion_tick(&motion,(uint32_t)esp_timer_get_time()));
    portEXIT_CRITICAL_ISR(&motor_lock); return false;
}
static void initialize_timer(void *argument) {
    (void)argument;
    gptimer_handle_t timer;
    gptimer_config_t config={.clk_src=GPTIMER_CLK_SRC_DEFAULT,.direction=GPTIMER_COUNT_UP,.resolution_hz=1000000};
    ESP_ERROR_CHECK(gptimer_new_timer(&config,&timer));
    gptimer_event_callbacks_t callbacks={.on_alarm=tick};
    ESP_ERROR_CHECK(gptimer_register_event_callbacks(timer,&callbacks,NULL));
    gptimer_alarm_config_t alarm={.alarm_count=250,.reload_count=0,.flags.auto_reload_on_alarm=true};
    ESP_ERROR_CHECK(gptimer_set_alarm_action(timer,&alarm)); ESP_ERROR_CHECK(gptimer_enable(timer));
    ESP_ERROR_CHECK(gptimer_start(timer)); xSemaphoreGive(ready); vTaskDelete(NULL);
}
void robotvasf_stepper_init(void) {
    gpio_config_t config={.pin_bit_mask=(1ULL<<13)|(1ULL<<14)|(1ULL<<32)|(1ULL<<33),.mode=GPIO_MODE_OUTPUT};
    ESP_ERROR_CHECK(gpio_config(&config)); outputs(0); ready=xSemaphoreCreateBinary(); configASSERT(ready);
#ifdef CONFIG_FREERTOS_UNICORE
    const int core=0;
#else
    const int core=1;
#endif
    configASSERT(xTaskCreatePinnedToCore(initialize_timer,"motor-timer",3072,NULL,4,NULL,core)==pdPASS);
    xSemaphoreTake(ready,portMAX_DELAY); vSemaphoreDelete(ready);
}
robotvasf_stepper_reading robotvasf_stepper_read(void) {
    portENTER_CRITICAL(&motor_lock);
    robotvasf_stepper_reading r={.position=motion.position,.busy=motion.reason==1,.energized=motion.energized,.command=motion.command,.reason=motion.reason};
    portEXIT_CRITICAL(&motor_lock); return r;
}
bool robotvasf_stepper_start(uint8_t mode,int32_t value,uint32_t duration,uint16_t speed,uint16_t acceleration,uint16_t lease,uint32_t owner) {
    portENTER_CRITICAL(&motor_lock);
    bool ok=rv_motion_start(&motion,mode,value,duration,speed,acceleration,lease,owner,(uint32_t)esp_timer_get_time());
    portEXIT_CRITICAL(&motor_lock); return ok;
}
bool robotvasf_stepper_renew(uint32_t owner,uint16_t command,uint16_t lease) {
    portENTER_CRITICAL(&motor_lock); bool ok=rv_motion_renew(&motion,owner,command,lease,(uint32_t)esp_timer_get_time());
    portEXIT_CRITICAL(&motor_lock); return ok;
}
void robotvasf_stepper_stop(void) { portENTER_CRITICAL(&motor_lock); rv_motion_stop(&motion,3); outputs(0); portEXIT_CRITICAL(&motor_lock); }
