# 加减计数器（Up/down counter）

`type: counter`

走一步加一或减一，可以清零、置数，可以在某个时刻把当时的数锁存下来。同一拍几件事一起来：置数优先，其次清零，最后计数。

Counts up or down one per step, can be cleared, loaded, and latched at a chosen moment. If several happen at once, load wins, then clear, then counting.

## 参数 Parameters

| 名字 Name | 范围 Range | 默认 Default | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `bits` | 4–32 | 32 | 位数 | Width |
| `at_end` | wrap、stop | wrap | 到头以后：wrap 回绕，stop 停住 | At the end: wrap around or stop |

## 端口 Ports

时钟和复位自动接，不用写。位宽按下面例子里的参数。Clock and reset are wired automatically. Widths are for the example below.

| 名字 Name | 方向 | 位宽 Width | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `step` | 输入 in | 1 | 走一步 | One step |
| `up` | 输入 in | 1 | 1 加，0 减 | 1 = up, 0 = down |
| `clear` | 输入 in | 1 | 清零 | Clear |
| `load` | 输入 in | 1 | 置数 | Load |
| `din` | 输入 in | 32 | 置成多少 | Value to load |
| `mark` | 输入 in | 1 | 锁存这一刻的计数 | Latch the count now |
| `q` | 输出 out | 32 | 计数 | Count |
| `marked` | 输出 out | 32 | 锁存下来的计数 | Latched count |

## 怎么写 Example

```yaml
- id: my_block
  type: counter
  params: {bits: 32, at_end: wrap}
  ports: {step: …, up: …, clear: …, load: …, din: …, mark: …}
```

## 证明过什么 What is proven

每次生成芯片都按实际参数重新证一遍。These are proven again with the real parameters every time a chip is generated.

- 没人叫它动就不动 Nothing asked, nothing changes
- 走一步正好差一 A step changes the count by exactly one
- 到头以后按设定回绕或停住 At the end it wraps or stops, as set
- 置数优先于一切 Load wins over everything
- 清零优先于计数 Clear wins over counting
- 锁存的是那一拍的计数，平时不变 The latch keeps the count of that clock and nothing else changes it

## 入库检查 Qualification

三组参数：随机仿真 36000 拍和参考模型一致，性质全部证完。自动改坏 40 处：仿真抓到 40，证明抓到 0，其余 0 处不影响功能。

Three parameter sets match the reference model over 36000 random clocks and every property is proven. Of 40 automatic faults, 40 were caught by simulation, 0 by proof, and 0 do not change the behaviour.

估算（SKY130，例子里的参数）：标准单元约 5211 µm²，最慢工况约能跑 104 MHz。

Estimate (SKY130, example parameters): about 5211 µm² of standard cells, about 104 MHz at the slowest corner.
