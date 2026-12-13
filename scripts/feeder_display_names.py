"""Conservative display-case normalization; original source names remain in provenance."""
import re

ACRONYMS={"UTP","CAI","CC","DQ","LV","IE","SOS","UNAD","SENA","CEDI","PR","I","II","III","IV","V","VI","VII","VIII","IX","X"}
PARTICLES={"DE","DEL","LA","LAS","LOS","EL","Y","EN","AL"}

def display_name(value):
    s=value.strip()
    if not s.isupper():
        return s
    def word(match):
        w=match.group(0)
        if w in ACRONYMS or len(w)==1:return w
        # Preserve source route-code prefixes immediately before '-PARADA'.
        if s[match.end():].startswith("-PARADA"):return w
        if w in PARTICLES and match.start()!=0:return w.lower()
        return w.capitalize()
    return re.sub(r"[^\W\d_]+",word,s,flags=re.UNICODE)
