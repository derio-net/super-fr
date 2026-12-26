# Session evidence

One phase, because the four asks share their files and one reviewer can judge them together: which
evidence stands for the operator (R1 to R3a), which log stands for a test run (R5), and the page
that says what both are worth (R4). R6 needs no code.

The order matters for one reason. The suite itself sets two of the variables R1 refuses, in a
fixture that every test runs under. Task 1 therefore moves the suite first, onto the per-test HOME
it already has, and tasks 2 and 3 build on tests that read a session where a harness keeps it.

Risk: a test that goes green because the variable refused, not because the rule under test did.
So each refusal test in task 1 holds a session with the right answer in it.
