# -*- coding: utf-8 -*-
"""功能块库。一块一个文件，写法见 base.py"""

from .base import Block, ParamError
from .byte_send import ByteSend
from .capture import Capture
from .clk_reset import ClkReset
from .compare import Compare
from .counter import Counter
from .fault_lock import FaultLock
from .i2c_slave import I2cSlave
from .irq import Irq
from .pwm_center import PwmCenter
from .quad_decode import QuadDecode
from .regfile import Regfile
from .spi_slave import SpiSlave
from .ssi_master import SsiMaster
from .step_pulse import StepPulse
from .sync_filter import SyncFilter
from .uart import Uart

_ALL = (SpiSlave, I2cSlave, Uart, ByteSend, SsiMaster, SyncFilter, QuadDecode, Counter, Capture, Compare, PwmCenter, FaultLock, StepPulse, Regfile, ClkReset, Irq)
LIBRARY = {b.TYPE: b for b in _ALL}
__all__ = ["LIBRARY", "Block", "ParamError"]
