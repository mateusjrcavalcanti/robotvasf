#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "esp_log.h"
#include "esp_mac.h"
#include "environment.h"
#include "frame.h"
#include "replay.h"
#include "infrared.h"
#include "catalog.h"
#include "servo.h"
#include "spi.h"
#include "stepper.h"
#include "event_filter.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"
_Static_assert(ROBOTVASF_SPI_VERSION == ROBOTVASF_WIRE_VERSION, "Versões SPI divergentes");

static void write_float(uint8_t *out, float value)
{
    uint32_t bits;
    memcpy(&bits, &value, 4);
    for (int i = 0; i < 4; ++i) out[i] = bits >> (24 - i * 8);
}

static uint8_t snapshot(const robotvasf_module_instance *instance, uint8_t *data) {
    uint8_t capabilities=instance->definition.capabilities, length=1;
        if (capabilities & ROBOTVASF_CAP_AMBIENTAL) {
            robotvasf_environment_reading environment = robotvasf_environment_read();
            length = 17;
            write_float(data, environment.temperature);
            write_float(data + 4, environment.humidity);
            write_float(data + 8, environment.light);
            data[12] = environment.sample_age >> 8; data[13] = environment.sample_age;
            data[14] = environment.dht_valid | (environment.light_valid << 1);
            data[15] = environment.light_raw >> 8; data[16] = environment.light_raw;
        } else if (capabilities & ROBOTVASF_CAP_INFRAVERMELHO) {
            length = 1;
            data[0] = (robotvasf_infrared_read(instance->resource_index + 1) >> instance->resource_index) & 1;
        } else if (capabilities & ROBOTVASF_CAP_MOTOR_DE_PASSO) {
            length = 8;
            robotvasf_stepper_reading stepper = robotvasf_stepper_read();
            uint32_t position = (uint32_t)stepper.position;
            for (int i = 0; i < 4; ++i) data[i] = position >> (24 - i * 8);
            data[4] = stepper.busy | (stepper.energized << 1);
            data[5]=stepper.command>>8; data[6]=stepper.command; data[7]=stepper.reason;
        } else if (capabilities & ROBOTVASF_CAP_SERVOMOTOR) data[0] = robotvasf_servo_position();

    return length;
}
static uint32_t read32(const uint8_t *p) { return (uint32_t)p[0]<<24 | (uint32_t)p[1]<<16 | (uint32_t)p[2]<<8 | p[3]; }
static uint16_t read16(const uint8_t *p) { return (uint16_t)p[0]<<8 | p[1]; }
static float read_float(const uint8_t *p) { uint32_t bits=read32(p); float v; memcpy(&v,&bits,4); return v; }
static rv_events events[ROBOTVASF_MAX_LOGICAL_MODULES];
static robotvasf_module_instance instances[ROBOTVASF_MAX_LOGICAL_MODULES];
static size_t module_count;
static SemaphoreHandle_t event_lock;
static float sensor_value(const uint8_t *data, uint8_t sensor) {
    if(sensor<3) return read_float(data+sensor*4);
    if(sensor==3) return data[0]&1;
    if(sensor==4) return data[4]&1;
    if(sensor==5) return data[0];
    return NAN;
}
static void collect_events(void *argument) {
    (void)argument;
    for(;;) {
        uint32_t now=esp_timer_get_time()/1000;
        for(size_t i=0;i<module_count;i++) {
            uint8_t data[17]={0}; uint8_t length=snapshot(&instances[i],data);
            xSemaphoreTake(event_lock,portMAX_DELAY);
            for(uint8_t j=0;j<RV_SUBSCRIPTIONS;j++) {
                rv_filter *f=&events[i].filters[j];
                if(!f->active) continue;
                float value=sensor_value(data,f->rule.sensor);
                if(f->rule.sensor<2 && !(data[14]&1)) value=NAN;
                if(f->rule.sensor==2 && !(data[14]&2)) value=NAN;
                if(rv_sample(f,value,now)) rv_enqueue(&events[i],j+1,data,length,now);
            }
            xSemaphoreGive(event_lock);
        }
        vTaskDelay(1);
    }
}

static void respond(const robotvasf_spi_request *packet, const robotvasf_module_instance *instance,
                    const uint8_t uid[6], robotvasf_replay *cache, rv_events *state)
{
    const uint8_t *request = packet->frame;
    const uint8_t *payload = request + ROBOTVASF_FRAME_HEADER;
    uint8_t data[28] = {0}, length = 1, reply[ROBOTVASF_FRAME_SIZE];
    uint8_t function = request[4], payload_length = request[11];
    int replay = robotvasf_replay_lookup(cache, request, packet->length);
    if (replay == 1) { robotvasf_spi_reply(packet, cache->reply, cache->reply_length); return; }
    if (replay == -1) { data[0] = 3; goto reply; }
    const robotvasf_module_definition *module = &instance->definition;
    uint8_t capabilities = module->capabilities;
    if (function == 254 && payload_length == 0) {
        length = 14;
        data[0] = module->type;
        data[1] = ROBOTVASF_SPI_VERSION;
        data[2] = capabilities;
        data[3] = module->infrared_channels;
        memcpy(data + 4, uid, 6);
        for(int i=0;i<4;i++) data[10+i]=state->boot>>(24-i*8);
    } else if (function == 100 && payload_length == 0) {
        length=snapshot(instance,data);
    } else if (function == 120 && payload_length == 19) {
        rv_rule rule={.sensor=payload[1],.compare=payload[2],.edge=payload[3],.flags=payload[4],
            .threshold=read_float(payload+5),.hysteresis=read_float(payload+9),
            .stable_ms=read16(payload+13),.interval_ms=read32(payload+15)};
        bool sensor_ok=(rule.sensor<3 && (capabilities&ROBOTVASF_CAP_AMBIENTAL)) ||
            (rule.sensor==3 && (capabilities&ROBOTVASF_CAP_INFRAVERMELHO)) ||
            (rule.sensor==4 && (capabilities&ROBOTVASF_CAP_MOTOR_DE_PASSO)) ||
            (rule.sensor==5 && (capabilities&ROBOTVASF_CAP_SERVOMOTOR));
        xSemaphoreTake(event_lock,portMAX_DELAY);
        if(!sensor_ok || !rv_configure(state,payload[0], &rule)) data[0]=2;
        xSemaphoreGive(event_lock);
    } else if (function == 122 && payload_length == 1) {
        xSemaphoreTake(event_lock,portMAX_DELAY);
        if(!rv_configure(state,payload[0],NULL)) data[0]=2;
        xSemaphoreGive(event_lock);
    } else if (function == 121 && payload_length == 2) {
        xSemaphoreTake(event_lock,portMAX_DELAY); length=rv_fetch(state,read16(payload),data); xSemaphoreGive(event_lock);
    } else if (function == 113 && (capabilities & ROBOTVASF_CAP_MOTOR_DE_PASSO) && payload_length == 19) {
        bool ok=robotvasf_stepper_start(payload[0],(int32_t)read32(payload+1),read32(payload+5),read16(payload+9),
            read16(payload+11),read16(payload+13),read32(payload+15));
        length=3; data[0]=ok?0:1;
        robotvasf_stepper_reading r=robotvasf_stepper_read(); data[1]=r.command>>8; data[2]=r.command;
    } else if (function == 114 && (capabilities & ROBOTVASF_CAP_MOTOR_DE_PASSO) && payload_length == 8) {
        if(!robotvasf_stepper_renew(read32(payload),read16(payload+4),read16(payload+6))) data[0]=1;
    } else if (function == 111 && payload_length == 0 && (capabilities & ROBOTVASF_CAP_MOTOR_DE_PASSO)) {
        robotvasf_stepper_stop();
    } else if (function == 112 && (capabilities & ROBOTVASF_CAP_SERVOMOTOR) && payload_length == 1 && payload[0] <= 180) {
        robotvasf_servo_set_position(payload[0]);
    } else {
        data[0] = 2;
    }
reply:;
    uint32_t session = (uint32_t)request[7] << 24 | (uint32_t)request[8] << 16 | (uint32_t)request[9] << 8 | request[10];
    uint16_t sequence = (uint16_t)request[5] << 8 | request[6];
    uint8_t reply_length = robotvasf_frame_encode(reply, request[3], function, session, sequence, data, length, true);
    if (replay != -1) robotvasf_replay_store(cache, request, packet->length, reply, reply_length);
    robotvasf_spi_reply(packet, reply, reply_length);
}

void app_main(void)
{
    uint8_t uid[6];
    size_t count = robotvasf_module_layout_parse(CONFIG_ROBOTVASF_MODULE_LAYOUT, instances,
                                                 ROBOTVASF_MAX_LOGICAL_MODULES);
    module_count=count;
    event_lock=xSemaphoreCreateMutex(); configASSERT(event_lock);
    for(size_t i=0;i<count;i++) events[i].boot=esp_random();
    if (!count) {
        ESP_LOGE("SER", "Configuração de módulos inválida: %s", CONFIG_ROBOTVASF_MODULE_LAYOUT);
        abort();
    }
    ESP_ERROR_CHECK(esp_read_mac(uid, ESP_MAC_WIFI_STA));
    uint8_t capabilities = 0, infrared_channels = 0, infrared_modules = 0;
    for (size_t index = 0; index < count; ++index) {
        robotvasf_module_instance *instance = &instances[index];
        capabilities |= instance->definition.capabilities;
        if (instance->definition.type == ROBOTVASF_INFRARED_TYPE_ID) ++infrared_modules;
        if (instance->definition.infrared_channels > infrared_channels)
            infrared_channels = instance->definition.infrared_channels;
        ESP_LOGI("SER", "Tipo %u endereço 0x%02x protocolo %u UID %02x%02x%02x%02x%02x%02x",
                 instance->definition.type, instance->address, ROBOTVASF_SPI_VERSION,
                 uid[0], uid[1], uid[2], uid[3], uid[4], uid[5]);
    }
    if (infrared_modules > infrared_channels) infrared_channels = infrared_modules;
    if (capabilities & ROBOTVASF_CAP_AMBIENTAL) robotvasf_environment_init();
    if (capabilities & ROBOTVASF_CAP_INFRAVERMELHO) robotvasf_infrared_init(infrared_channels);
    if (capabilities & ROBOTVASF_CAP_MOTOR_DE_PASSO) robotvasf_stepper_init();
    if (capabilities & ROBOTVASF_CAP_SERVOMOTOR) robotvasf_servo_init();
    uint8_t addresses[ROBOTVASF_MAX_LOGICAL_MODULES];
    for (size_t i = 0; i < count; ++i) addresses[i] = instances[i].address;
    robotvasf_spi_init(addresses, count);
#ifdef CONFIG_FREERTOS_UNICORE
    const int event_core=0;
#else
    const int event_core=1;
#endif
    configASSERT(xTaskCreatePinnedToCore(collect_events,"module-events",4096,NULL,3,NULL,event_core)==pdPASS);
    ESP_LOGI("SER", "SPI pronto, aguardando requisições");
    robotvasf_spi_request request;
    robotvasf_replay replies[ROBOTVASF_MAX_LOGICAL_MODULES] = {0};
    vTaskPrioritySet(NULL, 6);
    while (robotvasf_spi_receive(&request)) {
        if (!robotvasf_frame_valid(request.frame, request.length, false) || !robotvasf_spi_request_current(&request)) continue;
        for (size_t index = 0; index < count; ++index) {
            robotvasf_module_instance *instance = &instances[index];
            if (request.frame[3] != instance->address) continue;
            respond(&request, instance, uid, &replies[index], &events[index]);
            break;
        }
    }
}
