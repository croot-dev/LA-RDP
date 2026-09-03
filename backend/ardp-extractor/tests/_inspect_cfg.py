import dataclasses
from rapid_layout.utils.typings import RapidLayoutInput, RapidLayoutOutput
from rapid_layout import ModelType as LMT
from rapid_table.utils.typings import RapidTableInput, RapidTableOutput
from rapid_table import ModelType as TMT
def fields(c):
    try:
        return [f.name for f in dataclasses.fields(c)]
    except Exception as e:
        return f"(not dataclass) attrs="+str([a for a in dir(c) if not a.startswith('_')])
print("LayoutInput:", fields(RapidLayoutInput))
print("LayoutOutput:", fields(RapidLayoutOutput))
print("Layout ModelType:", [m.name+'='+str(m.value) for m in LMT])
print("TableInput:", fields(RapidTableInput))
print("TableOutput:", fields(RapidTableOutput))
print("Table ModelType:", [m.name+'='+str(m.value) for m in TMT])
