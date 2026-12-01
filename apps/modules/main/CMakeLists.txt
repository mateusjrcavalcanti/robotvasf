idf_component_register(SRCS "robotvasf_main.c" "robotvasf_frame.c" "robotvasf_module.c"
    INCLUDE_DIRS "." REQUIRES driver esp_adc esp_timer nvs_flash esp_hw_support)
