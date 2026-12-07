idf_component_register(SRCS "main.c" "communication/frame.c" "communication/spi.c" "communication/spi_state.c" "communication/replay.c"
    "modules/catalog.c" "modules/environment.c" "modules/infrared.c"
    "modules/event_filter.c" "modules/motion.c" "modules/stepper.c" "modules/servo.c"
    INCLUDE_DIRS "." "communication" "modules"
    REQUIRES driver esp_adc esp_timer esp_hw_support
    PRIV_REQUIRES hal)
