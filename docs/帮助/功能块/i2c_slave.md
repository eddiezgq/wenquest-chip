# I²C 从机（I2C slave）

`type: i2c_slave`

写：地址、寄存器号、数据；读：先写寄存器号，再重新起始去读。数据高位在前，多字节的高字节在前；接着读写就自动到下一个寄存器。不拖时钟。sda_low 为 1 时把数据线拉低：V1 没有双向引脚，芯片外要接一个开漏管，把 sda_low 变成拉低，再把数据线接回 sda。

Write: address, register number, data. Read: write the register number, then a repeated start. Most significant bit and byte first; going on moves to the next register. The clock is never stretched. sda_low = 1 means pull the data line low: V1 has no two-way pins, so an open-drain transistor outside the chip pulls the line and the line itself is wired back to sda.

## 参数 Parameters

| 名字 Name | 范围 Range | 默认 Default | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `address` | 8–119 | 54 | 7 位从机地址 | 7-bit slave address |
| `data_bits` | 8、16、32 | 16 | 数据位数 | Data width |

## 端口 Ports

时钟和复位自动接，不用写。位宽按下面例子里的参数。Clock and reset are wired automatically. Widths are for the example below.

| 名字 Name | 方向 | 位宽 Width | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `scl` | 输入 in | 1 | I²C 时钟线 | I2C clock line |
| `sda` | 输入 in | 1 | I²C 数据线 | I2C data line |
| `sda_low` | 输出 out | 1 | 1：把数据线拉低 | 1 = pull the data line low |
| `raddr` | 输出 out | 7 | 要读的寄存器 | Register to read |
| `rdata` | 输入 in | 16 | 那个寄存器的值 | Its value |
| `we` | 输出 out | 1 | 写寄存器 | Write a register |
| `waddr` | 输出 out | 7 | 写哪个 | Which one |
| `wdata` | 输出 out | 16 | 写什么 | What to write |

## 怎么写 Example

```yaml
- id: my_block
  type: i2c_slave
  params: {address: 54, data_bits: 16}
  ports: {scl: …, sda: …, rdata: …}
```

## 证明过什么 What is proven

每次生成芯片都按实际参数重新证一遍。These are proven again with the real parameters every time a chip is generated.

- 地址不对，绝不拉低数据线、不写寄存器 With another address it never pulls the line and never writes
- 起始、停止以后马上放开数据线 The line is released right after a start or stop
- 只在时钟刚变低时动数据线，不会弄出假的起始、停止 The line changes only just after the clock falls, so no false start or stop
- 停止以后回到空闲 A stop always returns to idle
- 写进去的就是线上最近收到的那几个字节，收齐才写 A write holds exactly the last bytes from the line, and only when complete
- 往外送的是装入那一拍的快照，一位不错 What is sent is the snapshot taken at loading, every bit right
- 从起始数起，收到的头八位就是地址字节 The first eight bits after a start are the address byte
- 内部计数不出界 Internal counters stay in range

## 入库检查 Qualification

三组参数：随机仿真 36000 拍和参考模型一致，性质全部证完。自动改坏 40 处：仿真抓到 32，证明抓到 5，其余 3 处不影响功能。

Three parameter sets match the reference model over 36000 random clocks and every property is proven. Of 40 automatic faults, 32 were caught by simulation, 5 by proof, and 3 do not change the behaviour.

估算（SKY130，例子里的参数）：标准单元约 4057 µm²，最慢工况约能跑 183 MHz。

Estimate (SKY130, example parameters): about 4057 µm² of standard cells, about 183 MHz at the slowest corner.
