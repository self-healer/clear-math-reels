"""
stories.py - built-in voiceover scripts, one per math model.

These run when no Anthropic key is set, and as the fallback when Claude's drafts fail the
gates three times. Every number is a {{fact_key}} placeholder filled from math_models.py.

They are written to the gates in src/gates.py:
  * hook (first line) <= 8 spoken words so it lands inside 3 seconds
  * every line <= 11 words (4 seconds at 165 wpm)
  * sentence lengths swing hard between ~3 and ~10 words (detect.py BURSTINESS)
  * contractions and "you" throughout (detect.py VOICE)
  * the last line repeats a word from the hook, so the Reel loops
"""


def B(text, scene, reveal=1):
    return {"text": text, "scene": scene, "reveal": reveal}


def rent_vs_buy(f, p):
    rows = 7 + (1 if "pmi_m" in f and f["pmi_m"].value else 0) + (1 if "hoa_m" in f else 0) + 2
    beats = [
        B("Your {{price}} house really costs {{total}} a month.", "gap"),
        B("Here's the math.", "sheet", 4),
        B("Your lender quotes {{pi}} a month for principal and interest.", "sheet", 5),
        B("Now add tax. That's {{tax_m}}.", "sheet", 6),
        B("Insurance adds {{ins_m}}.", "sheet", 7),
    ]
    if "pmi_m" in f and f["pmi_m"].value:
        beats.append(B("With {{down_pct}} down, mortgage insurance adds another {{pmi_m}} every month.", "sheet", 8))
    if "hoa_m" in f:
        beats.append(B("The HOA adds {{hoa_m}}. It rarely goes down.", "sheet", rows - 2))
    beats += [
        B("Then maintenance, which nobody quotes you, runs about {{maint_m}}.", "sheet", rows - 1),
        B("Total: {{total}}. That's your house.", "sheet", rows),
        B("Only {{m1_principal}} of the first payment actually builds your equity.", "split", 1),
        B("The other {{unrecoverable}} is gone each month, exactly like rent.", "split", 2),
        B("Versus {{rent}} rent? You're {{gap}} behind.", "split", 3),
        B("Comment HOUSE. Run your own house.", "gap"),
    ]
    hooks = [
        "Your {{price}} house really costs {{total}} a month.",
        "Your lender said {{pi}}. Your house costs {{total}}.",
        "A {{price}} house costs you {{total}}, not {{pi}}.",
        "{{total}} a month: what your house really costs.",
        "Stop comparing {{pi}} to rent. It's {{total}}.",
    ]
    return hooks, beats


def extra_principal_timing(f, p):
    beats = [
        B("Your extra {{extra}} in year {{year_a}} saves {{save_a}}.", "big"),
        B("Here's the math.", "sheet", 1),
        B("Take a {{loan}} mortgage, {{years}} years, example rate {{rate}}.", "sheet", 3),
        B("Pay {{extra}} extra every month, but only for one year.", "sheet", 4),
        B("Do that in year {{year_a}} and you save {{save_a}} in interest.", "sheet", 5),
        B("Year {{year_b}}? Only {{save_b}} saved.", "sheet", 6),
        B("Why the gap?", "split", 1),
        B("In payment one, {{m1_interest}} is interest and {{m1_principal}} is principal.", "split", 2),
        B("Early dollars skip decades of interest charged on that balance.", "bars", 1),
        B("Late dollars don't.", "bars", 2),
        B("The gap: {{diff}}.", "bars", 2),
        B("Comment HOUSE and see what your own extra saves.", "big"),
    ]
    hooks = [
        "Your extra {{extra}} saves {{ratio}} more in year {{year_a}}.",
        "Same {{extra_total}}, paid early, saves you {{diff}} more.",
        "Paying extra in year {{year_b}} costs you {{diff}}.",
        "{{save_a}} versus {{save_b}}: same extra, different year.",
        "Stop waiting to pay extra. Year {{year_a}} saves {{ratio}}.",
    ]
    return hooks, beats


def freelance_tax_buckets(f, p):
    beats = [
        B("Your 1099 deposit isn't yours. Move {{set_aside}}.", "big"),
        B("Here's the math.", "sheet", 1),
        B("Say you bill {{gross_m}} a month as a solo freelancer.", "sheet", 1),
        B("Costs take {{expenses_m}}.", "sheet", 2),
        B("That leaves {{profit_m}} of profit, and the IRS wants a piece.", "sheet", 3),
        B("Self-employment tax? {{se_m}}.", "sheet", 4),
        B("Income tax adds {{income_m}} a month at the example rates shown.", "sheet", 5),
        B("That's {{quarterly}} quarterly.", "sheet", 8),
        B("So every client payment gets split into three accounts, immediately.", "waterfall", 1),
        B("Operating gets {{dep_ops}}. Tax gets {{dep_tax}}. You keep {{dep_pay}}.", "waterfall", 4),
        B("Comment TAX and set the split for your own deposit.", "big"),
    ]
    hooks = [
        "Your 1099 deposit isn't yours. Move {{set_aside}} first.",
        "Your {{deposit}} invoice is only {{dep_pay}} of pay.",
        "Freelancers, {{tax_m}} of your month isn't yours.",
        "Move {{set_aside}} of every deposit, or you'll owe {{quarterly}}.",
        "{{quarterly}} every quarter. Is your tax bucket ready?",
    ]
    return hooks, beats


def match_vs_debt(f, p):
    beats = [
        B("Your card charges {{apr}}. Your match still wins.", "big"),
        B("Here's the math.", "sheet", 1),
        B("Say you've got {{budget}} a month to put somewhere useful.", "sheet", 1),
        B("Grab the match.", "sheet", 2),
        B("Putting {{contrib}} into your 401(k) gets {{match_m}} free every month.", "sheet", 3),
        B("Yes, the card shrinks slower.", "sheet", 6),
        B("That slower payoff costs you {{extra_int}} more card interest this year.", "sheet", 8),
        B("Now compare both.", "bars", 1),
        B("After {{months}} months, paying only the card leaves you at {{b_net}}.", "bars", 1),
        B("Match first: {{a_net}}.", "bars", 2),
        B("Comment SHEET and check your own card against your match.", "big"),
    ]
    hooks = [
        "Your card charges {{apr}}. Your match still wins.",
        "Skipping your match to pay a {{apr}} card costs {{net_gap}}.",
        "{{match_y}} of free match you're skipping for your card.",
        "Paying your {{apr}} card first costs you {{net_gap}}.",
        "Stop skipping your 401(k) match. It's {{match_y}}.",
    ]
    return hooks, beats


def compound_start_age(f, p):
    same = p["monthly_a"] == p["monthly_b"]
    beats = [
        B("Starting at {{age_a}}, not {{age_b}}, is worth {{gap}}.", "big"),
        B("Here's the math.", "sheet", 1),
        B("Put {{monthly_a}} away monthly from age {{age_a}}, at an example {{rate}}.", "sheet", 2),
        B("You contribute {{contrib_a}}.", "sheet", 3),
        B("By age {{end_age}}, that grows into a balance of {{fv_a}}.", "line", 1),
        B("Now start later.", "sheet", 4),
        B(("Same {{monthly_b}} a month, but you only begin at age {{age_b}}." if same else
           "This time you put in {{monthly_b}} a month, starting at {{age_b}}."), "sheet", 5),
        B("You end with {{fv_b}}.", "line", 2),
        B("The early dollars simply had more years to compound on themselves.", "sheet", 8),
        B("Time beats effort.", "sheet", 8),
        B("Comment SHEET and see what waiting costs your own starting age.", "big"),
    ]
    hooks = [
        "Starting at {{age_a}}, not {{age_b}}, is worth {{gap}}.",
        "Waiting {{wait}} years costs you {{gap}}. Here's why.",
        "{{monthly_a}} a month from {{age_a}} beats your {{monthly_b}} at {{age_b}}.",
        "Your {{wait}}-year wait costs {{gap}} by {{end_age}}.",
        "Don't wait until {{age_b}}. You'll lose {{gap}}.",
    ]
    return hooks, beats


def mortgage_term_compare(f, p):
    beats = [
        B("Your {{t30}}-year loan costs {{int_gap}} more interest.", "big"),
        B("Here's the math.", "sheet", 1),
        B("A {{loan}} loan over {{t15}} years, at an example {{rate_15}}.", "sheet", 2),
        B("You'd pay {{pay_15}}.", "sheet", 3),
        B("The {{t30}}-year option is {{pay_30}} a month at {{rate_30}}.", "sheet", 6),
        B("Feels much cheaper.", "sheet", 6),
        B("Now look at the total interest you pay over each loan.", "bars", 1),
        B("Short loan: {{int_15}}.", "bars", 2),
        B("Long loan: {{int_30}}, while the balance barely moves for a decade.", "line", 2),
        B("Same house, though.", "line", 2),
        B("Comment HOUSE and price your own loan over both terms.", "big"),
    ]
    hooks = [
        "Your {{t30}}-year loan costs {{int_gap}} more interest.",
        "Your {{t30}}-year mortgage costs {{ratio}} the interest.",
        "{{pay_gap}} less a month costs you {{int_gap}}.",
        "{{int_30}} versus {{int_15}}: same loan, different term.",
        "Stop picking your mortgage term by the payment.",
    ]
    return hooks, beats


def pmi_down_payment(f, p):
    beats = [
        B("Putting {{down_low}} down costs you {{all_extra}} more.", "big"),
        B("Here's the math.", "sheet", 1),
        B("A {{price}} home with {{down_low}} down means bringing {{cash_low}} to closing.", "sheet", 2),
        B("Payment hits {{pay_low}}.", "sheet", 3),
        B("But {{pmi_m}} of that is PMI, and PMI builds zero equity.", "sheet", 4),
        B("Try {{down_high}} down.", "sheet", 5),
        B("Your payment drops to {{pay_high}}, with no PMI at all, ever.", "sheet", 6),
        B("PMI costs {{pmi_total}}.", "bars", 1),
        B("Add extra interest on the bigger loan, and you're at {{all_extra}}.", "bars", 3),
        B("Sometimes that's fine.", "big"),
        B("Comment HOUSE and price your own down payment both ways.", "big"),
    ]
    hooks = [
        "Putting {{down_low}} down costs you {{all_extra}} more.",
        "Your {{down_low}} down payment costs {{pmi_total}} in PMI.",
        "{{pmi_m}} of your payment builds no equity.",
        "{{down_low}} versus {{down_high}} down: you lose {{all_extra}}.",
        "Before you put {{down_low}} down, price your PMI.",
    ]
    return hooks, beats


def points_breakeven(f, p):
    beats = [
        B("Your {{cost}} point pays back in month {{be_months}}.", "big"),
        B("Here's the math.", "sheet", 1),
        B("On a {{loan}} loan, one point costs you {{cost}} at closing.", "sheet", 3),
        B("Your rate drops.", "sheet", 5),
        B("Your payment goes from {{pay0}} down to {{pay1}} every month.", "sheet", 6),
        B("That's {{save}} saved.", "sheet", 7),
        B("Divide the cost by the savings and you get month {{be_months}}.", "sheet", 8),
        B("Before that? Behind.", "line", 1),
        B(("Sell or refinance in year {{stay}}, and you're still {{stay_gap}} behind."
           if f["stay_net"].value < 0 else
           "Sell or refinance in year {{stay}}, and you're {{stay_net}} ahead."), "line", 1),
        B("Stay put, profit.", "line", 1),
        B("Comment HOUSE and find your own point break-even month.", "big"),
    ]
    hooks = [
        "Your {{cost}} point pays back in month {{be_months}}.",
        "One point costs {{cost}}. You break even in month {{be_months}}.",
        "Buying points? You lose money until month {{be_months}}.",
        "{{save}} saved monthly, {{cost}} paid first. Your break-even?",
        "Don't buy points unless you'll stay {{be_years}} years.",
    ]
    return hooks, beats


def cc_min_payment(f, p):
    beats = [
        B("Your {{balance}} card on minimums takes {{min_years}} years.", "line", 1),
        B("Here's the math.", "sheet", 2),
        B("Month one charges you {{first_int}} in interest, and the minimum's {{first_min}}.", "sheet", 4),
        B("Most is interest.", "sheet", 4),
        B("And the minimum shrinks as the balance shrinks, so it drags.", "line", 1),
        B("{{min_months}} months total.", "sheet", 5),
        B("You'd pay {{min_int}} in interest on a {{balance}} card balance.", "sheet", 6),
        B("Now pay {{fixed}}.", "sheet", 7),
        B("A fixed {{fixed}} clears it in {{fixed_months}} months and keeps {{int_saved}}.", "line", 2),
        B("Same card, different plan.", "big"),
        B("Comment BUDGET and test your own card balance, minimum versus fixed.", "big"),
    ]
    hooks = [
        "Your {{balance}} card on minimums takes {{min_years}} years.",
        "Minimum payments on {{balance}} cost you {{min_int}}.",
        "{{min_months}} months to pay off your {{balance}}.",
        "Stop paying the minimum. A fixed {{fixed}} saves {{int_saved}}.",
        "{{apr}} APR on minimums costs you {{min_int}}.",
    ]
    return hooks, beats


def avalanche_vs_snowball(f, p):
    beats = [
        B("Avalanche saves you {{int_gap}}. Snowball wins sooner.", "big"),
        B("Here's the math.", "sheet", 1),
        B("You've got {{count}} debts, {{total}} total, and {{budget}} a month.", "sheet", 2),
        B("Two ways exist.", "sheet", 2),
        B("Avalanche pays the highest interest rate first, no matter the size.", "sheet", 8),
        B("Snowball pays smallest first.", "sheet", 8),
        B("Snowball gets its first win in month {{sn_first}}, which feels great.", "bars", 1),
        B("Avalanche waits longer.", "bars", 1),
        B("But avalanche pays {{av_int}} in interest, while snowball pays {{sn_int}}.", "bars", 2),
        B("Pick what sticks.", "big"),
        B("Comment BUDGET and run your own debts through avalanche and snowball.", "big"),
    ]
    hooks = [
        "Avalanche saves you {{int_gap}}. Snowball wins sooner.",
        "Your {{total}} of debt: avalanche saves {{int_gap}}.",
        "Paying smallest debts first costs you {{int_gap}}.",
        "Snowball or avalanche? On {{total}}, you lose {{int_gap}}.",
        "Your snowball costs {{int_gap}} more than avalanche.",
    ]
    return hooks, beats


def freelance_rate(f, p):
    beats = [
        B("To match {{salary}}, you need {{rate}} an hour.", "big"),
        B("Here's the math.", "sheet", 1),
        B("Most freelancers divide their old salary by {{std_hours}} hours, then stop.", "sheet", 2),
        B("That's wrong twice.", "sheet", 2),
        B("First, you replace benefits worth {{benefits}} a year, plus {{overhead}} overhead.", "waterfall", 4),
        B("Taxes rise too.", "waterfall", 3),
        B("The employer's half of payroll tax is now yours: {{extra_fica}}.", "waterfall", 3),
        B("Second, fewer hours.", "sheet", 7),
        B("You'll bill maybe {{hours}} hours, so the math says {{rate}}.", "sheet", 8),
        B("Not {{naive}}.", "sheet", 8),
        B("Comment TAX and see what your own salary needs per hour.", "big"),
    ]
    hooks = [
        "To match {{salary}}, you need {{rate}} an hour.",
        "Your {{naive}} rate won't replace {{salary}}.",
        "Freelancers, it's {{rate}} an hour, not {{naive}}.",
        "Stop dividing your old salary by {{std_hours}} hours.",
        "{{ratio}} the rate you think. The {{salary}} math.",
    ]
    return hooks, beats


def budget_waterfall(f, p):
    beats = [
        B("Your {{take}} paycheck can save {{save_year}} a year.", "big"),
        B("Here's the split.", "waterfall", 1),
        B("Start with {{take}} of take-home pay coming in every single month.", "waterfall", 1),
        B("Needs get {{needs}}.", "waterfall", 2),
        B("Wants get {{wants}}, and savings plus debt payments get {{save}} monthly.", "waterfall", 4),
        B("Now check needs.", "sheet", 2),
        B("Rent alone is {{n1}}, which is a big share of pay.", "sheet", 2),
        B("Then groceries, utilities.", "sheet", 4),
        B("After that, {{needs_left}} is left in needs for everything else.", "sheet", 5),
        B("Negative? Rent's the problem.", "sheet", 5),
        B("Comment BUDGET and run your own paycheck through this split.", "big"),
    ]
    hooks = [
        "Your {{take}} paycheck can save {{save_year}} a year.",
        "{{save}} a month from your {{take}} paycheck.",
        "Rent at {{rent_pct}} of your pay breaks this budget.",
        "Your {{take}} paycheck, line by line. {{save}} saved.",
        "Stop guessing your budget. {{take}} in, {{save}} saved.",
    ]
    return hooks, beats


def hysa_vs_checking(f, p):
    beats = [
        B("Your {{balance}} savings earns {{gap}} less. Here's why.", "big"),
        B("Here's the math.", "sheet", 1),
        B("Keep {{balance}} in savings, add {{add}} a month for {{years}} years.", "sheet", 2),
        B("Two rates, compared.", "sheet", 2),
        B("At a typical big-bank rate, you'd end up with {{fv_low}}.", "sheet", 4),
        B("High-yield? {{fv_high}}.", "sheet", 6),
        B("Same deposits, same access, and both accounts are federally insured.", "line", 1),
        B("The gap: {{gap}}.", "line", 2),
        B("Year one alone pays {{y1_high}} in interest instead of {{y1_low}}.", "sheet", 6),
        B("Rates change, though.", "sheet", 7),
        B("Comment SHEET and compare your own savings rate in two minutes.", "big"),
    ]
    hooks = [
        "Your {{balance}} savings earns only {{y1_low}} a year.",
        "You lose {{gap}} leaving savings at {{rate_low}}.",
        "Your emergency fund could earn {{y1_high}}, not {{y1_low}}.",
        "{{rate_low}} versus {{rate_high}}: you lose {{gap}}.",
        "Stop parking {{balance}} at {{rate_low}}. You lose {{gap}}.",
    ]
    return hooks, beats


def fee_drag(f, p):
    beats = [
        B("A {{fee_high}} fee costs you {{gap}}.", "big"),
        B("Here's the math.", "sheet", 1),
        B("Start with {{start}} and add {{add}} every month for {{years}} years.", "sheet", 2),
        B("Example return: {{rate}}.", "sheet", 3),
        B("With a {{fee_high}} fee taken every year, you end with {{fv_hi}}.", "sheet", 5),
        B("Low fee: {{fv_lo}}.", "sheet", 7),
        B("In year one, that fee costs just {{fee_y1}}, which seems harmless.", "line", 1),
        B("But it compounds.", "line", 2),
        B("By year {{years}}, the difference has grown into {{gap}} of yours.", "line", 2),
        B("Check your fees.", "sheet", 8),
        B("Comment SHEET and test your own fee against a low one.", "big"),
    ]
    hooks = [
        "A {{fee_high}} fee costs you {{gap}}.",
        "Your {{fee_high}} fee takes {{gap_pct}} of your balance.",
        "{{gap}}: what {{fee_high}} versus {{fee_low}} costs you.",
        "Stop ignoring your {{fee_high}} fee. It's {{gap}}.",
        "{{fee_y1}} this year. {{gap}} over your {{years}} years.",
    ]
    return hooks, beats


def biweekly(f, p):
    beats = [
        B("Paying every two weeks saves you {{int_saved}}.", "big"),
        B("Here's the math.", "sheet", 1),
        B("Take a {{loan}} mortgage, {{years}} years, example rate {{rate}}.", "sheet", 2),
        B("Payment: {{pay}}.", "sheet", 3),
        B("Instead, pay half of it, {{half}}, every two weeks on schedule.", "sheet", 4),
        B("Here's the trick.", "sheet", 4),
        B("A year has {{payments}} of those, which equals {{full}} full payments.", "sheet", 5),
        B("One bonus payment.", "line", 1),
        B("That's enough to finish {{months_saved}} months early, saving {{int_saved}} in interest.", "line", 2),
        B("Confirm principal application.", "sheet", 7),
        B("Comment HOUSE and see what two weeks saves on yours.", "big"),
    ]
    hooks = [
        "Paying every two weeks saves you {{int_saved}}.",
        "Your mortgage ends {{months_saved}} months early. Same budget.",
        "{{half}} every two weeks beats your {{pay}} monthly.",
        "One extra payment a year saves you {{int_saved}}.",
        "Stop paying monthly. Biweekly saves you {{int_saved}}.",
    ]
    return hooks, beats


def car_loan_term(f, p):
    beats = [
        B("Your {{term_long}}-month car loan costs {{int_gap}} more.", "big"),
        B("Here's the math.", "sheet", 1),
        B("Finance {{amount}} for {{term_short}} months and you pay {{pay_short}} each month.", "sheet", 3),
        B("Stretch to {{term_long}}?", "sheet", 6),
        B("The payment drops to {{pay_long}}, which is exactly the dealer's pitch.", "sheet", 6),
        B("Check the interest.", "sheet", 8),
        B("You'd pay {{int_long}} in interest on the long loan, versus {{int_short}}.", "sheet", 8),
        B("And depreciation hits.", "bars", 1),
        B("After year one, you owe {{owe_long}} on a car worth {{car_val}}.", "bars", 3),
        B("That's {{underwater}} underwater.", "bars", 3),
        B("Comment BUDGET and price your own car loan both ways, today.", "big"),
    ]
    hooks = [
        "Your {{term_long}}-month car loan costs {{int_gap}} more.",
        "{{pay_gap}} less a month costs you {{int_gap}}.",
        "After one year you're {{underwater}} underwater on this loan.",
        "Your {{term_long}}-month loan: {{int_gap}} more, and underwater.",
        "Stop shopping car loans by the monthly payment.",
    ]
    return hooks, beats


def emergency_fund(f, p):
    beats = [
        B("Your {{months_t}}-month emergency fund is {{target}}.", "big"),
        B("Here's the timeline.", "sheet", 1),
        B("Count essentials only, like rent, food and insurance: {{exp}} a month.", "sheet", 1),
        B("Target: {{target}}.", "sheet", 3),
        B("You've already got {{start}} saved, so you still need {{gap}} more.", "sheet", 5),
        B("Save {{save}} monthly.", "sheet", 6),
        B("You're halfway by month {{m_half}}, and fully funded by month {{months}}.", "line", 1),
        B("Interest helps slightly.", "sheet", 7),
        B("But it's your monthly deposit that does nearly all the work.", "sheet", 8),
        B("Start small anyway.", "sheet", 8),
        B("Comment BUDGET and plan your own emergency fund, month by month.", "big"),
    ]
    hooks = [
        "Your {{months_t}}-month emergency fund is {{target}}.",
        "{{target}}: your emergency fund. Month {{months}} gets there.",
        "Your {{save}} a month builds {{target}} by month {{months}}.",
        "Stop guessing your emergency fund. It's {{target}}.",
        "Your safety net: {{months_t}} months, {{target}}, month {{months}}.",
    ]
    return hooks, beats


def sinking_fund(f, p):
    n = sum(1 for k in f if k.startswith("i") and k[1:].isdigit() and not k.endswith("_m"))
    beats = [
        B("You're missing {{monthly}} a month from your budget.", "big"),
        B("Here's the math.", "sheet", 1),
        B("These bills aren't monthly, so most budgets never see them coming.", "sheet", 1),
        B("{{i1}} for insurance.", "sheet", 1),
        B("Gifts run {{i2}} a year, and car repairs about {{i3}}.", "sheet", 3),
        B("Then travel, subscriptions.", "sheet", n),
        B("Added up, that's {{total}} a year your monthly budget never shows.", "sheet", n + 1),
        B("Divide by twelve.", "sheet", n + 2),
        B("That's {{monthly}} every month, moved into its own savings account.", "bars", n),
        B("Bills arrive prepaid.", "bars", n),
        B("Comment BUDGET and find the monthly number your budget is missing.", "big"),
    ]
    hooks = [
        "You're missing {{monthly}} a month from your budget.",
        "{{total}} a year your budget doesn't see.",
        "Your budget skips {{monthly}} a month. Here's where.",
        "Stop calling a {{big}} bill an emergency.",
        "{{count}} bills, {{total}} a year, {{monthly}} a month.",
    ]
    return hooks, beats


def inflation_cash(f, p):
    beats = [
        B("Your {{amount}} in cash loses {{lost}} of value.", "big"),
        B("Here's the math.", "sheet", 1),
        B("Assume inflation runs at an example {{infl}} for {{years}} years straight.", "sheet", 3),
        B("Nothing looks different.", "sheet", 3),
        B("But your {{amount}} only buys what {{real}} buys today, really.", "sheet", 4),
        B("That's {{lost}} gone.", "sheet", 5),
        B("A {{cost_today}} grocery bill today costs about {{cost_future}} by then.", "line", 1),
        B("Interest helps, though.", "sheet", 6),
        B("At an example {{rate}} savings rate, you'd keep {{grown_real}} of value.", "line", 2),
        B("Cash still matters.", "big"),
        B("Comment SHEET and see what inflation does to your own cash.", "big"),
    ]
    hooks = [
        "Your {{amount}} in cash loses {{lost}} of value.",
        "{{amount}} today buys only {{real}} in {{years}} years.",
        "Cash sitting still lost you {{lost_pct}}. Here's how.",
        "Your savings balance didn't move. You lost {{lost}}.",
        "{{lost}}: what your {{amount}} loses sitting still.",
    ]
    return hooks, beats


def closing_cash_needed(f, p):
    beats = [
        B("Your {{down}} down payment isn't enough. Here's why.", "big"),
        B("Here's the math.", "sheet", 1),
        B("Buying a {{price}} home with {{down_pct}} down means {{down}} upfront.", "sheet", 2),
        B("Then closing costs.", "waterfall", 1),
        B("Lender and title fees add roughly {{cc}} at the closing table.", "waterfall", 2),
        B("Prepaids add {{prepaid}}.", "waterfall", 3),
        B("Reserves of {{reserve_months}} months add {{reserves}}, and lenders often require them.", "waterfall", 4),
        B("Moving costs {{moving}}.", "waterfall", 5),
        B("All in, you need {{total}}, which is {{over}} beyond that.", "sheet", 7),
        B("Plan accordingly, then.", "big"),
        B("Comment HOUSE and check what your down payment really needs.", "big"),
    ]
    hooks = [
        "Your {{down}} down payment isn't enough. Here's why.",
        "Buying a {{price}} home? You need {{total}}.",
        "{{over}} of cash your down payment doesn't cover.",
        "Stop saving just {{down}}. You need {{total}}.",
        "{{total}}: your real cash to buy a {{price}} home.",
    ]
    return hooks, beats


def affordability_28_36(f, p):
    beats = [
        B("On {{income}}, your house tops out near {{price}}.", "big"),
        B("Here's the math.", "sheet", 1),
        B("On that salary, gross pay works out to {{gross_m}} a month.", "sheet", 2),
        B("Housing gets {{p28}}.", "sheet", 3),
        B("That's {{front}}, but all debts combined can only take {{p36}}.", "sheet", 3),
        B("You owe {{debts}}.", "sheet", 4),
        B("So housing actually gets {{back}}, because the lower number always wins.", "sheet", 6),
        B("That buys {{price}}.", "sheet", 8),
        B("Without that {{debts}} car payment, the same salary buys {{price_no_debt}} instead.", "bars", 2),
        B("Debt costs house.", "bars", 2),
        B("Comment HOUSE and run your own income through the lender math.", "big"),
    ]
    hooks = [
        "On {{income}}, your house tops out near {{price}}.",
        "Your {{debts}} car payment costs {{debt_cost}} of house.",
        "{{income}} salary? Your max house is {{price}}.",
        "Your {{income}} buys {{price}}, not more. Here's why.",
        "Before you house hunt on {{income}}, run this.",
    ]
    return hooks, beats


def raise_allocation(f, p):
    beats = [
        B("Banking half your {{raise}} raise builds {{fv}}.", "big"),
        B("Here's the math.", "sheet", 1),
        B("A {{raise}} raise isn't {{raise}} in your pocket each year.", "sheet", 1),
        B("After an example {{tax}} tax, it's {{after_m}} a month.", "sheet", 3),
        B("Bank half: {{saved_m}}.", "sheet", 5),
        B("You still spend {{spent_m}} more than last year, so life improves.", "sheet", 6),
        B("Just not all of it.", "sheet", 6),
        B("Invest the banked half at an example {{rate}} for {{years}} years.", "line", 1),
        B("You put in {{put_in}}. You end with {{fv}}.", "line", 1),
        B("Creep isn't the raise.", "big"),
        B("Comment SHEET and split your own raise.", "big"),
    ]
    hooks = [
        "Banking half your {{raise}} raise builds {{fv}}.",
        "Your {{raise}} raise could become {{fv}}. Here's how.",
        "Spend half your raise. Bank {{saved_m}}. Get {{fv}}.",
        "Don't spend your whole {{raise}} raise. Run this first.",
        "{{fv}} from half of your {{raise}} raise.",
    ]
    return hooks, beats


def student_loan_extra(f, p):
    beats = [
        B("An extra {{extra}} on your loan saves {{int_saved}}.", "big"),
        B("Here's the math.", "sheet", 1),
        B("Take a {{balance}} student loan at {{rate}} on a {{years}}-year plan.", "sheet", 2),
        B("Payment: {{pay}}.", "sheet", 3),
        B("Pay just that, and total interest over the loan is {{int_base}}.", "sheet", 4),
        B("Now add {{extra}}.", "sheet", 5),
        B("Total interest falls to {{int_extra}}, and you finish {{months_saved}} months early.", "line", 2),
        B("You keep {{int_saved}}.", "sheet", 7),
        B("Tell your servicer the extra goes to principal, not future bills.", "line", 2),
        B("Check your statement.", "line", 2),
        B("Comment SHEET and try your own extra on your loan.", "big"),
    ]
    hooks = [
        "An extra {{extra}} on your loan saves {{int_saved}}.",
        "Your {{balance}} loan ends {{months_saved}} months early.",
        "Your {{extra}} a month cuts {{int_saved}} of interest.",
        "Stop paying only the minimum on {{balance}}. Here's why.",
        "{{int_saved}} saved, {{months_saved}} months cut. You only add {{extra}}.",
    ]
    return hooks, beats


def subscription_audit(f, p):
    n = sum(1 for k in f if k.startswith("s") and k[1:].isdigit())
    beats = [
        B("Your subscriptions cost {{total_y}} a year. Here's how.", "big"),
        B("Here's the audit.", "sheet", 1),
        B("A pretty normal list has {{count}} subscriptions, and none feel expensive.", "sheet", n),
        B("They add up.", "sheet", n + 1),
        B("Together they cost {{total_y}} a year, mostly on autopay you forgot.", "sheet", n + 2),
        B("Some go unused.", "sheet", n + 2),
        B("Say {{cut_count}} get cut, which frees up {{cut_m}} every month.", "line", 1),
        B("Redirect that money.", "line", 1),
        B("Over {{years}} years at an example {{rate}}, it grows to {{fv}}.", "line", 1),
        B("Keep what's used.", "big"),
        B("Comment BUDGET and audit your own subscriptions in ten minutes.", "big"),
    ]
    hooks = [
        "Your {{total_m}} of subscriptions costs {{total_y}} yearly.",
        "{{cut_m}} of unused subscriptions becomes {{fv}}.",
        "{{total_y}} a year on your subscriptions. Here's how.",
        "Stop ignoring {{cut_m}} a month. You lose {{fv}}.",
        "Your {{count}} subscriptions cost {{total_y}} a year.",
    ]
    return hooks, beats


def quarterly_tax(f, p):
    beats = [
        B("Your freelance income means a {{q}} quarterly bill.", "big"),
        B("Here's the math.", "sheet", 1),
        B("Bill {{rev_m}} a month, and nobody withholds a dollar for you.", "sheet", 1),
        B("Profit: {{profit_y}}.", "sheet", 2),
        B("Self-employment tax takes {{se}}, and income tax adds another {{inc}}.", "bars", 2),
        B("That's {{tax_y}} total.", "bars", 3),
        B("It's due in {{quarters}} payments of {{q}}, not once in April.", "sheet", 6),
        B("Miss one? Interest.", "sheet", 6),
        B("The easy fix: move {{weekly}} every week into a tax account.", "sheet", 7),
        B("Then it's ready.", "big"),
        B("Comment TAX and set your own quarterly number from your income.", "big"),
    ]
    hooks = [
        "Your freelance income means a {{q}} quarterly bill.",
        "Your {{rev_m}} freelance month means a {{q}} bill.",
        "{{q}} due four times a year. You ready?",
        "Stop waiting for April. You owe {{q}} quarterly.",
        "Your {{weekly}} a week covers a {{q}} quarterly bill.",
    ]
    return hooks, beats


def w2_vs_1099(f, p):
    beats = [
        B("Your {{pay}} 1099 costs {{net_gap}} more tax.", "big"),
        B("Here's the math.", "sheet", 1),
        B("As a W-2 employee on {{pay}}, your payroll tax is {{w2_fica}}.", "sheet", 3),
        B("Employers pay half.", "bars", 1),
        B("On a 1099 there's no employer, so both halves are yours.", "bars", 1),
        B("That's {{se}}.", "bars", 2),
        B("Half is deductible, which saves roughly {{deduction}} at an example bracket.", "sheet", 7),
        B("Still {{net_gap}} behind.", "sheet", 8),
        B("So a 1099 offer needs a bump of about {{rate_bump}}.", "sheet", 8),
        B("Just to match.", "sheet", 8),
        B("Comment TAX before you sign your next 1099 contract, seriously.", "big"),
    ]
    hooks = [
        "Your {{pay}} 1099 costs {{net_gap}} more tax.",
        "Your {{pay}} 1099 offer is really a pay cut.",
        "{{w2_fica}} as W-2. {{se}} as 1099. Same pay.",
        "Don't take a {{pay}} 1099 without {{rate_bump}} more.",
        "{{net_gap}}: your tax gap between W-2 and 1099.",
    ]
    return hooks, beats


def build(model: str, facts: dict, params: dict):
    hooks, beats = globals()[model](facts, params)
    return hooks, beats
