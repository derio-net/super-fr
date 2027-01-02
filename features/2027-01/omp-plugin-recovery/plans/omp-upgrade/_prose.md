# Open omp sessions survive a super-fr upgrade

One phase. The fixed plugin path, the reload binding, the kept rules and the notice are one promise:
an upgrade does not break a session that is open. None of them is worth shipping alone, and they
share one scenario.

The first task is a measurement, because its result decides a word that three places print. If
`/reload keep` does not load new extension code from the unchanged path, the notice, the installer's
message and the page all name a restart instead.

All measuring happens in a throwaway HOME. The operator's `~/.omp`, its plugin cache (a live worker
still uses the restored 11.21.1 directory) and every running session stay untouched.
