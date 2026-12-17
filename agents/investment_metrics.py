from math import sqrt

from models.investment_analysis import PricePoint


def price_return(points: list[PricePoint]) -> float | None:
    ordered = sorted(points, key=lambda point: point.date)
    if len(ordered) < 2 or ordered[0].close == 0:
        return None
    return (ordered[-1].close / ordered[0].close - 1) * 100


def aligned_returns(stock: list[PricePoint], benchmark: list[PricePoint]) -> tuple[float | None, float | None]:
    left = {point.date: point.close for point in stock}
    right = {point.date: point.close for point in benchmark}
    dates = sorted(left.keys() & right.keys())
    if len(dates) < 2:
        return None, None
    return ((left[dates[-1]] / left[dates[0]] - 1) * 100,
            (right[dates[-1]] / right[dates[0]] - 1) * 100)


def risk_metrics(points: list[PricePoint]) -> tuple[float | None, float | None]:
    prices = [point.close for point in sorted(points, key=lambda point: point.date)]
    if len(prices) < 3:
        return None, None
    daily = [prices[i] / prices[i - 1] - 1 for i in range(1, len(prices))]
    mean = sum(daily) / len(daily)
    volatility = sqrt(sum((value - mean) ** 2 for value in daily) / (len(daily) - 1)) * sqrt(252) * 100
    peak = prices[0]
    drawdown = 0.0
    for price in prices:
        peak = max(peak, price)
        drawdown = min(drawdown, (price / peak - 1) * 100)
    return volatility, drawdown
