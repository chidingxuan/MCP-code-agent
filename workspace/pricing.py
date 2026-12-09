"""受控工作区示例文件：供 MCP Server 读取与检索演练。"""


def calculate_discount(price: float, discount_rate: float) -> float:
    """计算折后价格。

    Args:
        price: 原价，必须大于等于 0。
        discount_rate: 折扣率，范围 [0, 1]，例如 0.2 表示打八折（减免 20%）。
    """
    if price < 0:
        raise ValueError("price 必须大于等于 0")
    if not 0 <= discount_rate <= 1:
        raise ValueError("discount_rate 必须在 0 到 1 之间")
    return round(price * (1 - discount_rate), 2)
