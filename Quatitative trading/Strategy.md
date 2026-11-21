# Strategy

weight: positive -- weight*money = money can be used to buy
              negative -- weight x volume indicating how much should be sold

## signals:

macd, ma, devour, buy_low .......

selling: reversed signals
stop: if touched stop price then sell
target: if touched target then sell a part of it, set the next target as target*1.5, stop as 0.5 target ( or by parameters)
adjusting sizing: if in a specific juncture, a stock's unrealized profit is bigger than  