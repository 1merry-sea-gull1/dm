#include "mcu_config.h"

#include <stddef.h>
#include <string.h>

#define MCU_CONFIG_MAGIC        0x4D434647UL  /* "MCFG" */
#define MCU_CONFIG_VERSION      1U
#define MCU_CONFIG_RECORD_SIZE  128U

typedef struct
{
  uint32_t magic;
  uint16_t version;
  uint16_t length;
  uint8_t payload[MCU_CONFIG_WIRE_SIZE];
  uint32_t crc32;
} McuConfigFlashRecord;

typedef char McuConfigRecordSizeCheck[(sizeof(McuConfigFlashRecord) == 92U) ? 1 : -1];

static McuConfig g_config;

static const McuMotorConfig g_default_motors[MCU_CONFIG_MOTOR_COUNT] =
{
  {0U, 0x01U, 0x11U, 1U,  1.0f, 3.0f},
  {0U, 0x02U, 0x12U, 1U,  1.0f, 1.0f},
  {0U, 0x03U, 0x13U, 1U,  1.0f, 3.0f},
  {1U, 0x04U, 0x14U, 1U,  1.0f, 3.0f},
  {1U, 0x05U, 0x15U, 1U,  1.0f, 1.0f},
  {1U, 0x06U, 0x16U, 1U,  1.0f, 3.0f}
};

static uint32_t Crc32(const uint8_t *data, uint32_t length)
{
  uint32_t crc = 0xFFFFFFFFUL;
  uint32_t i;
  uint8_t bit;

  for (i = 0U; i < length; i++)
  {
    crc ^= data[i];
    for (bit = 0U; bit < 8U; bit++)
    {
      if ((crc & 1U) != 0U)
      {
        crc = (crc >> 1U) ^ 0xEDB88320UL;
      }
      else
      {
        crc >>= 1U;
      }
    }
  }

  return crc ^ 0xFFFFFFFFUL;
}

static void WriteU16(uint8_t *out, uint16_t value)
{
  out[0] = (uint8_t)(value & 0xFFU);
  out[1] = (uint8_t)((value >> 8) & 0xFFU);
}

static uint16_t ReadU16(const uint8_t *in)
{
  return (uint16_t)in[0] | ((uint16_t)in[1] << 8);
}

static void WriteU32(uint8_t *out, uint32_t value)
{
  out[0] = (uint8_t)(value & 0xFFU);
  out[1] = (uint8_t)((value >> 8) & 0xFFU);
  out[2] = (uint8_t)((value >> 16) & 0xFFU);
  out[3] = (uint8_t)((value >> 24) & 0xFFU);
}

static uint32_t ReadU32(const uint8_t *in)
{
  return (uint32_t)in[0] |
         ((uint32_t)in[1] << 8) |
         ((uint32_t)in[2] << 16) |
         ((uint32_t)in[3] << 24);
}

static void WriteFloat(uint8_t *out, float value)
{
  uint32_t raw;

  memcpy(&raw, &value, sizeof(raw));
  WriteU32(out, raw);
}

static float ReadFloat(const uint8_t *in)
{
  uint32_t raw = ReadU32(in);
  float value;

  memcpy(&value, &raw, sizeof(value));
  return value;
}

static void LoadDefaults(McuConfig *config)
{
  memcpy(config->motors, g_default_motors, sizeof(g_default_motors));
}

static bool MotorIsValid(const McuMotorConfig *motor)
{
  bool direction_ok;

  if ((motor->bus > 1U) ||
      (motor->control_id < 0x01U) ||
      (motor->mst_id > 0x7FFU) ||
      (motor->enabled > 1U))
  {
    return false;
  }

  direction_ok = (((motor->direction > 0.99f) && (motor->direction < 1.01f)) ||
                  ((motor->direction > -1.01f) && (motor->direction < -0.99f)));

  return direction_ok &&
         (motor->torque_limit >= 0.05f) &&
         (motor->torque_limit <= 20.0f);
}

static void EncodePayload(const McuConfig *config, uint8_t *payload)
{
  uint16_t offset = 0U;
  uint8_t i;

  WriteU32(&payload[offset], MCU_CONFIG_MAGIC);
  offset += 4U;
  WriteU16(&payload[offset], MCU_CONFIG_VERSION);
  offset += 2U;
  WriteU16(&payload[offset], MCU_CONFIG_MOTOR_COUNT);
  offset += 2U;

  for (i = 0U; i < MCU_CONFIG_MOTOR_COUNT; i++)
  {
    const McuMotorConfig *motor = &config->motors[i];

    payload[offset++] = motor->bus;
    payload[offset++] = motor->control_id;
    payload[offset++] = motor->mst_id;
    payload[offset++] = motor->enabled;
    WriteFloat(&payload[offset], motor->direction);
    offset += 4U;
    WriteFloat(&payload[offset], motor->torque_limit);
    offset += 4U;
  }
}

static bool DecodePayload(const uint8_t *payload, uint16_t length, McuConfig *config)
{
  uint16_t offset = 8U;
  uint8_t i;

  if ((length != MCU_CONFIG_WIRE_SIZE) ||
      (ReadU32(payload) != MCU_CONFIG_MAGIC) ||
      (ReadU16(&payload[4]) != MCU_CONFIG_VERSION) ||
      (ReadU16(&payload[6]) != MCU_CONFIG_MOTOR_COUNT))
  {
    return false;
  }

  for (i = 0U; i < MCU_CONFIG_MOTOR_COUNT; i++)
  {
    McuMotorConfig *motor = &config->motors[i];

    motor->bus = payload[offset++];
    motor->control_id = payload[offset++];
    motor->mst_id = payload[offset++];
    motor->enabled = payload[offset++];
    motor->direction = ReadFloat(&payload[offset]);
    offset += 4U;
    motor->torque_limit = ReadFloat(&payload[offset]);
    offset += 4U;

    if (!MotorIsValid(motor))
    {
      return false;
    }
  }

  return true;
}

static bool RecordIsValid(const McuConfigFlashRecord *record)
{
  uint32_t crc;

  if ((record->magic != MCU_CONFIG_MAGIC) ||
      (record->version != MCU_CONFIG_VERSION) ||
      (record->length != MCU_CONFIG_WIRE_SIZE))
  {
    return false;
  }

  crc = Crc32((const uint8_t *)record, (uint32_t)offsetof(McuConfigFlashRecord, crc32));
  return crc == record->crc32;
}

void McuConfig_Init(void)
{
  const McuConfigFlashRecord *record =
      (const McuConfigFlashRecord *)MCU_CONFIG_FLASH_ADDR;

  if (RecordIsValid(record) &&
      DecodePayload(record->payload, record->length, &g_config))
  {
    return;
  }

  LoadDefaults(&g_config);
}

const McuConfig *McuConfig_Get(void)
{
  return &g_config;
}

bool McuConfig_SetFromWire(const uint8_t *payload, uint16_t length)
{
  McuConfig next;

  if (!DecodePayload(payload, length, &next))
  {
    return false;
  }

  g_config = next;
  return true;
}

uint16_t McuConfig_ToWire(uint8_t *payload, uint16_t capacity)
{
  if ((payload == NULL) || (capacity < MCU_CONFIG_WIRE_SIZE))
  {
    return 0U;
  }

  EncodePayload(&g_config, payload);
  return MCU_CONFIG_WIRE_SIZE;
}

void McuConfig_ResetDefaults(void)
{
  LoadDefaults(&g_config);
}

bool McuConfig_Save(void)
{
  McuConfigFlashRecord record;
  FLASH_EraseInitTypeDef erase;
  uint32_t sector_error = 0U;
  uint32_t primask;
  uint32_t offset;
  HAL_StatusTypeDef status;
  __align(32) static uint8_t flash_buffer[MCU_CONFIG_RECORD_SIZE];
  const McuConfigFlashRecord *verify =
      (const McuConfigFlashRecord *)MCU_CONFIG_FLASH_ADDR;

  memset(&record, 0, sizeof(record));
  record.magic = MCU_CONFIG_MAGIC;
  record.version = MCU_CONFIG_VERSION;
  record.length = MCU_CONFIG_WIRE_SIZE;
  EncodePayload(&g_config, record.payload);
  record.crc32 = Crc32((const uint8_t *)&record,
                       (uint32_t)offsetof(McuConfigFlashRecord, crc32));

  memset(flash_buffer, 0xFF, sizeof(flash_buffer));
  memcpy(flash_buffer, &record, sizeof(record));

  primask = __get_PRIMASK();
  __disable_irq();

  status = HAL_FLASH_Unlock();
  if (status == HAL_OK)
  {
    __HAL_FLASH_CLEAR_FLAG(FLASH_FLAG_ALL_ERRORS_BANK1 | FLASH_FLAG_EOP_BANK1);

    memset(&erase, 0, sizeof(erase));
    erase.TypeErase = FLASH_TYPEERASE_SECTORS;
    erase.Banks = FLASH_BANK_1;
    erase.Sector = MCU_CONFIG_FLASH_SECTOR;
    erase.NbSectors = 1U;
    erase.VoltageRange = FLASH_VOLTAGE_RANGE_3;

    status = HAL_FLASHEx_Erase(&erase, &sector_error);

    if (status == HAL_OK)
    {
      for (offset = 0U; offset < sizeof(flash_buffer); offset += 32U)
      {
        status = HAL_FLASH_Program(
            FLASH_TYPEPROGRAM_FLASHWORD,
            MCU_CONFIG_FLASH_ADDR + offset,
            (uint32_t)(uintptr_t)&flash_buffer[offset]);
        if (status != HAL_OK)
        {
          break;
        }
      }
    }

    (void)HAL_FLASH_Lock();
  }

  __set_PRIMASK(primask);

  if (status != HAL_OK)
  {
    return false;
  }

  return RecordIsValid(verify);
}
