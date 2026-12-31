# SPI 从机（SPI slave）

`type: spi_slave`

一帧 = 8 位命令（最高位 1 写 0 读，低 7 位是寄存器地址）+ 数据，高位在前。读到的是命令收完那一拍的快照。主机的时钟要慢于芯片时钟的八分之一。

One frame is an 8-bit command (top bit 1 = write, 7-bit register address) and then the data, most significant bit first. A read returns a snapshot taken when the command ends. The SPI clock must be slower than one eighth of the chip clock.

## 参数 Parameters

| 名字 Name | 范围 Range | 默认 Default | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `mode` | 0–3 | 0 | SPI 模式 0–3 | SPI mode 0-3 |
| `data_bits` | 8、16、32 | 32 | 数据位数 | Data width |

## 端口 Ports

时钟和复位自动接，不用写。位宽按下面例子里的参数。Clock and reset are wired automatically. Widths are for the example below.

| 名字 Name | 方向 | 位宽 Width | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `sclk` | 输入 in | 1 | SPI 时钟 | SPI clock |
| `cs_n` | 输入 in | 1 | 片选，低有效 | Chip select, active low |
| `mosi` | 输入 in | 1 | 主机发来的数据 | Data from the master |
| `miso` | 输出 out | 1 | 发给主机的数据 | Data to the master |
| `raddr` | 输出 out | 7 | 要读的寄存器 | Register to read |
| `rdata` | 输入 in | 32 | 那个寄存器的值 | Its value |
| `we` | 输出 out | 1 | 写寄存器 | Write a register |
| `waddr` | 输出 out | 7 | 写哪个 | Which one |
| `wdata` | 输出 out | 32 | 写什么 | What to write |

## 怎么写 Example

```yaml
- id: my_block
  type: spi_slave
  params: {mode: 0, data_bits: 32}
  ports: {sclk: …, cs_n: …, mosi: …, rdata: …}
```

## 证明过什么 What is proven

每次生成芯片都按实际参数重新证一遍。These are proven again with the real parameters every time a chip is generated.

- 没选中就回到开头 Not selected means back to the start
- 没选中时不写寄存器、不出数据 Not selected means no write and no data out
- 一帧的位数不会数过头 The bit count never runs past the frame
- 只有写命令、位数收满，才写寄存器 A write happens only for a write command and a full frame
- 一帧最多写一次 At most one write in a frame
- 读出去的是命令收完那一拍的值 A read sends the value of the clock in which the command ended
- 命令中途不会变 The command does not change once received
- 移位寄存器里就是快照的剩余部分 The shift register holds what is left of the snapshot

## 入库检查 Qualification

三组参数：随机仿真 36000 拍和参考模型一致，性质全部证完。自动改坏 40 处：仿真抓到 37，证明抓到 0，其余 3 处不影响功能。

Three parameter sets match the reference model over 36000 random clocks and every property is proven. Of 40 automatic faults, 37 were caught by simulation, 0 by proof, and 3 do not change the behaviour.

估算（SKY130，例子里的参数）：标准单元约 3469 µm²，最慢工况约能跑 214 MHz。

Estimate (SKY130, example parameters): about 3469 µm² of standard cells, about 214 MHz at the slowest corner.
