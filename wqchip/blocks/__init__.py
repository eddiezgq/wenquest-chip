# -*- coding: utf-8 -*-
"""功能块库。一块一个文件，写法见 base.py"""

from .base import Block, ParamError
from .clk_reset import ClkReset
from .counter import Counter
from .fault_lock import FaultLock
from .irq import Irq
from .pwm_center import PwmCenter
from .quad_decode import QuadDecode
from .regfile import Regfile
from .spi_slave import SpiSlave
from .step_pulse import StepPulse
from .sync_filter import SyncFilter

LIBRARY = {b.TYPE: b for b in (SpiSlave, SyncFilter, QuadDecode, Counter, PwmCenter, FaultLock, StepPulse, Regfile, ClkReset, Irq)}
__all__ = ["LIBRARY", "Block", "ParamError"]
