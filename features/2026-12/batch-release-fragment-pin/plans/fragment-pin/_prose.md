# A release uses the change fragment that was reviewed

One phase. The first three tasks move the release and its check from committer dates to the forge's
push log; the fourth pins an approval to the fragment's digest; the fifth is the pages.

The order matters in two places. `PushLog.before` and `place` come first, because the program, the
check, the driver and the label-time digest all stand on them. The program must keep accepting facts
with no `frCommit`: the driver that sends them is installed by the release this change is in.

Pull request #2267 changes `triage/approval.py`, `label_trust.py` and `model.py` as well. Whichever
lands second resolves the conflict then.
