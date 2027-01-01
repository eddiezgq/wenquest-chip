# 到值比较（Compare with a set value）

`type: compare`

盯着一个数（计数、位置、周期），到了设定值就出一拍 hit，只出一次；离开再回来才出第二次。另给“正好相等”和“超过”两个状态，“超过”按不带符号的数比。结果都晚一拍。使能的那一刻要是已经相等，也算到了。

Watches a number (a count, a position, a period) and gives one clock of hit when it reaches the set value; it must leave and come back to hit again. It also shows equal and above, where above compares unsigned numbers. Results come one clock late. If they are already equal when it is enabled, that counts as reaching it.

## 参数 Parameters

| 名字 Name | 范围 Range | 默认 Default | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `bits` | 4–32 | 32 | 位数 | Width |

## 端口 Ports

时钟和复位自动接，不用写。位宽按下面例子里的参数。Clock and reset are wired automatically. Widths are for the example below.

| 名字 Name | 方向 | 位宽 Width | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `en` | 输入 in | 1 | 使能 | Enable |
| `value` | 输入 in | 16 | 盯着的数 | Number to watch |
| `at` | 输入 in | 16 | 设定值 | Set value |
| `hit` | 输出 out | 1 | 刚到设定值，出一拍 | Just reached, one clock |
| `same` | 输出 out | 1 | 正好相等 | Equal |
| `above` | 输出 out | 1 | 超过设定值 | Above the set value |

## 怎么写 Example

```yaml
- id: my_block
  type: compare
  params: {bits: 16}
  ports: {en: …, value: …, at: …}
```

## 证明过什么 What is proven

每次生成芯片都按实际参数重新证一遍。These are proven again with the real parameters every time a chip is generated.

- 相等标志说的就是上一拍相不相等 same says exactly whether the two were equal one clock ago
- 超过标志说的就是上一拍超没超过 above says exactly whether the value was larger one clock ago
- 每次刚到设定值，一定出 hit Every arrival at the set value gives a hit
- 没到设定值，绝不出 hit No hit without an arrival
- 到一次只出一拍 One arrival gives only one clock
- 没使能时什么都不出 Nothing comes out while disabled

## 入库检查 Qualification

三组参数：随机仿真 36000 拍和参考模型一致，性质全部证完。自动改坏 40 处：仿真抓到 40，证明抓到 0，其余 0 处不影响功能。

Three parameter sets match the reference model over 36000 random clocks and every property is proven. Of 40 automatic faults, 40 were caught by simulation, 0 by proof, and 0 do not change the behaviour.

估算（SKY130，例子里的参数）：标准单元约 694 µm²，最慢工况约能跑 282 MHz。

Estimate (SKY130, example parameters): about 694 µm² of standard cells, about 282 MHz at the slowest corner.
