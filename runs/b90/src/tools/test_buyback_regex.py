import re
text = "The Board authorized a share repurchase program of up to $5.0 billion with no expiration date."
pattern = (r"(?:repurchase|buyback|repurchases?|authorization|authorised|authorized)"
           r".{0,180}?\$\s*([\d,]+(?:\.\d+)?)\s*(billion|million|thousand)?")
print(pattern)
print(re.search(pattern, text, re.I | re.S))
for m in re.finditer(r"\$", text):
    print(m.start(), text[max(0,m.start()-40):m.start()+30])
