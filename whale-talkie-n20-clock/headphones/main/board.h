#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>

bool board_init(void);
uint32_t board_ms(void);
uint32_t board_edges(void);
int board_jack(void);
bool board_pressed(void);
uint32_t button_edges(void);
bool media_blocked(void);
void capture(void *arg);
#define REQUEST GPIO_NUM_23
#define RED GPIO_NUM_18
#define GREEN GPIO_NUM_19
#define BLUE GPIO_NUM_21
bool board_tx(const int32_t *slots, size_t words);
void invalidate(void);
