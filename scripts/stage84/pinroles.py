"""Direction and supply roles for the three bounded circuits."""
# Header J1 models the external source. Return and VCC enter through this header.
def pinroles(name,ref):
    roles={
        'U1':'P O I I B B B B B O I O O P',
        'U2':'B I C P I I I P',
        'U3':'I I I P B I I P',
        'U4':'B B B P B I B P',
        'U5':'I I I I I I I I P I I O I P P P',
        'J1':{'BUS':'S B O S','NODE':'S S','ADC':'S O O I O S p'}[name]}
    codes=dict(P='power_in',S='power_out',I='input',O='output',B='bidirectional',C='open_collector',p='passive')
    return [codes[r] for r in roles.get(ref,'').split()]
