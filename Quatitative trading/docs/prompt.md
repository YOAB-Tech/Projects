now ur a professinal engineer, looking for finding empirical methods to succeed in t+1 trading, we r not looking in the principle behind the price, we just need to find a way to earn money, im assigning u hard work, u need to finish it as well as u can be. 

1.the new structure is below: instance.py is as an instance for running the basic backtest without any parameter changing. the structure contains: 

- config.py: global config encompassing save path, search_rages, stock dictionary, customized strategy imported, and other settings such as, engine setup option,  this is the current structure, but the user should be able to customize the content in config himself 
- strategies.py: writing strategies in it, containing the current strategies written
- products.md: records all financial products included in the back test
- execute.py: write the logic and functions of searching and iterating through different strategies in it (including current functions in strategy_search.py), also gauging functions for evaluating results
- plots.py: including functions for plotting, printing and visualizing the result
- main.py: really running the whole program and get the results

2.inspect my codes in my underlying back test engine, scrutiny the logic, and modify any details if it can let the program fun faster

3.specific requirements for each file ( if i dont hint then just follow the structure and immigrate current corresponding code into the file):

1. config.py: add more stocks, my requirement is: A stock market, PE < 40, relating to (infrastucture, consuming electric, ai, chemistry, semiconductor, business,  ), having 2 consecutive years of  increasing or stable profit, it's allowed to have 2 season with bad profit perfomance, and write it all into products.md. add more range to current strategies (omit randomstrategy, that's about monte carlo simulation, not in the scope of our current discussion now). keep current engine setup. 
2. strategies.py: use current strategies (exit and others, omit randomstrategy)
3. execute.py: graft current strategy_search.py into it. also, eliminate the coordinate pass feature, i want to use exhausive search so also change _single_variantsearch(), the testing process is the same as before but a little bit of different: pick 2 best strategy combinations out of all combinations of other strategies and exit strategies, by comparing the average of score out of 3 random parameter combination of strategies selected(not single parameter changing, holistical changing), and do exhausive parameter test to each strategy out of 2, to get the best strategy. for the saving logic, i want every to save to another directory in back_results, so it wont overlap the previous backtest. also i want a special file to record the current existing result directory, so in the future i wont need to care about the problem of overlapping. it can use like the time or date to mark different backtests.  (decided by urself, think of one best solution for me)
4. plots.py: plot the return of best strategy, printing necessary statistics of it
5. main.py: run the backtest search.

4.sequence of assignments: 

1. first inspect the codes 
2. code the program (dont run the test to get the best result cuz it would take a long time to get the result), ur allowed to delete useless files except instance.py and other files in fool, make a back up for it
3. write a log for changing and instructing me to use the interface, about functions of each functions. 
4. let's do it!!!!!!!!!! smash it!!!!!!

