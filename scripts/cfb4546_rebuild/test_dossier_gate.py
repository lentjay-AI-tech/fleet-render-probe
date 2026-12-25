import re
def count(h): return len(re.findall(r"\bdossier (?:opens|open|closes|close)\b", h))
assert count("the thrift drug dossier opens collapse") == 1
assert count("the thrift drug dossier open collapse") == 1   # whisper variance
assert count("the murphys dossier closes collapse") == 1
assert count("the murphys dossier close collapse") == 1
assert count("no cta here") == 0
assert count("dossier opens x dossier opens") == 2
assert count("dossier opening") == 0
print("dossier gate tests 7/7 PASS")
