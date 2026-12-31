# 中断汇总（Interrupt collector）

`type: irq`

每来一个事件就记下来，写清除才消；同一拍又来又清，留下事件。没屏蔽的里面有一个记着，就拉高中断。

Each event is kept until cleared; if an event and its clear meet on one clock, the event stays. The interrupt is high while any enabled event is kept.

## 参数 Parameters

| 名字 Name | 范围 Range | 默认 Default | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `ways` | 1–16 | 4 | 几路事件 | Number of events |

## 端口 Ports

时钟和复位自动接，不用写。位宽按下面例子里的参数。Clock and reset are wired automatically. Widths are for the example below.

| 名字 Name | 方向 | 位宽 Width | 说明 | Meaning |
| --- | --- | --- | --- | --- |
| `evt` | 输入 in | 4 | 事件 | Events |
| `mask` | 输入 in | 4 | 开哪几路，1 是开 | Enabled events, 1 = on |
| `clr` | 输入 in | 4 | 清除哪几路 | Clear |
| `pend` | 输出 out | 4 | 记着的事件 | Kept events |
| `irq` | 输出 out | 1 | 中断 | Interrupt |

## 怎么写 Example

```yaml
- id: my_block
  type: irq
  params: {ways: 4}
  ports: {evt: …, mask: …, clr: …}
```

## 证明过什么 What is proven

每次生成芯片都按实际参数重新证一遍。These are proven again with the real parameters every time a chip is generated.

- 没清除的不丢 Nothing is lost before it is cleared
- 每个事件都记下，和清除撞上也不丢 Every event is kept, even when it meets its clear
- 清除只清该清的 A clear removes only what it names
- 屏蔽的不出声，没屏蔽的一定出声 Masked events are silent, enabled ones always sound
- 没来过事件就不会有记录 Nothing is kept that did not happen

## 入库检查 Qualification

三组参数：随机仿真 36000 拍和参考模型一致，性质全部证完。自动改坏 40 处：仿真抓到 40，证明抓到 0，其余 0 处不影响功能。

Three parameter sets match the reference model over 36000 random clocks and every property is proven. Of 40 automatic faults, 40 were caught by simulation, 0 by proof, and 0 do not change the behaviour.

估算（SKY130，例子里的参数）：标准单元约 244 µm²，最慢工况约能跑 1809 MHz。

Estimate (SKY130, example parameters): about 244 µm² of standard cells, about 1809 MHz at the slowest corner.
