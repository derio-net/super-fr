"""Stations and the host bindings that staff them (spec 2026-12-batch-station-bindings).

A repo says which stations it has and which access each needs (`.fr/stations.yaml`, over the
shipped five); a host says which runner, harness and model staff them (`hosts.yaml` beside
fr's other host files). `check` names every binding that cannot work, before anything starts.

`model`, `reach` and `check` are pure; `resolve` holds the two readers.
"""
