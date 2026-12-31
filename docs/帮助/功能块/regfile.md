# 寄存器表（Register table）

`type: regfile`

由 design.yaml 的寄存器表生成。每个字段按自己的种类出端口：读写、只读、固定值、写 1 清除、装入、脉冲。没有的地址读回 0，写了不起作用。

Generated from the register table in design.yaml. Each field gets ports by its kind: read-write, read-only, constant, write-1-to-clear, load or pulse. Unused addresses read 0 and ignore writes.

## 参数 Parameters

| 名字 Name | 范围 Range | 默认 Default | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `data_bits` | 8、16、32 | 32 | 数据位数 | Data width |

端口跟着寄存器表走，规则见《设计描述怎么写》。下面是样例寄存器表的端口。

Ports follow the register table; these are the ports of the sample table.

## 端口 Ports

时钟和复位自动接，不用写。位宽按下面例子里的参数。Clock and reset are wired automatically. Widths are for the example below.

| 名字 Name | 方向 | 位宽 Width | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `raddr` | 输入 in | 7 | 读哪个 | Register to read |
| `rdata` | 输出 out | 32 | 它的值 | Its value |
| `we` | 输入 in | 1 | 写 | Write |
| `waddr` | 输入 in | 7 | 写哪个 | Register to write |
| `wdata` | 输入 in | 32 | 写什么 | What to write |

## 怎么写 Example

```yaml
- id: regs
  type: regfile
  params: {data_bits: 32}
  ports: {raddr: spi.raddr, we: spi.we, waddr: spi.waddr, wdata: spi.wdata}
```

## 证明过什么 What is proven

每次生成芯片都按实际参数重新证一遍。These are proven again with the real parameters every time a chip is generated.

- 没有的地址读回 0 Unused addresses read 0
- 每个地址读回的就是它的字段 Each address reads back its own fields
- 每个字段：只有写它的地址才变，写什么是什么；事件不丢 Every field changes only on a write to its address; events are not lost

## 入库检查 Qualification

三组参数：随机仿真 36000 拍和参考模型一致，性质全部证完。自动改坏 40 处：仿真抓到 38，证明抓到 0，其余 2 处不影响功能。

Three parameter sets match the reference model over 36000 random clocks and every property is proven. Of 40 automatic faults, 38 were caught by simulation, 0 by proof, and 2 do not change the behaviour.

估算（SKY130，例子里的参数）：标准单元约 697 µm²，最慢工况约能跑 315 MHz。

Estimate (SKY130, example parameters): about 697 µm² of standard cells, about 315 MHz at the slowest corner.
