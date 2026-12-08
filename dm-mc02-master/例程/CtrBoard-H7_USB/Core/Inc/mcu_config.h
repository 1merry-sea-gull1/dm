#ifndef MCU_CONFIG_H
#define MCU_CONFIG_H

#include "main.h"
#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif

#define MCU_CONFIG_MOTOR_COUNT   6U
#define MCU_CONFIG_WIRE_SIZE     80U

/*
 * Reserved for the configuration record. The application image is far below
 * this address (currently about 24 KiB); sector 7 is the last 128 KiB sector
 * of the 1 MiB H723 flash.
 */
#define MCU_CONFIG_FLASH_ADDR    0x080E0000UL
#define MCU_CONFIG_FLASH_SECTOR  FLASH_SECTOR_7

typedef struct
{
  uint8_t bus;
  uint8_t control_id;
  uint8_t mst_id;
  uint8_t enabled;
  float direction;
  float torque_limit;
} McuMotorConfig;

typedef struct
{
  McuMotorConfig motors[MCU_CONFIG_MOTOR_COUNT];
} McuConfig;

void McuConfig_Init(void);
const McuConfig *McuConfig_Get(void);
bool McuConfig_SetFromWire(const uint8_t *payload, uint16_t length);
uint16_t McuConfig_ToWire(uint8_t *payload, uint16_t capacity);
bool McuConfig_Save(void);
void McuConfig_ResetDefaults(void);

#ifdef __cplusplus
}
#endif

#endif /* MCU_CONFIG_H */
