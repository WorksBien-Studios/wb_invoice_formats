from decimal import Decimal, ROUND_HALF_UP

def D(x):
    return Decimal(str(x))

def calculate(value, billed, mode, amount, precision=2):
    unit = D("1").scaleb(-precision)
    order, previous = D(value), D(billed)
    left = order - previous
    if mode == "Remaining":
        due = left
    elif mode == "Percent":
        due = order * D(amount) / D("100")
    elif mode == "Amount":
        due = D(amount)
    else:
        raise ValueError("Unknown method")
    due = due.quantize(unit, rounding=ROUND_HALF_UP)
    if previous < 0 or due <= 0 or due > left:
        raise ValueError("Enter an amount within the unbilled balance.")
    return due

def resolve_format(override, customer_default, fallback):
    return override or customer_default or fallback
