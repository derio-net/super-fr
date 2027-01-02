# Copied triage directories stay off the live state branch

One agentic phase: the record, the sync boundary, the acts and the publish command are one
rule, and none of them is safe to ship without the others.

All experiments use synthetic fixtures: a temporary HOME, a fake forge and a bare local remote.
Nothing runs against a real triage scope, its state directory or a running driver. CI runs the
whole suite.
