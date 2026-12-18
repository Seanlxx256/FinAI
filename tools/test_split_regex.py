import re
for text in [
    "FitLife Brands Announces 2-for-1 Forward Stock Split",
    "2-for-1 forward stock split",
    "two-for-one (2-for-1) stock split",
    "4-For-1 Stock Split",
]:
    p = r"(\d+)\s*(?:-|for|to)\s*(\d+)\s*(?:forward|reverse)?\s+(?:stock|share)\s+split"
    print(repr(text), bool(re.search(p, text, re.I)))
