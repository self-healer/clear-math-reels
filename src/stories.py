"""
stories.py - built-in voiceover scripts, one per math model.

These run when no Anthropic key is set, and as the fallback when Claude's drafts fail the
gates three times. Every number is a {{fact_key}} placeholder filled from math_models.py.

They are written to the gates in src/gates.py:
  * spoken length <= 85 words with numbers read out in full ("$3,305" is six spoken words),
    so the voice says only the numbers that carry the story and the sheet shows the rest
  * hook (first line) <= 8 words, every line <= 11 words (beats.py)
  * sentence lengths swing hard between ~3 and ~10 words (detect.py BURSTINESS)
  * contractions and "you" throughout (detect.py VOICE)
  * the last line repeats a word from the hook, so the Reel loops
"""


def B(text, scene, reveal=1):
    return {"text": text, "scene": scene, "reveal": reveal}


def rent_vs_buy(f, p):
    has_pmi = "pmi_m" in f and f["pmi_m"].value
    rows = 7 + (1 if has_pmi else 0) + (1 if "hoa_m" in f else 0) + 2
    beats = [
        B("Your {{price}} house really costs {{total}} a month.", "gap"),
        B("Here's the math.", "sheet", 4),
        B("Your lender quotes {{pi}} for principal and interest.", "sheet", 5),
        B("Then tax and insurance.", "sheet", 7),
    ]
    if has_pmi:
        beats.append(B("Small down payment? Add PMI.", "sheet", 8))
    if "hoa_m" in f:
        beats.append(B("Plus the HOA.", "sheet", rows - 2))
    beats += [
        B("Then maintenance, which nobody quotes you, lands every single month.", "sheet", rows - 1),
        B("Total: {{total}}.", "sheet", rows),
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
        B("Here's the math.", "sheet", 3),
        B("Pay {{extra}} extra every month, but only for one year.", "sheet", 4),
        B("Year {{year_a}} saves {{save_a}}.", "sheet", 5),
        B("Year {{year_b}}? Only {{save_b}}.", "sheet", 6),
        B("Why the gap?", "split", 2),
        B("Early payments are mostly interest, so early dollars skip decades.", "split", 2),
        B("Late dollars don't.", "bars", 2),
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
        B("Say you bill {{gross_m}} a month on your own.", "sheet", 3),
        B("Then the IRS wants two cuts from your profit, not one.", "sheet", 4),
        B("Self-employment tax. Income tax.", "sheet", 6),
        B("That's {{quarterly}} every quarter.", "sheet", 8),
        B("So split every client payment three ways, the day it lands.", "waterfall", 3),
        B("You keep {{dep_pay}}.", "waterfall", 4),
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
        B("Your {{apr}} card still loses to your match.", "big"),
        B("Here's the math.", "sheet", 1),
        B("Say you've got {{budget}} a month to split between both.", "sheet", 1),
        B("Match comes first.", "sheet", 2),
        B("Your 401(k) gets {{match_m}} of free money every single month.", "sheet", 4),
        B("Card shrinks slower.", "sheet", 6),
        B("That's {{extra_int}} extra.", "sheet", 8),
        B("Now compare both.", "bars", 1),
        B("Match first leaves you {{net_gap}} ahead, even after that interest.", "bars", 2),
        B("Comment SHEET and check your own card against your match.", "big"),
    ]
    hooks = [
        "Your {{apr}} card still loses to your match.",
        "Skipping your match to pay a {{apr}} card costs {{net_gap}}.",
        "{{match_y}} of free match you're skipping for your card.",
        "Paying your {{apr}} card first costs you {{net_gap}}.",
        "Stop skipping your 401(k) match. It's {{match_y}}.",
    ]
    return hooks, beats


def compound_start_age(f, p):
    same = p["monthly_a"] == p["monthly_b"]
    beats = [
        B("Waiting from {{age_a}} to {{age_b}} costs you {{gap}}.", "big"),
        B("Here's the math.", "sheet", 1),
        B("Put {{monthly_a}} away every month from age {{age_a}}, then never stop.", "sheet", 3),
        B("By {{end_age}}: {{fv_a}}.", "line", 1),
        B("Now start later.", "sheet", 4),
        B(("Same {{monthly_b}} a month, but this time you begin at {{age_b}}." if same else
           "This time you put {{monthly_b}} a month away, starting at {{age_b}}."), "sheet", 6),
        B("That's only {{fv_b}}.", "line", 2),
        B("Time beats effort.", "sheet", 8),
        B("Comment SHEET and see exactly what waiting costs you in dollars.", "big"),
    ]
    hooks = [
        "Waiting from {{age_a}} to {{age_b}} costs you {{gap}}.",
        "Waiting {{wait}} years costs you {{gap}}. Here's why.",
        "Waiting? {{monthly_b}} at {{age_b}} loses to {{monthly_a}} at {{age_a}}.",
        "Your {{wait}}-year wait costs {{gap}} by {{end_age}}.",
        "Don't wait until {{age_b}}. Waiting costs {{gap}}.",
    ]
    return hooks, beats


def mortgage_term_compare(f, p):
    beats = [
        B("Your {{t30}}-year loan costs {{int_gap}} more interest.", "big"),
        B("Here's the math.", "sheet", 1),
        B("Over {{t15}} years, you'd pay {{pay_15}} a month.", "sheet", 3),
        B("Over {{t30}}? {{pay_30}}.", "sheet", 6),
        B("Feels much cheaper.", "sheet", 6),
        B("Now total the interest you pay over each loan.", "bars", 1),
        B("Long loan: {{int_30}}.", "bars", 2),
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
        B("Here's the math.", "sheet", 2),
        B("With {{down_low}} down, your monthly payment includes {{pmi_m}} of PMI.", "sheet", 4),
        B("PMI builds nothing.", "sheet", 4),
        B("Now try putting {{down_high}} down on the very same house instead.", "sheet", 5),
        B("PMI disappears completely.", "sheet", 7),
        B("Total gap: {{all_extra}}.", "bars", 3),
        B("Keeping cash in reserve can be worth it, so run both.", "big"),
        B("Comment HOUSE and price your own down payment both ways today.", "big"),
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
        B("One mortgage point costs you cash at the closing table: {{cost}}.", "sheet", 3),
        B("Payment drops {{save}}.", "sheet", 7),
        B("Divide cost by savings, and you break even in month {{be_months}}.", "sheet", 8),
        B("Before that, behind.", "line", 1),
        B(("Sell or refinance in year {{stay}}, and you're still behind." if f["stay_net"].value < 0 else
           "Sell or refinance in year {{stay}}, and you're already ahead."), "line", 1),
        B("Stay put, profit.", "line", 1),
        B("Comment HOUSE and find the break-even month for your own point.", "big"),
    ]
    hooks = [
        "Your {{cost}} point pays back in month {{be_months}}.",
        "One point costs {{cost}}. You break even in month {{be_months}}.",
        "Buying points? You lose money until month {{be_months}}.",
        "{{save}} saved monthly, {{cost}} paid first. Your break-even?",
        "Don't buy a point unless you'll stay {{be_years}} years.",
    ]
    return hooks, beats


def cc_min_payment(f, p):
    beats = [
        B("Your {{balance}} card on minimums takes {{min_years}} years.", "line", 1),
        B("Here's the math.", "sheet", 2),
        B("In month one, most of your minimum just covers interest.", "sheet", 4),
        B("Then it shrinks.", "line", 1),
        B("Smaller minimums mean slower payoff, so the interest keeps on running.", "sheet", 5),
        B("Total interest: {{min_int}}.", "sheet", 6),
        B("Now pay a fixed {{fixed}} every month instead, no matter what.", "sheet", 7),
        B("Done: {{fixed_months}} months.", "line", 2),
        B("Comment BUDGET and test your own card, minimum versus fixed.", "big"),
    ]
    hooks = [
        "Your {{balance}} card on minimums takes {{min_years}} years.",
        "Minimum payments on {{balance}} cost you {{min_int}}.",
        "{{min_months}} months to clear your {{balance}} card.",
        "Stop paying the minimum. A fixed {{fixed}} saves {{int_saved}}.",
        "{{apr}} card on the minimum costs you {{min_int}}.",
    ]
    return hooks, beats


def avalanche_vs_snowball(f, p):
    beats = [
        B("Avalanche saves you {{int_gap}}. Snowball wins sooner.", "big"),
        B("Here's the math.", "sheet", 1),
        B("You've got {{count}} debts and {{budget}} a month.", "sheet", 3),
        B("Avalanche pays the highest interest rate first, whatever the size.", "sheet", 8),
        B("Snowball pays smallest first.", "sheet", 8),
        B("Snowball's first win comes in month {{sn_first}}, which feels great.", "bars", 1),
        B("Avalanche waits longer.", "bars", 1),
        B("But it pays {{int_gap}} less interest.", "bars", 2),
        B("Pick what sticks.", "big"),
        B("Comment BUDGET and run your debts through avalanche.", "big"),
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
        B("Your old salary needs {{rate}} an hour.", "big"),
        B("Here's the math.", "sheet", 2),
        B("Most freelancers divide their old salary by {{std_hours}} working hours.", "sheet", 2),
        B("That's wrong twice.", "sheet", 2),
        B("First, you now cover your own benefits and overhead costs too.", "waterfall", 3),
        B("Second, fewer hours.", "sheet", 7),
        B("You'll bill maybe {{hours}} hours, so the rate becomes {{rate}}.", "sheet", 8),
        B("Not the {{naive}}.", "sheet", 8),
        B("Comment TAX and find the rate your old salary needs.", "big"),
    ]
    hooks = [
        "Your old salary needs {{rate}} an hour.",
        "Your {{naive}} rate won't replace your salary.",
        "Freelancers, your rate is {{rate}}, not {{naive}}.",
        "Stop dividing your old salary by {{std_hours}} hours.",
        "{{ratio}} the rate you think. The {{salary}} math.",
    ]
    return hooks, beats


def budget_waterfall(f, p):
    beats = [
        B("Your {{take}} paycheck can save {{save_year}} a year.", "big"),
        B("Here's the split.", "waterfall", 1),
        B("Needs get {{needs}}.", "waterfall", 2),
        B("Wants get the next slice, and savings plus debt get {{save}}.", "waterfall", 4),
        B("Now check needs.", "sheet", 2),
        B("Rent alone is {{n1}}, which is a big share of pay.", "sheet", 2),
        B("After groceries and utilities, {{needs_left}} is left.", "sheet", 5),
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
        B("Your {{balance}} savings could be earning {{gap}} more.", "big"),
        B("Here's the math.", "sheet", 3),
        B("Keep adding the same amount every month for {{years}} straight years.", "sheet", 3),
        B("Two rates compared.", "sheet", 3),
        B("At a typical big-bank savings rate, you end at {{fv_low}}.", "sheet", 5),
        B("High-yield account: {{fv_high}}.", "sheet", 6),
        B("Same deposits, same access, and both accounts carry federal insurance.", "line", 2),
        B("Rates do change.", "sheet", 7),
        B("Comment SHEET and compare what your own savings could earn.", "big"),
    ]
    hooks = [
        "Your {{balance}} savings earns only {{y1_low}} a year.",
        "You lose {{gap}} leaving savings at {{rate_low}}.",
        "Your savings could earn {{y1_high}}, not {{y1_low}}.",
        "{{rate_low}} versus {{rate_high}} savings: you lose {{gap}}.",
        "Stop parking savings at {{rate_low}}. You lose {{gap}}.",
    ]
    return hooks, beats


def fee_drag(f, p):
    beats = [
        B("A {{fee_high}} fee costs you {{gap}}.", "big"),
        B("Here's the math.", "sheet", 1),
        B("Add {{add}} a month for {{years}} years at an example {{rate}}.", "sheet", 4),
        B("A {{fee_high}} fee leaves you {{fv_hi}}.", "sheet", 6),
        B("Low fee: {{fv_lo}}.", "sheet", 8),
        B("In year one, the fee seems harmless, almost invisible.", "line", 1),
        B("But it compounds.", "line", 2),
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
        B("Here's the math.", "sheet", 3),
        B("Instead of one monthly payment, pay half every two weeks.", "sheet", 4),
        B("Here's the trick.", "sheet", 4),
        B("A year has {{payments}} of those, so {{full}} full payments.", "sheet", 5),
        B("One bonus payment.", "line", 1),
        B("You finish {{months_saved}} months early, on the same budget.", "line", 2),
        B("Confirm principal application.", "sheet", 7),
        B("Comment HOUSE and see what two weeks saves you.", "big"),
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
        B("Here's the math.", "sheet", 3),
        B("Over {{term_short}} months, the payment on this car is {{pay_short}}.", "sheet", 4),
        B("Stretch it longer.", "sheet", 5),
        B("At {{term_long}} months, the payment drops, and that's the dealer's pitch.", "sheet", 6),
        B("Check the interest.", "sheet", 8),
        B("After year one, you'd owe {{underwater}} more than the car's worth.", "bars", 3),
        B("That's called underwater.", "bars", 3),
        B("Comment BUDGET and price your own car loan at both lengths.", "big"),
    ]
    hooks = [
        "Your {{term_long}}-month car loan costs {{int_gap}} more.",
        "A lower car payment costs you {{int_gap}} more.",
        "After one year you're {{underwater}} underwater on this loan.",
        "Your {{term_long}}-month loan: {{int_gap}} more, and underwater.",
        "Stop shopping car loans by the monthly payment.",
    ]
    return hooks, beats


def emergency_fund(f, p):
    beats = [
        B("Your {{months_t}}-month emergency fund is {{target}}.", "big"),
        B("Here's the timeline.", "sheet", 1),
        B("Count essentials only, like rent and groceries: about {{exp}} a month.", "sheet", 3),
        B("Subtract current savings.", "sheet", 5),
        B("Then set an automatic transfer of {{save}} every month into savings.", "sheet", 6),
        B("Funded: month {{months}}.", "line", 1),
        B("Interest helps slightly.", "sheet", 7),
        B("Your deposits do nearly all the work, so start small anyway.", "sheet", 8),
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
        B("These bills aren't monthly, so most budgets never see them coming.", "sheet", 2),
        B("Insurance, gifts, repairs, travel.", "sheet", n),
        B("Added up, that's {{total}} a year.", "sheet", n + 1),
        B("Divide by twelve.", "sheet", n + 2),
        B("Move {{monthly}} a month into its own savings account.", "bars", n),
        B("Bills arrive prepaid.", "bars", n),
        B("Comment BUDGET and find the number your budget is missing.", "big"),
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
        B("Assume an example {{infl}} inflation rate for the next {{years}} years.", "sheet", 4),
        B("Nothing looks different.", "sheet", 4),
        B("But that same {{amount}} only buys what {{real}} buys today.", "sheet", 5),
        B("Interest helps, though.", "sheet", 6),
        B("A high-yield account keeps most of that value alive over time.", "line", 2),
        B("Cash still matters.", "big"),
        B("Comment SHEET and see what inflation does to your own cash.", "big"),
    ]
    hooks = [
        "Your {{amount}} in cash loses {{lost}} of value.",
        "{{amount}} cash buys only {{real}} in {{years}} years.",
        "Cash sitting still lost you {{lost_pct}}. Here's how.",
        "Your cash balance didn't move. You lost {{lost}}.",
        "{{lost}}: what your {{amount}} cash loses sitting still.",
    ]
    return hooks, beats


def closing_cash_needed(f, p):
    beats = [
        B("Your {{down}} down payment isn't enough. Here's why.", "big"),
        B("Here's the math.", "sheet", 2),
        B("{{down_pct}} down is {{down}}.", "sheet", 3),
        B("Then closing costs.", "waterfall", 1),
        B("Lender fees and prepaids land on the closing table.", "waterfall", 3),
        B("Lenders often want reserves too.", "waterfall", 4),
        B("Moving costs extra.", "waterfall", 5),
        B("All in, you need {{total}}.", "sheet", 7),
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
    debt_binds = f["debt_cost"].value > 0
    beats = [
        B("On {{income}}, your house tops out near {{price}}.", "big"),
        B("Here's the math.", "sheet", 2),
        B("Lenders use two.", "sheet", 2),
        B("They cap your housing payment at {{p28}} of your gross pay.", "sheet", 3),
        B("Debts get capped.", "sheet", 5),
        B("Car payments count, and so do student loans and card minimums.", "sheet", 4),
        B(("Debt limit wins." if debt_binds else "Housing cap wins."), "sheet", 6),
        B("Price follows that.", "sheet", 8),
    ]
    if debt_binds:
        beats.append(B("Without that car payment, the same income would qualify for {{price_no_debt}}.", "bars", 2))
    beats.append(B("Comment HOUSE and run your own income through the lender math.", "big"))
    hooks = [
        "On {{income}}, your house tops out near {{price}}.",
        ("Your {{debts}} car payment costs {{debt_cost}} of house." if debt_binds else
         "Your {{income}} salary caps your house near {{price}}."),
        "{{income}} salary? Your max house is {{price}}.",
        "Your {{income}} buys a {{price}} house, max.",
        "Before you house hunt on {{income}}, run this.",
    ]
    return hooks, beats


def raise_allocation(f, p):
    beats = [
        B("Banking half your {{raise}} raise builds {{fv}}.", "big"),
        B("Here's the math.", "sheet", 1),
        B("After an example {{tax}} tax rate, the raise is {{after_m}} monthly.", "sheet", 3),
        B("Bank half: {{saved_m}}.", "sheet", 5),
        B("You still spend more than last year, so life still improves.", "sheet", 6),
        B("Just not all.", "sheet", 6),
        B("Invest that half for {{years}} years at an example {{rate}} return.", "line", 1),
        B("You'd have {{fv}}.", "line", 1),
        B("Comment SHEET and decide how to split your own raise.", "big"),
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
        B("Here's the math.", "sheet", 3),
        B("A {{balance}} loan at {{rate}} over {{years}} years.", "sheet", 3),
        B("Interest alone: {{int_base}}.", "sheet", 5),
        B("Now add {{extra}}.", "sheet", 6),
        B("You finish {{months_saved}} months early.", "line", 2),
        B("Tell your servicer the extra goes to principal, not future bills.", "sheet", 7),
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
        B("Here's the audit.", "sheet", 2),
        B("A pretty normal list has {{count}} subscriptions, and none feel expensive.", "sheet", n),
        B("They add up.", "sheet", n + 2),
        B("Some go unused.", "sheet", n + 2),
        B("Cut {{cut_count}}, and redirect that money every month instead.", "line", 1),
        B("In {{years}} years, it grows to {{fv}}.", "line", 1),
        B("Keep what's used.", "big"),
        B("Comment BUDGET and audit your own subscriptions.", "big"),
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
        B("Here's the math.", "sheet", 2),
        B("Nobody withholds a single dollar from freelance income, so you do.", "sheet", 3),
        B("Two taxes stack.", "bars", 2),
        B("Self-employment tax plus income tax comes to {{tax_y}} a year.", "bars", 3),
        B("Due {{quarters}} times yearly.", "sheet", 6),
        B("Miss a deadline, and the IRS adds interest on top.", "sheet", 6),
        B("Move {{weekly}} weekly.", "sheet", 7),
        B("Comment TAX and set your own freelance quarterly number.", "big"),
    ]
    hooks = [
        "Your freelance income means a {{q}} quarterly bill.",
        "Your {{rev_m}} freelance month means a {{q}} bill.",
        "Your {{q}} quarterly tax bill: are you ready?",
        "Stop waiting for April. You owe {{q}} quarterly.",
        "Your {{weekly}} a week covers a {{q}} quarterly bill.",
    ]
    return hooks, beats


def w2_vs_1099(f, p):
    beats = [
        B("Your {{pay}} 1099 costs {{net_gap}} more tax.", "big"),
        B("Here's the math.", "sheet", 1),
        B("As a W-2 employee, your share of payroll tax is {{w2_fica}}.", "sheet", 3),
        B("Employers pay half.", "bars", 1),
        B("On a 1099, you pay both halves yourself, so it's {{se}}.", "bars", 2),
        B("Half's tax deductible.", "sheet", 7),
        B("Still behind, though.", "sheet", 8),
        B("Ask {{rate_bump}} more.", "sheet", 8),
        B("Comment TAX before you sign your next 1099 offer.", "big"),
    ]
    hooks = [
        "Your {{pay}} 1099 costs {{net_gap}} more tax.",
        "Your {{pay}} 1099 offer is really a pay cut.",
        "{{w2_fica}} W-2 tax versus {{se}} on a 1099.",
        "Don't take a 1099 offer without {{rate_bump}} more.",
        "{{net_gap}}: your tax gap between W-2 and 1099.",
    ]
    return hooks, beats


def build(model: str, facts: dict, params: dict):
    hooks, beats = globals()[model](facts, params)
    return hooks, beats
