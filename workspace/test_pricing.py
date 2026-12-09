"""受控工作区示例测试：后续可用于 Docker 沙箱跑测演练。"""

import pytest

from pricing import calculate_discount


def test_normal_discount() -> None:
    assert calculate_discount(100.0, 0.2) == 80.0


def test_invalid_price() -> None:
    with pytest.raises(ValueError):
        calculate_discount(-1.0, 0.1)
