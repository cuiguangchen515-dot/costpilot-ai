"""Only parts evidenced in the two layout trials. No stock or production claims."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Regulator:
    supplier: str
    mpn: str
    output_V: float
    min_fixture_input_V: float
    cin_uF: int
    cout_uF: int
    pending: str


# The bounds and capacitance targets are scoped test profiles, not vendor limits.
REGULATORS = (
    Regulator('C6186', 'AMS1117-3.3', 3.3, 4.80, 10, 22,
              'Verify ceramic output stability and ESR; the A export uses an MLCC.'),
    Regulator('C80105', 'TLV1117LV18DCYR', 1.8, 4.75, 1, 10,
              'Verify effective COUT > 0.5 uF after bias, temperature and aging.'),
)


@dataclass(frozen=True)
class Capacitor:
    supplier: str
    mpn: str
    nominal_uF: int
    rating_V: int


CAPACITORS = (
    Capacitor('C28323', 'CL21B105KBFNNNE', 1, 50),
    Capacitor('C15850', 'CL21A106KAYNNNE', 10, 25),
    Capacitor('C45783', 'CL21A226MAQNNNE', 22, 25),
)


def select(output, low, high):
    choices = [r for r in REGULATORS if r.output_V == output and low >= r.min_fixture_input_V]
    if len(choices) != 1:
        raise ValueError('no unique regulator in fixture envelope')
    reg = choices[0]

    def cap(target, voltage):
        eligible = [c for c in CAPACITORS if c.nominal_uF == target and c.rating_V > voltage]
        if len(eligible) != 1:
            raise ValueError('capacitor unavailable or ambiguous')
        return eligible[0]

    return reg, cap(reg.cin_uF, high), cap(reg.cout_uF, output)
