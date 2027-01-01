# 功能块一览 Block library

由 `python -m wqchip.handbook` 生成，不要手改。Generated, do not edit.

## 通信 Communication

| 块 Block | 做什么 | What it does |
| --- | --- | --- |
| [`spi_slave`](spi_slave.md) | SPI 从机 | SPI slave |
| [`i2c_slave`](i2c_slave.md) | I²C 从机 | I2C slave |
| [`uart`](uart.md) | 串口 | UART |
| [`byte_send`](byte_send.md) | 拆字节发送 | Byte sender |
| [`ssi_master`](ssi_master.md) | SSI 主机 | SSI master |

## 编码器与计数 Encoders and counting

| 块 Block | 做什么 | What it does |
| --- | --- | --- |
| [`sync_filter`](sync_filter.md) | 同步与滤波 | Synchroniser and glitch filter |
| [`quad_decode`](quad_decode.md) | 正交解码 | Quadrature decoder |
| [`counter`](counter.md) | 加减计数器 | Up/down counter |
| [`capture`](capture.md) | 捕获与测频 | Period capture |

## 电机与输出 Motors and outputs

| 块 Block | 做什么 | What it does |
| --- | --- | --- |
| [`pwm_center`](pwm_center.md) | 中心对齐 PWM | Centre-aligned PWM |
| [`fault_lock`](fault_lock.md) | 故障封锁 | Fault lockout |
| [`step_pulse`](step_pulse.md) | 步进脉冲 | Step pulse generator |

## 公用 Shared

| 块 Block | 做什么 | What it does |
| --- | --- | --- |
| [`compare`](compare.md) | 到值比较 | Compare with a set value |
| [`regfile`](regfile.md) | 寄存器表 | Register table |
| [`clk_reset`](clk_reset.md) | 复位与时钟节拍 | Reset and clock tick |
| [`irq`](irq.md) | 中断汇总 | Interrupt collector |
