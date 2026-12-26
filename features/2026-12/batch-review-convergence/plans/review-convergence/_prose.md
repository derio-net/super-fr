# A review ends after its fixes are checked

Two phases, one for each issue.

The first lets a review survive the fix of its own finding (super-fr#2261). It starts with
recorded transcripts of real resumed agents, because everything about who counts depends on what a
harness really stores. Then the checked commit, the round and its return, who may check, and the limit
with the operator's answer.

The second keeps a finding's identity when a review is issued again (super-fr#2262), and brings
the skills and docs in line with both.

Every refusal in this change guards a way around review, so each one gets a test that tries it. Tests
that need a session lay out a recorded one; none reads the operator's real sessions.
