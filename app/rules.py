"""Starter tagging rules for common Indian payees. Edit freely: first match wins, patterns are regex on the
UPPER-CASED description. The spending you want to pause (profile.json "pause") is checked before all of these.
Add your own payees at the top of RULES, e.g. ("Rent", r"MR LANDLORD NAME")."""

RULES = [
    ("Loan EMI / repayment",       r"^EMI |OFFUS EMI|ACH D- LOAN|LOAN|INSTALLMENT"),
    ("Mandates (other)",           r"ACH D-|NACH|ENACH|MANDATE"),
    ("Card cash-out (CRED / wallet)", r"DREAMPLUG|MOBIKWIK SYSTEMS|CUSTCAP"),
    ("Card bill payments",         r"CRED\b|AMERICAN EXPRESS|SLICE SMALL FINANCE|AUTOPAY SI|BILLPAY|CC PAYMENT|CREDIT CARD"),
    ("Cash (household)",           r"ATM WITHDRAWAL|ATM WDL|CASH WITHDRAWAL|CARDLESS"),
    ("Investing",                  r"GROWW|ZERODHA|UPSTOX|INDMONEY|KUVERA|COIN BY|\bBSE\b|\bNPS\b|FD THROUGH|\bIPO\b|ICCL|MUTUAL FUND|SIP "),
    ("Self transfers",             r"SELF TRANSFER|OWN ACCOUNT|NETBANK|CBDC|DIGITAL RUPEE"),
    ("Bills & utilities",          r"ELECTRICITY|TANGEDCO|BESCOM|MSEDCL|TATA POWER|ADANI ELEC|BBPS|AIRTEL|JIO|VODAFONE|\bVI\b|BSNL|ACT FIBERNET|HATHWAY|INDANE|HP GAS|BHARAT GAS|WATER BOARD|PIPED GAS"),
    ("Travel / commute",           r"RAPIDO|ROPPEN|UBER|\bOLA\b|IRCTC|INDIAN RAILWAYS|REDBUS|METRO|NAMMA YATRI|FASTAG|HPCL|IOCL|BPCL|PETROL|FUEL|INDIGO|AIR INDIA|MAKEMYTRIP|GOIBIBO"),
    ("Food delivery & groceries",  r"SWIGGY|ZOMATO|INSTAMART|ZEPTO|BLINKIT|BIGBASKET|DMART|JIOMART|MORE RETAIL|DUNZO"),
    ("Eating out & snacks",        r"CAFE|DOMINOS|PIZZA|MCDONALD|KFC|BURGER|STARBUCKS|CHAAYOS|BHAVAN|COFFEE|UDUPI|HOTEL|RESTAURANT|BAKERY|\bTEA\b|SWEETS"),
    ("Health",                     r"APOLLO|PHARM|MEDICAL|HOSPITAL|CLINIC|NETMEDS|1MG|DIAGNOSTIC|LAB|PRACTO|CULT"),
    ("Personal care",              r"SALOON|SALON|URBAN COMPANY|URBANCLAP"),
    ("Subscriptions & digital",    r"APPLE|GOOGLE|MICROSOFT|NETFLIX|SPOTIFY|YOUTUBE|HOTSTAR|PRIME VIDEO|ZEE5|SONYLIV|OPENAI|ANTHROPIC|PADDLE\.NET|SUN TV"),
    ("Insurance",                  r"INSURANCE|\bLIC\b|ICICI PRU|HDFC LIFE|SBI LIFE|STAR HEALTH|NIVA BUPA|CARE HEALTH|POLICYBAZAAR|ACKO|DIGIT"),
    ("Shopping",                   r"AMAZON|FLIPKART|MYNTRA|AJIO|NYKAA|MEESHO|TATA CLIQ|CROMA|RELIANCE DIGITAL|DECATHLON|IKEA|MUJI|BOOKMYSHOW|PVR|INOX"),
    ("Fees / charges / interest",  r"CHARGE|\bFEE\b|GST|INTEREST|FINANCE CHARGE|FIN CHGS|PENALTY"),
]

SMALL_UPI_LIMIT = 200   # UPI payments at or below this go to "Small UPI"


def all_rules(profile):
    """The pause rule from the profile first, then the user's fixed bills named by payee words, then the starter rules."""
    from money_profile import pause_rule, _words
    pr = pause_rule(profile)
    fixed = [((f.get("categories") or [f["name"]])[0], w) for f in profile.get("fixed", []) if (w := _words(f.get("words")))]
    return ([pr] if pr else []) + fixed + RULES
