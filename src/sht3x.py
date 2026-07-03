# SHT30/SHT31/SHT35/SHT40 temperature & humidity sensor driver
# I2C address: 0x44 (default) or 0x45 (ADDR pin pulled high)

import time
from micropython import const

# Default I2C address
SHT3X_DEFAULT_ADDR = const(0x44)
SHT3X_ALT_ADDR = const(0x45)

# SHT30/SHT31 commands (single-shot, clock stretching enabled)
SHT3X_CMD_MEASURE_HIGH = const(0x2C06)    # High repeatability
SHT3X_CMD_MEASURE_MED = const(0x2C0D)     # Medium repeatability
SHT3X_CMD_MEASURE_LOW = const(0x2C10)     # Low repeatability

# SHT30/SHT31 commands (single-shot, clock stretching disabled)
SHT3X_CMD_MEASURE_HIGH_NOCS = const(0x2400)
SHT3X_CMD_MEASURE_MED_NOCS = const(0x240B)
SHT3X_CMD_MEASURE_LOW_NOCS = const(0x2416)

# SHT40 commands (single-shot, no clock stretching)
SHT4X_CMD_MEASURE_HIGH = const(0xFD)
SHT4X_CMD_MEASURE_MED = const(0xF6)
SHT4X_CMD_MEASURE_LOW = const(0xE0)

# Status & soft reset
SHT3X_CMD_STATUS = const(0xF32D)
SHT3X_CMD_CLEAR_STATUS = const(0x3041)
SHT3X_CMD_SOFT_RESET = const(0x30A2)
SHT4X_CMD_SOFT_RESET = const(0x94)
SHT4X_CMD_SERIAL = const(0x89)

# Heater (SHT3x only)
SHT3X_CMD_HEATER_ON = const(0x306D)
SHT3X_CMD_HEATER_OFF = const(0x3066)


def _crc8(data, length):
    """CRC-8 checksum for SHT3x/SHT4x data validation.
    Polynomial: x^8 + x^5 + x^4 + 1 (0x31)
    """
    crc = 0xFF
    for i in range(length):
        crc ^= data[i]
        for _ in range(8):
            if crc & 0x80:
                crc = (crc << 1) ^ 0x31
            else:
                crc <<= 1
    return crc & 0xFF


class SHT3X:
    """Driver for SHT30/SHT31/SHT35 and SHT40 digital temperature & humidity sensors.

    Auto-detects sensor model on first measurement. SHT40 is detected by
    the SHT3x status command failing (SHT40 doesn't support it).

    Usage:
        from machine import I2C, Pin
        i2c = I2C(0, sda=Pin(4), scl=Pin(5), freq=100000)
        sensor = SHT3X(i2c)
        temp, hum = sensor.measure()
        print(f"Temperature: {temp:.1f}°C, Humidity: {hum:.1f}%")
    """

    def __init__(self, i2c, addr=SHT3X_DEFAULT_ADDR):
        """Initialize the sensor.

        Args:
            i2c: machine.I2C instance
            addr: I2C address (default 0x44)
        """
        self.i2c = i2c
        self.addr = addr
        self._is_sht4x = None  # None = not yet detected
        self._last_temp = 0.0
        self._last_hum = 0.0

    def _send_cmd_16(self, cmd):
        """Send a 16-bit command."""
        buf = bytearray(2)
        buf[0] = (cmd >> 8) & 0xFF
        buf[1] = cmd & 0xFF
        self.i2c.writeto(self.addr, buf)

    def _send_cmd_8(self, cmd):
        """Send an 8-bit command (SHT4x style)."""
        self.i2c.writeto(self.addr, bytearray([cmd]))

    def reset(self):
        """Soft-reset the sensor."""
        try:
            # Try SHT3x reset first
            self._send_cmd_16(SHT3X_CMD_SOFT_RESET)
            time.sleep_ms(1)
        except Exception:
            pass
        try:
            # Also try SHT4x reset
            self._send_cmd_8(SHT4X_CMD_SOFT_RESET)
            time.sleep_ms(1)
        except Exception:
            pass
        # After reset, redetect type on next measurement
        self._is_sht4x = None

    @property
    def is_sht4x(self):
        """Returns True if sensor is SHT40/SHT41/SHT45, False if SHT30/SHT31/SHT35."""
        return self._is_sht4x

    def measure(self, high_precision=True):
        """Perform a single-shot measurement.

        Args:
            high_precision: Use high repeatability (True, default) or medium (False).

        Returns:
            tuple: (temperature_celsius, relative_humidity_percent)
                   Returns (None, None) on CRC error or I2C failure.
        """
        if self._is_sht4x is not None:
            # Already detected — use known protocol
            if self._is_sht4x:
                return self._measure_sht4x(high_precision)
            else:
                return self._measure_sht3x(high_precision)

        # Auto-detect: try SHT3x first, fall back to SHT4x
        temp, hum = self._measure_sht3x(high_precision)
        if temp is not None:
            self._is_sht4x = False
            return (temp, hum)

        # SHT3x failed — try SHT4x
        temp, hum = self._measure_sht4x(high_precision)
        if temp is not None:
            self._is_sht4x = True
            return (temp, hum)

        # Both failed — keep undetected, return None
        return (None, None)

    def _measure_sht3x(self, high_precision=True):
        """Measure using SHT3x protocol (clock stretching enabled)."""
        if high_precision:
            cmd = SHT3X_CMD_MEASURE_HIGH
            delay_ms = 15
        else:
            cmd = SHT3X_CMD_MEASURE_MED
            delay_ms = 6

        try:
            self._send_cmd_16(cmd)
            time.sleep_ms(delay_ms)
            data = bytearray(6)
            self.i2c.readfrom_into(self.addr, data)
        except Exception as e:
            print(f"SHT3X I2C error: {e}")
            return (None, None)

        # Verify CRC for both temperature and humidity
        if _crc8(data, 2) != data[2]:
            print("SHT3X temperature CRC error")
            return (None, None)
        if _crc8(data[3:5], 2) != data[5]:
            print("SHT3X humidity CRC error")
            return (None, None)

        raw_temp = (data[0] << 8) | data[1]
        raw_hum = (data[3] << 8) | data[4]

        # SHT3x conversion formulas
        temp = -45.0 + 175.0 * raw_temp / 65535.0
        hum = 100.0 * raw_hum / 65535.0

        self._last_temp = temp
        self._last_hum = hum
        return (temp, hum)

    def _measure_sht4x(self, high_precision=True):
        """Measure using SHT4x protocol."""
        if high_precision:
            cmd = SHT4X_CMD_MEASURE_HIGH
            delay_ms = 10
        else:
            cmd = SHT4X_CMD_MEASURE_MED
            delay_ms = 5

        try:
            self._send_cmd_8(cmd)
            time.sleep_ms(delay_ms)
            data = bytearray(6)
            self.i2c.readfrom_into(self.addr, data)
        except Exception as e:
            print(f"SHT4X I2C error: {e}")
            return (None, None)

        # Verify CRC
        if _crc8(data, 2) != data[2]:
            print("SHT4X temperature CRC error")
            return (None, None)
        if _crc8(data[3:5], 2) != data[5]:
            print("SHT4X humidity CRC error")
            return (None, None)

        raw_temp = (data[0] << 8) | data[1]
        raw_hum = (data[3] << 8) | data[4]

        # SHT4x conversion formulas
        temp = -45.0 + 175.0 * raw_temp / 65535.0
        hum = -6.0 + 125.0 * raw_hum / 65535.0
        if hum > 100:
            hum = 100.0
        if hum < 0:
            hum = 0.0

        self._last_temp = temp
        self._last_hum = hum
        return (temp, hum)

    @property
    def temperature(self):
        """Return last measured temperature in °C."""
        return self._last_temp

    @property
    def humidity(self):
        """Return last measured humidity in %RH."""
        return self._last_hum
