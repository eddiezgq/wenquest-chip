# -*- coding: utf-8 -*-
"""功能块库。一块一个文件，写法见 base.py"""

from .base import Block, ParamError
from .counter import Counter
from .quad_decode import QuadDecode
from .regfile import Regfile
from .spi_slave import SpiSlave
from .sync_filter import SyncFilter

LIBRARY = {b.TYPE: b for b in (SpiSlave, SyncFilter, QuadDecode, Counter, Regfile)}
__all__ = ["LIBRARY", "Block", "ParamError"]
