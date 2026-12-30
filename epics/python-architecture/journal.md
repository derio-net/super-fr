<!-- fr:journal-schema=7 -->
# Journal: python-architecture

<!-- fr:journal kind=discovery scope=epic id=epic-input created=2026-12-30T13:48:49+00:00 input=true -->
### epic-input · discovery · Epic input

let's focus on the python architecture first. what would that epic look like? Let's start wayfinding

<!-- fr:journal kind=decision scope=epic id=one-way-package created=2026-12-30T14:28:42+00:00 decided_by=operator -->
### one-way-package · decision · Keep one installation and enforce the command boundary across fr

Q1. How far should independence from the CLI go in this epic?

pilot: Two example operations only. Separate run resolution and acceptance reporting. Smaller investment, but the other reverse imports stay.
package: Enforce a one-way boundary across the existing fr package. Keep one installation. Remove engine imports of commands and guard against their return. Cover all eight proposed children.
standalone: Make the engine separately installable. Add a packaging and compatibility contract so other Python programs can use the engine without the CLI. More migration and release work.

Operator answer: {"boundary":"package"}
Enforce a one-way boundary across the existing fr package. Keep one installation. Remove engine imports of commands and guard against their return. Cover all eight proposed children.
