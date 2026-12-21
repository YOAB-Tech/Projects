# Strategy

weight: positive -- weight*money = money can be used to buy
              negative -- weight x volume indicating how much should be sold

## signals:

MACDStrategy, MovingAverageCrossoverStrategy, OutsideBarReversalStrategy,
MonthlyDipBuyStrategy, and the other registered strategies.

buy_low: if the weeklychange of a stock is x times bigger than the average weekly change pct of it's related index, put a related weight to it.

selling: reversed signals
stop: if touched stop price then sell
target: if touched target then sell a part of it, set the next target as target x target, stop as target x stop ( or by parameters)
adjusting sizing: we have a parameter of adjusting portfolio, let's just say x. if n bought stock's price > target * x, 
other stocks that are losing money will be added a sold weight equivalent to x to them. and the money obtained by solding will be allocated to these n stocks that are picked, and add equivalent weight to them.
let the profit run: if one bought stock is rising consecutively for 3 days, then add a weight to it.
