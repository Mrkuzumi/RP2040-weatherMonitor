"""
RP2040 Zero + 0.96" OLED (SSD1306) + SHT30/SHT40 温湿度监测仪
================================================================
接线:
    RP2040 Zero  GP4 (SDA) ─┬─ OLED SDA
                            └─ SHT SDA
    RP2040 Zero  GP5 (SCL) ─┬─ OLED SCL
                            └─ SHT SCL
    RP2040 Zero  3V3(OUT) ─┬─ OLED VCC
                            └─ SHT VIN
    RP2040 Zero  GND ──────┬─ OLED GND
                            └─ SHT GND
"""

import time
from machine import Pin, SoftI2C

# ---------- 配置参数 ----------
SDA_PIN = 4
SCL_PIN = 5
I2C_FREQ = 50000      # 50 kHz（软 I2C 推荐不超过 50k）

OLED_WIDTH = 128
OLED_HEIGHT = 64
OLED_ADDR = 0x3C

SENSOR_ADDR = 0x44    # SHT30/SHT40 默认地址
REFRESH_SEC = 2       # 屏幕刷新间隔（秒）
# ------------------------------


def scan_i2c(i2c):
    """扫描并打印 I2C 总线上的设备地址。"""
    devices = i2c.scan()
    print(f"发现 {len(devices)} 个 I2C 设备:")
    for addr in devices:
        hex_addr = f"0x{addr:02X}"
        if addr == OLED_ADDR:
            print(f"  {hex_addr}  ← OLED 屏幕")
        elif addr == SENSOR_ADDR or addr == 0x45:
            print(f"  {hex_addr}  ← SHT 温湿度传感器")
        else:
            print(f"  {hex_addr}")
    return devices


def draw_screen(oled, temp, hum, status=""):
    """在 OLED 上绘制温湿度信息。"""
    oled.fill(0)  # 清屏

    # 顶部标题栏
    oled.fill_rect(0, 0, OLED_WIDTH, 14, 1)
    oled.text("Weather Station", 4, 3, 0)

    # 温湿度图标和数据
    # 温度行
    oled.text("TEMP", 4, 20, 1)
    if temp is not None:
        # 大字显示温度值
        temp_str = f"{temp:.1f}C"
        # 根据宽度居中显示
        x = 48
        oled.text(temp_str, x, 20, 1)
    else:
        oled.text("--.- C", 48, 20, 1)

    # 湿度行
    oled.text("HUM ", 4, 38, 1)
    if hum is not None:
        hum_str = f"{hum:.1f}%"
        oled.text(hum_str, 48, 38, 1)
    else:
        oled.text("--.- %", 48, 38, 1)

    # 底部状态栏
    oled.fill_rect(0, OLED_HEIGHT - 10, OLED_WIDTH, 10, 1)
    if temp is not None and hum is not None:
        # 显示热指数（体感温度）的简化计算
        hi = temp + 0.33 * hum - 4  # 简易体感补偿
        if temp > 26:
            hi += (temp - 26) * 0.5
        status = f"Feels:{hi:.0f}C  {status}"
    oled.text(status[:17], 2, OLED_HEIGHT - 9, 0)

    oled.show()


def main():
    print("=" * 50)
    print("  RP2040 温湿度监测仪")
    print("  传感器: SHT30/SHT40 | 屏幕: SSD1306 OLED | SoftI2C")
    print("=" * 50)

    # 初始化 I2C（使用 SoftI2C + 内部上拉，解决 RP2040 硬件 I2C 的 EIO 问题）
    print(f"\n初始化 SoftI2C: SDA=GP{SDA_PIN}, SCL=GP{SCL_PIN} @ {I2C_FREQ//1000}kHz")
    sda = Pin(SDA_PIN, Pin.OPEN_DRAIN, Pin.PULL_UP)
    scl = Pin(SCL_PIN, Pin.OPEN_DRAIN, Pin.PULL_UP)
    i2c = SoftI2C(sda=sda, scl=scl, freq=I2C_FREQ)

    # 扫描 I2C 设备
    devices = scan_i2c(i2c)

    # 检查 OLED 是否在线
    if OLED_ADDR not in devices:
        print(f"\n错误: 未在 0x{OLED_ADDR:02X} 发现 OLED 屏幕!")
        print("请检查 OLED 的 SDA/SCL/VCC/GND 接线。")
        # 即使 OLED 不在也继续运行（串口输出可用）

    # 检查传感器是否在线
    sensor_found = SENSOR_ADDR in devices or 0x45 in devices
    if not sensor_found:
        print(f"\n错误: 未在 0x{SENSOR_ADDR:02X} 发现 SHT 传感器!")
        print("请检查传感器的 SDA/SCL/VIN/GND 接线。")
    else:
        if SENSOR_ADDR in devices:
            print(f"传感器地址: 0x{SENSOR_ADDR:02X}")
        else:
            print("传感器地址: 0x45 (ALT)")

    # 初始化 OLED
    oled = None
    if OLED_ADDR in devices:
        try:
            from ssd1306 import SSD1306_I2C

            oled = SSD1306_I2C(OLED_WIDTH, OLED_HEIGHT, i2c, addr=OLED_ADDR)
            print("OLED 初始化成功。")
        except Exception as e:
            print(f"OLED 初始化失败: {e}")

    # 初始化传感器
    sensor = None
    if sensor_found:
        try:
            from sht3x import SHT3X

            addr = SENSOR_ADDR if SENSOR_ADDR in devices else 0x45
            sensor = SHT3X(i2c, addr=addr)
            sensor.reset()
            time.sleep_ms(50)
            # 首次测量以检测型号
            temp, hum = sensor.measure()
            model = "SHT40/SHT41/SHT45" if sensor.is_sht4x else "SHT30/SHT31/SHT35"
            print(f"SHT 传感器初始化成功。检测到型号: {model}")
            if temp is not None:
                print(f"首次读数 — 温度: {temp:.1f}°C  湿度: {hum:.1f}%")
        except Exception as e:
            print(f"SHT 传感器初始化失败: {e}")

    if oled is None and sensor is None:
        print("\n严重: 两个设备均未就绪，程序无法运行。")
        print("请检查接线后重新上电。")
        return

    print("\n开始监测 (按 Ctrl+C 停止)...\n")

    count = 0
    while True:
        temp = None
        hum = None
        status = ""

        # 读取传感器
        if sensor is not None:
            try:
                temp, hum = sensor.measure()
                if temp is not None:
                    now = time.localtime()
                    ts = f"{now[3]:02d}:{now[4]:02d}:{now[5]:02d}"
                    print(f"[{ts}]  温度: {temp:.1f}°C  湿度: {hum:.1f}%")
                    if sensor.is_sht4x:
                        status = "SHT4x"
                    else:
                        status = "SHT3x"
                    count += 1
                else:
                    print("传感器读取失败，等待重试...")
                    status = "ERR"
            except Exception as e:
                print(f"传感器异常: {e}")
                status = "ERR"

        # 更新 OLED
        if oled is not None:
            try:
                draw_screen(oled, temp, hum, status)
            except Exception as e:
                print(f"OLED 刷新失败: {e}")

        time.sleep(REFRESH_SEC)


# 启动
if __name__ == "__main__":
    main()
