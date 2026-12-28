idf_component_register(SRCS "sink.c" "capture.c" "dac.c" "board.c"
                       PRIV_REQUIRES bt nvs_flash esp_driver_i2s esp_driver_gpio esp_driver_i2c esp_driver_pcnt esp_timer esp_hw_support soc)
target_compile_options(${COMPONENT_LIB} PRIVATE -Wall -Wextra -Werror)