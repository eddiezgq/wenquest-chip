# 故障封锁（Fault lockout）

`type: fault_lock`

故障信号先同步，再要求连续 len+1 拍都在，才算数；算数的下一拍起输出全部关断，并一直关着，直到有人写清除而且故障已经没了。

A fault is synchronised and must last len+1 clocks to count. From the next clock on every output is off and stays off until someone clears it and the fault is gone.

## 参数 Parameters

| 名字 Name | 范围 Range | 默认 Default | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `ways` | 1–4 | 1 | 几路故障 | Number of faults |
| `len_bits` | 1–8 | 4 | 滤波长度的位数 | Bits of the filter length |
| `outs` | 1–8 | 6 | 管几路输出 | Number of outputs it guards |

## 端口 Ports

时钟和复位自动接，不用写。位宽按下面例子里的参数。Clock and reset are wired automatically. Widths are for the example below.

| 名字 Name | 方向 | 位宽 Width | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `fault` | 输入 in | 2 | 故障信号，高有效 | Fault inputs, active high |
| `len` | 输入 in | 4 | 滤波长度 | Filter length |
| `clear` | 输入 in | 1 | 清除 | Clear |
| `d` | 输入 in | 6 | 要管的输出 | Outputs to guard |
| `q` | 输出 out | 6 | 管过的输出 | Guarded outputs |
| `tripped` | 输出 out | 1 | 已封锁 | Locked |
| `which` | 输出 out | 2 | 是哪一路 | Which fault |

## 怎么写 Example

```yaml
- id: my_block
  type: fault_lock
  params: {ways: 2, len_bits: 4, outs: 6}
  ports: {fault: …, len: …, clear: …, d: …}
```

## 证明过什么 What is proven

每次生成芯片都按实际参数重新证一遍。These are proven again with the real parameters every time a chip is generated.

- 封锁时输出必定全关 While locked every output is off
- 没封锁时输出原样通过 While not locked outputs pass unchanged
- 没人清除绝不自己恢复 It never recovers by itself
- 故障还在就清不掉 It cannot be cleared while the fault is present
- 够长的故障一定抓住 A fault that lasts long enough is always caught
- 短于设定的干扰不会误封 A disturbance shorter than the setting never locks
- 内部计数和从外面数的一样 The internal count equals the count seen from outside

## 入库检查 Qualification

三组参数：随机仿真 36000 拍和参考模型一致，性质全部证完。自动改坏 40 处：仿真抓到 39，证明抓到 0，其余 1 处不影响功能。

Three parameter sets match the reference model over 36000 random clocks and every property is proven. Of 40 automatic faults, 39 were caught by simulation, 0 by proof, and 1 do not change the behaviour.

估算（SKY130，例子里的参数）：标准单元约 923 µm²，最慢工况约能跑 553 MHz。

Estimate (SKY130, example parameters): about 923 µm² of standard cells, about 553 MHz at the slowest corner.
