# 串口（UART）

`type: uart`

收发 8 位数据，低位在前。div 是一位占几拍，不到 4 当 4。收发各有一个小缓冲；发送缓冲满了再写不起作用，接收缓冲满了丢掉新来的并报 over，已收到的一个不丢。停止位不对或校验不对的字节不要，报 bad。

Sends and receives 8-bit data, least significant bit first. div is the number of clocks per bit; below 4 counts as 4. Each side has a small buffer: writes to a full transmit buffer are ignored, a byte arriving at a full receive buffer is dropped and reported as over, and nothing already received is lost. A byte with a wrong stop or parity bit is dropped and reported as bad.

## 参数 Parameters

| 名字 Name | 范围 Range | 默认 Default | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `parity` | none、even、odd | none | 校验：none 无，even 偶，odd 奇 | Parity |
| `stops` | 1–2 | 1 | 停止位几个 | Stop bits |
| `depth` | 1、2、4、8 | 4 | 收、发缓冲各几个字节 | Bytes in each buffer |
| `div_bits` | 4–16 | 16 | div 的位数 | Bits of div |

## 端口 Ports

时钟和复位自动接，不用写。位宽按下面例子里的参数。Clock and reset are wired automatically. Widths are for the example below.

| 名字 Name | 方向 | 位宽 Width | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `div` | 输入 in | 12 | 一位占几拍 | Clocks per bit |
| `rx` | 输入 in | 1 | 接收线 | Receive line |
| `tx` | 输出 out | 1 | 发送线 | Transmit line |
| `tx_data` | 输入 in | 8 | 要发的字节 | Byte to send |
| `tx_we` | 输入 in | 1 | 写入发送缓冲 | Write to the transmit buffer |
| `tx_full` | 输出 out | 1 | 发送缓冲满 | Transmit buffer full |
| `tx_busy` | 输出 out | 1 | 还没发完 | Still sending |
| `rx_data` | 输出 out | 8 | 最早收到的字节 | Oldest received byte |
| `rx_valid` | 输出 out | 1 | 有收到的字节 | A received byte is waiting |
| `rx_re` | 输入 in | 1 | 取走一个字节 | Take one byte |
| `rx_over` | 输出 out | 1 | 接收缓冲满，丢了新来的，出一拍 | Receive buffer full, new byte dropped, one clock |
| `rx_bad` | 输出 out | 1 | 停止位或校验不对，出一拍 | Wrong stop or parity bit, one clock |

## 怎么写 Example

```yaml
- id: my_block
  type: uart
  params: {parity: even, stops: 1, depth: 4, div_bits: 12}
  ports: {div: …, rx: …, tx_data: …, tx_we: …, rx_re: …}
```

## 证明过什么 What is proven

每次生成芯片都按实际参数重新证一遍。These are proven again with the real parameters every time a chip is generated.

- 线上发出的就是起始位、数据、校验、停止位，次序不错 The line carries start, data, parity and stop bits in order
- 每一位正好占 div 拍 Each bit lasts exactly div clocks
- 不发的时候线上是高 The line rests high
- 发送缓冲先进先出，满了再写不影响已有的 Transmit buffer is first-in first-out; writing when full harms nothing
- 接收缓冲先进先出，满了不丢已收的 Receive buffer is first-in first-out; nothing received is lost when full
- 满了又来新字节必报 over A byte arriving at a full buffer is always reported
- 每一位都在正中间采 Every bit is sampled in its middle
- 收下的字节就是采到的八位，而且停止位、校验都对 A byte that is kept is exactly the eight samples, with correct stop and parity
- 内部计数和从外面数的一样 Internal counters agree with the outside count

## 入库检查 Qualification

三组参数：随机仿真 36000 拍和参考模型一致，性质全部证完。自动改坏 40 处：仿真抓到 36，证明抓到 3，其余 1 处不影响功能。

Three parameter sets match the reference model over 36000 random clocks and every property is proven. Of 40 automatic faults, 36 were caught by simulation, 3 by proof, and 1 do not change the behaviour.

估算（SKY130，例子里的参数）：标准单元约 10623 µm²，最慢工况约能跑 136 MHz。

Estimate (SKY130, example parameters): about 10623 µm² of standard cells, about 136 MHz at the slowest corner.
