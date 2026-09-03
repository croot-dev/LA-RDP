import inspect, rapid_layout, rapid_table
print("== rapid_layout exports ==", [x for x in dir(rapid_layout) if not x.startswith("_")])
from rapid_layout import RapidLayout
print("RapidLayout.__init__:", str(inspect.signature(RapidLayout.__init__)))
print("RapidLayout.__call__:", str(inspect.signature(RapidLayout.__call__)))
print()
print("== rapid_table exports ==", [x for x in dir(rapid_table) if not x.startswith("_")])
from rapid_table import RapidTable
print("RapidTable.__init__:", str(inspect.signature(RapidTable.__init__)))
print("RapidTable.__call__:", str(inspect.signature(RapidTable.__call__)))
