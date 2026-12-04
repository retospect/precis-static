---
title: Calculate and convert units
summary: exact arithmetic, calculus, solving, matrices and unit conversion with calc/eval, and what to do when it refuses
answers:
  - how do I compute something exactly instead of estimating it?
  - how do I convert units, like feet to metres or Celsius to Fahrenheit?
  - how do I give an angle in degrees or radians?
  - how do I solve an equation, integrate or take a derivative?
  - calc refused my expression, what now?
---

# Calculate and convert units

Do not do arithmetic or convert units in your head: send the expression. `calc/eval` is exact (`1/3 + 1/6` is `1/2`, `sqrt(2)` stays `sqrt(2)`), local and free.

## Mathematics

One expression in `q`, written as sympy writes it. Symbols need no declaration.

- Arithmetic: get {"path": "calc/eval", "q": "2**64 + 5!"}
- A decimal of an exact value, here to 30 digits: get {"path": "calc/eval", "q": "N(pi, 30)"}
- An integral, with or without bounds: get {"path": "calc/eval", "q": "integrate(exp(-x**2), (x, -oo, oo))"}
- A derivative, a limit, a series: get {"path": "calc/eval", "q": "diff(sin(x)*x**2, x)"}
- An equation: get {"path": "calc/eval", "q": "solve(Eq(x**2 - 2, 0), x)"}
- A matrix: get {"path": "calc/eval", "q": "Matrix([[1, 2], [3, 4]]).inv()"}
- Number theory: get {"path": "calc/eval", "q": "factorint(360)"}

`oo` is infinity, `I` the imaginary unit, `pi` and `E` the constants. A function of your own is one letter: `dsolve(Eq(f(x).diff(x), f(x)), f(x))`.

## Angles carry their unit

A number inside `sin`, `cos`, `tan` names its unit, `deg` or `rad`, or is built from `pi`. A bare `sin(30)` has two readings and is refused with both.

- get {"path": "calc/eval", "q": "sin(30 deg)"}
- get {"path": "calc/eval", "q": "cos(pi/3) + tan(0.2 rad)"}

An inverse function answers in radians and adds the angle in both units: `asin(1/2)` gives `pi/6` and `30° (0.5236 rad)`.

## Units

A `to` clause makes it a conversion. Both sides may hold arithmetic.

- get {"path": "calc/eval", "q": "3 ft + 2 in to cm"}
- get {"path": "calc/eval", "q": "100 degC to degF"}
- A bare factor: get {"path": "calc/eval", "q": "mile to km"}

A bare name is one unit and not the other; write the full name when you mean the other.

| You write | You get | The other one |
|---|---|---|
| `1 ton to kg` | 907.185 kg, the US short ton | `1 metric_ton`, `1 long_ton` |
| `1 gallon to l` | 3.78541 l, the US gallon | `1 imperial_gallon` |
| `1 oz to g` | 28.3495 g, mass | `1 fluid_ounce to ml` |

An unknown unit is refused, never guessed. A quantity without `to` (`3 feet`) is refused too: say what to convert it to.

## When it refuses

- "is not a method calc knows", "is not a value calc works with", "the text ... is not part of an expression": calc evaluates mathematics, not Python. Write symbols and expressions without quotes, and use sympy's functions.
- "could not evaluate ...: <reason>": the mathematics failed, and the reason is sympy's, such as a matrix that has no inverse.
- "unknown function": a slip in a name, or a Python function such as `randint`. For a random name there is `random/slug`. Where calc has the function under another name the refusal says which: `N(x, digits)` for `round`, `Mod(a, b)` for `mod`, `ceiling(x)` for `ceil`.
- "simplifies to itself": words or a bare symbol came back unchanged. Give it an operation: `solve(Eq(lhs, rhs), x)`, `simplify(...)`.
- A very large computation (`9**9**9`) does not come back. Ask for what you need of it, such as its number of digits by a logarithm.
